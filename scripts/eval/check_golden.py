#!/usr/bin/env python
"""
Cek jaring pengaman refactor: bandingkan perilaku sekarang dengan baseline.

- Cepat (default, ±15 dtk): urutan peringkat retrieval Fase 2 untuk semua toko
  (top-k dipaksa 12) per kueri eval.
- --full (±2,5 mnt): ditambah body respons pipeline penuh dengan LLM di-stub
  (lihat golden_pipeline_snapshot.py).

Usage:
  python scripts/eval/check_golden.py --make-baseline   # sekali, sebelum refactor
  python scripts/eval/check_golden.py                   # setiap langkah kecil
  python scripts/eval/check_golden.py --full            # sebelum commit
Exit 0 = identik, 1 = berbeda / gagal.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / 'scripts' / 'eval'
OUT = ROOT / 'data' / 'refactor'
FULL_RANKING_TOP_K = '12'


def _run(cmd: list, *, env: dict) -> int:
    proc = subprocess.run(
        cmd, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    tail = (proc.stdout or '').strip().splitlines()[-3:]
    for line in tail:
        print('   ', line)
    if proc.returncode != 0 and proc.stderr:
        print('   ', proc.stderr.strip().splitlines()[-1])
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description='Cek golden snapshot refactor.')
    parser.add_argument('--full', action='store_true', help='ikut cek pipeline penuh')
    parser.add_argument(
        '--make-baseline',
        action='store_true',
        help='tulis ulang baseline (hanya sebelum refactor dimulai)',
    )
    args = parser.parse_args()

    env = dict(os.environ, COFIND_RETRIEVAL_TOP_K=FULL_RANKING_TOP_K, PYTHONIOENCODING='utf-8')
    py = sys.executable
    suffix = 'base' if args.make_baseline else 'now'
    failed = False

    print('[1] retrieval (peringkat semua toko)')
    retrieval_out = OUT / f'golden_{suffix}.json'
    rc = _run(
        [py, str(EVAL / 'golden_retrieval_snapshot.py'), '--out', str(retrieval_out)], env=env
    )
    if rc == 0 and not args.make_baseline:
        rc = _run(
            [
                py,
                str(EVAL / 'compare_golden_snapshots.py'),
                str(OUT / 'golden_base.json'),
                str(retrieval_out),
            ],
            env=env,
        )
    failed |= rc != 0

    if args.full or args.make_baseline:
        print('[2] pipeline penuh (LLM di-stub)')
        cmd = [
            py,
            str(EVAL / 'golden_pipeline_snapshot.py'),
            '--out',
            str(OUT / f'pipeline_{suffix}.json'),
        ]
        if not args.make_baseline:
            cmd += ['--compare', str(OUT / 'pipeline_base.json')]
        failed |= _run(cmd, env=dict(os.environ, PYTHONIOENCODING='utf-8')) != 0

    print(
        'HASIL:', 'GAGAL' if failed else ('baseline ditulis' if args.make_baseline else 'identik')
    )
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
