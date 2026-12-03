#!/usr/bin/env python
"""
Pantau progres ekspor dataset + evaluasi RAGAS dari terminal.

  python scripts/eval/progress.py                    # sekali cek
  python scripts/eval/progress.py --watch 20         # perbarui tiap 20 detik (Ctrl+C untuk berhenti)
  python scripts/eval/progress.py --log PATH.log     # tambah log (boleh berulang) untuk membaca progres RAGAS

Sumber informasi:
  - proses yang sedang berjalan (export_ragas_dataset.py, ragas_eval.py)
  - jumlah baris data/eval/ragas_cases_40.jsonl (ekspor; satu kueri = hingga --per-query baris)
  - berkas progres <laporan>.progress.json yang ditulis ragas_eval.py (run terbaru)
  - baris "Run i/N" dan "run i: a/b" pada log yang Anda berikan (untuk run lama yang belum menulis berkas progres)
  - keberadaan lembar validasi dan laporan akhir
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[2]
DATASET = ROOT / "data" / "eval" / "ragas_cases_40.jsonl"
SHEET_DIR = ROOT / "data" / "eval" / "human_validation"
REPORT = ROOT / "scripts" / "eval" / "ragas_report_40.json"

PATTERNS = {"export": "export_ragas_dataset", "ragas": "ragas_eval"}


def find_processes(pattern: str) -> List[str]:
    """Baris perintah proses Python yang cocok dengan `pattern` (tanpa dependensi tambahan)."""
    try:
        import psutil  # type: ignore

        out = []
        for p in psutil.process_iter(["name", "cmdline"]):
            cmd = " ".join(p.info.get("cmdline") or [])
            if "python" in (p.info.get("name") or "").lower() and pattern in cmd and "progress.py" not in cmd:
                out.append(cmd)
        return out
    except ImportError:
        pass
    try:
        if sys.platform == "win32":
            ps = (
                "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                f"Where-Object {{ $_.CommandLine -match '{pattern}' -and $_.CommandLine -notmatch 'progress.py' }} | "
                "ForEach-Object { $_.CommandLine }"
            )
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                                 capture_output=True, text=True, timeout=30)
        else:
            res = subprocess.run(["pgrep", "-af", pattern], capture_output=True, text=True, timeout=10)
        return [ln.strip() for ln in res.stdout.splitlines() if ln.strip() and "progress.py" not in ln]
    except Exception:  # noqa: BLE001 - pemantau tidak boleh gagal hanya karena deteksi proses
        return []


def dataset_state(path: Path) -> dict:
    if not path.is_file():
        return {"rows": 0, "errors": 0, "last_id": None, "mtime": None}
    rows = errors = 0
    last_id = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rows += 1
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        last_id = d.get("id")
        if d.get("export_error"):
            errors += 1
    return {"rows": rows, "errors": errors, "last_id": last_id, "mtime": path.stat().st_mtime}


def read_log_progress(logs: List[Path]) -> Optional[dict]:
    """Ambil progres RAGAS terakhir dari log: 'Run i/N' dan 'run i: a/b'."""
    run = total_runs = done = total = None
    for log in logs:
        if not log.is_file():
            continue
        text = log.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(r"Run (\d+)/(\d+)", text):
            run, total_runs = int(m.group(1)), int(m.group(2))
        for m in re.finditer(r"run (\d+): (\d+)/(\d+)", text):
            run, done, total = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if run is None:
        return None
    return {"run": run, "runs": total_runs, "done": done, "total": total, "source": "log"}


def read_progress_file(report: Path) -> Optional[dict]:
    p = report.with_suffix(".progress.json")
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        d["source"] = "berkas progres"
        d["age_s"] = time.time() - p.stat().st_mtime
        return d
    except (OSError, json.JSONDecodeError):
        return None


def fmt_eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "?"
    if seconds < 90:
        return f"{int(seconds)} dtk"
    return f"{int(seconds // 60)} mnt"


def bar(done: int, total: int, width: int = 24) -> str:
    frac = 0 if total <= 0 else min(1.0, done / total)
    n = int(round(frac * width))
    return "[" + "#" * n + "." * (width - n) + f"] {int(frac * 100)}%"


class Tracker:
    """Menghitung laju dari beberapa pengamatan berurutan (mode --watch)."""

    def __init__(self) -> None:
        self.obs: List[tuple] = []

    def add(self, rows: int) -> None:
        self.obs.append((time.time(), rows))
        self.obs = self.obs[-30:]

    def eta(self, target: int) -> Optional[float]:
        if len(self.obs) < 2:
            return None
        (t0, r0), (t1, r1) = self.obs[0], self.obs[-1]
        if r1 <= r0 or t1 <= t0:
            return None
        return (target - r1) / ((r1 - r0) / (t1 - t0))


def render(args: argparse.Namespace, tracker: Tracker) -> str:
    lines = [f"== Progres evaluasi RAG ({datetime.now().strftime('%H:%M:%S')}) =="]

    # 1. Ekspor
    exp_procs = find_processes(PATTERNS["export"])
    ds = dataset_state(args.dataset)
    tracker.add(ds["rows"])
    state = "BERJALAN" if exp_procs else ("SELESAI" if ds["rows"] >= args.target else "BERHENTI")
    lines.append(f"Ekspor dataset  : {state:9} {bar(ds['rows'], args.target)}  {ds['rows']}/{args.target} baris")
    if ds["last_id"]:
        lines.append(f"  kasus terakhir: {ds['last_id']}")
    if ds["errors"]:
        lines.append(f"  PERHATIAN: {ds['errors']} baris tanpa rekomendasi/galat ekspor")
    if exp_procs and ds["rows"] < args.target:
        lines.append(f"  perkiraan sisa: {fmt_eta(tracker.eta(args.target))}")
    if state == "BERHENTI":
        lines.append("  ekspor tidak berjalan dan belum mencapai target: periksa log atau jalankan ulang.")

    # 2. Lembar validasi
    sheets = sorted(SHEET_DIR.glob("validasi_penilai_*.csv")) if SHEET_DIR.is_dir() else []
    lines.append(f"Lembar validasi : {'ADA (' + str(len(sheets)) + ' berkas)' if sheets else 'belum dibuat'}")

    # 3. RAGAS
    ragas_procs = find_processes(PATTERNS["ragas"])
    prog = read_progress_file(args.report) or read_log_progress([Path(p) for p in args.log])
    r_state = "BERJALAN" if ragas_procs else ("SELESAI" if args.report.is_file() else "belum mulai")
    line = f"Evaluasi RAGAS  : {r_state}"
    if prog:
        part = f"run {prog.get('run')}/{prog.get('runs')}"
        if prog.get("done") is not None and prog.get("total"):
            part += f" | {bar(prog['done'], prog['total'])} {prog['done']}/{prog['total']} panggilan"
        line += f"  {part}  (sumber: {prog['source']})"
        if r_state == "BERJALAN" and prog.get("age_s", 0) > 300:
            line += f"  <-- tidak ada pembaruan {int(prog['age_s'] // 60)} mnt, mungkin macet"
    elif r_state == "BERJALAN":
        line += "  (tidak ada log; beri --log PATH untuk melihat run ke berapa)"
    lines.append(line)

    # 4. Laporan
    if args.report.is_file():
        age = time.time() - args.report.stat().st_mtime
        lines.append(f"Laporan akhir   : {args.report.relative_to(ROOT)} (diperbarui {fmt_eta(age)} lalu)")
        try:
            agg = json.loads(args.report.read_text(encoding="utf-8")).get("ragas", {}).get("aggregate", {})
            for name, a in agg.items():
                ci = a.get("ci95")
                ci_txt = f" CI95=[{ci[0]:.3f},{ci[1]:.3f}]" if ci else ""
                lines.append(f"  {name:20} mean={a.get('mean')}{ci_txt} n={a.get('n_cases_scored')}/{a.get('n_cases_total')}")
        except (OSError, json.JSONDecodeError):
            pass
    else:
        lines.append("Laporan akhir   : belum ada")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--report", type=Path, default=REPORT)
    parser.add_argument("--target", type=int, default=40, help="Jumlah baris dataset yang diharapkan.")
    parser.add_argument("--log", action="append", default=[], help="Berkas log untuk dibaca (boleh berulang).")
    parser.add_argument("--watch", type=float, default=0, metavar="DETIK", help="Ulangi tiap N detik.")
    args = parser.parse_args()

    tracker = Tracker()
    if args.watch <= 0:
        print(render(args, tracker))
        return 0
    try:
        while True:
            print("\033[2J\033[H" if sys.stdout.isatty() else "", end="")
            print(render(args, tracker), flush=True)
            time.sleep(args.watch)
    except KeyboardInterrupt:
        print("\nBerhenti.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
