"""
Bangun data/activity_place_ids_summary.md — tabel per aktivitas (kueri), dengan rating & ulasan.

    python scripts/ingest/places/build_activity_place_ids_summary.py
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict
from typing import Any

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
_SCRIPTS_PLACES = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPTS_PLACES))

load_dotenv(ROOT / ".env")

from activity_text_search_queries import ACTIVITY_TEXT_SEARCH_QUERIES  # noqa: E402
from places_api_client import (  # noqa: E402
    PLACES_DETAILS_URL,
    headers,
    resolve_api_key,
)

DATA = ROOT / "data"
CAFE_JSON = DATA / "activity_place_ids.json"
COFFEE_SHOP_JSON = DATA / "activity_place_ids_coffee_shop.json"
OUTPUT_MD = DATA / "activity_place_ids_summary.md"

PONTIANAK_BBOX = {
    "lat_min": -0.08,
    "lat_max": 0.02,
    "lng_min": 109.28,
    "lng_max": 109.42,
}

CAFE_TYPES = frozenset({"cafe", "coffee_shop"})
ACTIVITY_LABELS = {str(a["key"]): str(a["label"]) for a in ACTIVITY_TEXT_SEARCH_QUERIES}
TABLE_HEADER_CAFE = (
    "#",
    "Nama",
    "place_id",
    "Rating",
    "Total ulasan",
    "primaryType",
)
TABLE_HEADER_COFFEE = (
    "#",
    "Nama",
    "place_id",
    "Rating",
    "Total ulasan",
    "primaryType",
    "Cakupan",
)
TABLE_HEADER_FULL = (
    "#",
    "Nama",
    "place_id",
    "Rating",
    "Total ulasan",
    "primaryType",
    "Sumber fetch",
    "Aktivitas (kueri)",
    "Cakupan",
)


def _load_activity_blocks(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("activities") or [])


def _merge_fetch_sources(
    cafe_path: Path,
    coffee_path: Path,
) -> tuple[set[str], dict[str, set[str]], dict[str, set[str]]]:
    cafe_ids, cafe_acts = _load_fetch_union_simple(cafe_path)
    shop_ids, shop_acts = _load_fetch_union_simple(coffee_path)
    all_ids = cafe_ids | shop_ids
    activities: dict[str, set[str]] = defaultdict(set)
    sources: dict[str, set[str]] = defaultdict(set)
    for pid in cafe_ids:
        sources[pid].add("cafe")
        activities[pid].update(cafe_acts.get(pid, set()))
    for pid in shop_ids:
        sources[pid].add("coffee_shop")
        activities[pid].update(shop_acts.get(pid, set()))
    return all_ids, dict(activities), {k: set(v) for k, v in sources.items()}


def _load_fetch_union_simple(path: Path) -> tuple[set[str], dict[str, set[str]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    place_ids: set[str] = set()
    activities: dict[str, set[str]] = defaultdict(set)
    for pid, acts in (data.get("by_place_id") or {}).items():
        pid = str(pid).strip()
        if not pid:
            continue
        place_ids.add(pid)
        activities[pid].update(str(a) for a in (acts or []) if str(a).strip())
    for block in data.get("activities") or []:
        act_key = str(block.get("key") or "").strip()
        for raw in block.get("place_ids") or []:
            pid = str(raw).strip()
            if not pid:
                continue
            place_ids.add(pid)
            if act_key:
                activities[pid].add(act_key)
    return place_ids, dict(activities)


def _corpus_place_ids() -> set[str]:
    ids: set[str] = set()
    for path in (
        DATA / "pontianak_coffee_new_staging.json",
        DATA / "pontianak_coffee_discovery_raw.json",
    ):
        if not path.is_file():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        ids.update(str(x).strip() for x in (payload.get("existing_place_ids") or []) if str(x).strip())
        for shop in payload.get("shops") or []:
            pid = str(shop.get("place_id") or "").strip()
            if pid:
                ids.add(pid)
        for row in payload.get("pool") or []:
            pid = str(row.get("place_id") or "").strip()
            if pid:
                ids.add(pid)
    try:
        from db_backend import dict_from_row, get_connection

        conn = get_connection()
        try:
            cur = conn.cursor()
            for row in cur.execute("SELECT place_id FROM coffee_shops").fetchall():
                d = dict_from_row(cur, row) or {}
                pid = str(d.get("place_id") or "").strip()
                if pid:
                    ids.add(pid)
        finally:
            conn.close()
    except Exception:
        pass
    return ids


def _in_pontianak_bbox(lat: float | None, lng: float | None) -> bool:
    if lat is None or lng is None:
        return False
    b = PONTIANAK_BBOX
    return b["lat_min"] <= lat <= b["lat_max"] and b["lng_min"] <= lng <= b["lng_max"]


def _fetch_place_details(
    session: requests.Session,
    api_key: str,
    place_ids: list[str],
) -> dict[str, dict[str, Any]]:
    mask = (
        "id,displayName,formattedAddress,location,primaryType,types,rating,userRatingCount"
    )
    out: dict[str, dict[str, Any]] = {}
    for i, pid in enumerate(place_ids):
        if i:
            time.sleep(0.12)
        resp = session.get(
            PLACES_DETAILS_URL.format(place_id=pid),
            headers=headers(mask, api_key),
            params={"languageCode": "id"},
            timeout=30,
        )
        if resp.status_code != 200:
            out[pid] = {"_error": resp.text[:200]}
            continue
        out[pid] = resp.json()
    return out


def _display_name(row: dict[str, Any]) -> str:
    disp = row.get("displayName") or {}
    if isinstance(disp, dict):
        return str(disp.get("text") or "").strip()
    return str(disp or "").strip()


def _is_cafe_type(row: dict[str, Any]) -> bool:
    primary = str(row.get("primaryType") or "").strip()
    if primary in CAFE_TYPES:
        return True
    types = {str(t).strip() for t in (row.get("types") or [])}
    return bool(types & CAFE_TYPES)


def _lat_lng(row: dict[str, Any]) -> tuple[float | None, float | None]:
    loc = row.get("location") or {}
    try:
        return float(loc.get("latitude")), float(loc.get("longitude"))
    except (TypeError, ValueError):
        return None, None


def _rating(row: dict[str, Any]) -> float:
    try:
        return float(row.get("rating"))
    except (TypeError, ValueError):
        return 0.0


def _review_count(row: dict[str, Any]) -> int:
    try:
        return int(row.get("userRatingCount") or 0)
    except (TypeError, ValueError):
        return 0


def _sort_place_ids(place_ids: list[str], details: dict[str, dict[str, Any]]) -> list[str]:
    def key(pid: str) -> tuple[Any, ...]:
        row = details.get(pid) or {}
        return (
            -_review_count(row),
            -_rating(row),
            _display_name(row).lower(),
            pid,
        )

    return sorted(place_ids, key=key)


def _coverage(pid: str, row: dict[str, Any], corpus_ids: set[str]) -> str:
    lat, lng = _lat_lng(row)
    in_bbox = _in_pontianak_bbox(lat, lng)
    in_corpus = pid in corpus_ids
    if in_bbox and in_corpus:
        return "bbox + korpus"
    if in_bbox:
        return "bbox Pontianak"
    if in_corpus:
        return "korpus staging/DB"
    return "—"


def _md_table(rows: list[tuple[str, ...]], headers_row: tuple[str, ...]) -> str:
    if not rows:
        return "_Tidak ada hasil._\n"
    lines = [
        "| " + " | ".join(headers_row) + " |",
        "| " + " | ".join("---" for _ in headers_row) + " |",
    ]
    for row in rows:
        cells = [str(c).replace("|", "\\|") for c in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _section_for_source(
    *,
    title: str,
  json_path: Path,
    details: dict[str, dict[str, Any]],
    corpus_ids: set[str],
    require_cafe_type: bool,
    require_pontianak: bool,
    table_header: tuple[str, ...],
    with_coverage: bool,
) -> tuple[str, int]:
    blocks = _load_activity_blocks(json_path)
    parts: list[str] = [title, ""]
    total_rows = 0

    for block in blocks:
        key = str(block.get("key") or "")
        label = ACTIVITY_LABELS.get(key) or str(block.get("label") or key)
        query = str(block.get("text_query") or "").strip()
        pids_raw = [str(p) for p in (block.get("place_ids") or []) if str(p).strip()]

        eligible: list[str] = []
        for pid in pids_raw:
            row = details.get(pid) or {}
            if row.get("_error"):
                continue
            if require_cafe_type and not _is_cafe_type(row):
                continue
            if require_pontianak:
                lat, lng = _lat_lng(row)
                if not (_in_pontianak_bbox(lat, lng) or pid in corpus_ids):
                    continue
            eligible.append(pid)

        sorted_pids = _sort_place_ids(eligible, details)
        table_rows: list[tuple[str, ...]] = []
        for rank, pid in enumerate(sorted_pids, start=1):
            row = details[pid]
            name = _display_name(row) or "?"
            primary = str(row.get("primaryType") or "—")
            rating_s = f"{_rating(row):.1f}" if row.get("rating") is not None else "—"
            reviews_s = str(_review_count(row)) if row.get("userRatingCount") is not None else "—"
            if with_coverage:
                table_rows.append(
                    (
                        str(rank),
                        name,
                        pid,
                        rating_s,
                        reviews_s,
                        primary,
                        _coverage(pid, row, corpus_ids),
                    )
                )
            else:
                table_rows.append(
                    (str(rank), name, pid, rating_s, reviews_s, primary),
                )

        total_rows += len(table_rows)
        parts.append(f"### {label} (`{key}`)")
        parts.append("")
        if query:
            parts.append(f"Kueri: _{query}_")
            parts.append("")
        parts.append(
            f"Hasil: **{len(table_rows)}** tempat "
            f"(urut: total ulasan ↓, rating ↓)."
        )
        parts.append("")
        parts.append(_md_table(table_rows, table_header))
        parts.append("")

    return "\n".join(parts), total_rows


def _format_activity_keys(keys: set[str]) -> str:
    ordered = [k for k in ACTIVITY_LABELS if k in keys]
    for k in sorted(keys):
        if k not in ordered:
            ordered.append(k)
    return ", ".join(ordered) if ordered else "—"


def _full_catalog_section(
    *,
    all_ids: set[str],
    activities: dict[str, set[str]],
    sources: dict[str, set[str]],
    details: dict[str, dict[str, Any]],
    corpus_ids: set[str],
) -> tuple[str, int]:
    eligible = [
        pid
        for pid in all_ids
        if not (details.get(pid) or {}).get("_error")
        and _is_cafe_type(details.get(pid) or {})
    ]
    sorted_pids = _sort_place_ids(eligible, details)
    rows: list[tuple[str, ...]] = []
    for rank, pid in enumerate(sorted_pids, start=1):
        row = details[pid]
        src = sources.get(pid) or set()
        if src == {"cafe", "coffee_shop"} or src == {"coffee_shop", "cafe"}:
            src_s = "cafe + coffee_shop"
        else:
            src_s = ", ".join(sorted(src)) or "—"
        acts = _format_activity_keys(activities.get(pid) or set())
        name = _display_name(row) or "?"
        primary = str(row.get("primaryType") or "—")
        rating_s = f"{_rating(row):.1f}" if row.get("rating") is not None else "—"
        reviews_s = str(_review_count(row)) if row.get("userRatingCount") is not None else "—"
        rows.append(
            (
                str(rank),
                name,
                pid,
                rating_s,
                reviews_s,
                primary,
                src_s,
                acts,
                _coverage(pid, row, corpus_ids),
            )
        )

    body = f"""## Daftar lengkap coffee shop (gabungan semua fetch)

Tempat unik dari **gabungan** [`activity_place_ids.json`](activity_place_ids.json) dan [`activity_place_ids_coffee_shop.json`](activity_place_ids_coffee_shop.json).  
Hanya baris dengan `primaryType` / `types` = `cafe` atau `coffee_shop`.  
Urutan: total ulasan ↓, rating ↓.

**{len(rows)}** coffee shop.

{_md_table(rows, TABLE_HEADER_FULL)}
"""
    return body, len(rows)


def main() -> int:
    if not CAFE_JSON.is_file() or not COFFEE_SHOP_JSON.is_file():
        print("Butuh activity_place_ids.json dan activity_place_ids_coffee_shop.json", file=sys.stderr)
        return 1

    all_pids, union_activities, union_sources = _merge_fetch_sources(CAFE_JSON, COFFEE_SHOP_JSON)

    api_key, _ = resolve_api_key()
    session = requests.Session()
    details = _fetch_place_details(session, api_key, sorted(all_pids))
    corpus_ids = _corpus_place_ids()

    full_section, full_rows = _full_catalog_section(
        all_ids=all_pids,
        activities=union_activities,
        sources=union_sources,
        details=details,
        corpus_ids=corpus_ids,
    )

    cafe_section, cafe_rows = _section_for_source(
        title="## Fetch `cafe` (`activity_place_ids.json`)",
        json_path=CAFE_JSON,
        details=details,
        corpus_ids=corpus_ids,
        require_cafe_type=True,
        require_pontianak=False,
        table_header=TABLE_HEADER_CAFE,
        with_coverage=False,
    )
    coffee_section, coffee_rows = _section_for_source(
        title="## Fetch `coffee_shop` (`activity_place_ids_coffee_shop.json`)",
        json_path=COFFEE_SHOP_JSON,
        details=details,
        corpus_ids=corpus_ids,
        require_cafe_type=False,
        require_pontianak=True,
        table_header=TABLE_HEADER_COFFEE,
        with_coverage=True,
    )

    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    md = f"""# Ringkasan place_id fetch aktivitas (Pontianak)

Digenerate: `{generated}` via `scripts/ingest/places/build_activity_place_ids_summary.py`

Profil Google Places (New) per baris: **rating**, **userRatingCount**.  
Urutan: **total ulasan tertinggi**, lalu **rating tertinggi**.

Sumber fetch (keduanya `strictTypeFiltering=true`, `locationRestriction` persegi Pontianak):

- [`activity_place_ids.json`](activity_place_ids.json) — `includedType=cafe`
- [`activity_place_ids_coffee_shop.json`](activity_place_ids_coffee_shop.json) — `includedType=coffee_shop`

---

{full_section}

---

{cafe_section}

---

{coffee_section}

---

*Bagian cafe: hanya `primaryType` / `types` = cafe atau coffee_shop. Bagian coffee_shop: hanya bbox Pontianak atau ada di korpus staging/DB.*
"""
    OUTPUT_MD.write_text(md, encoding="utf-8")
    print(
        f"Wrote {OUTPUT_MD} (full={full_rows}, cafe={cafe_rows}, coffee_shop={coffee_rows})",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
