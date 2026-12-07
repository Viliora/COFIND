"""Logika bersama fetch place_id per aktivitas (Text Search New)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from places_api_client import (  # noqa: E402
    NEW_SEARCH_FIELD_MASK_ID_ONLY,
    PONTIANAK_LATITUDE,
    PONTIANAK_LONGITUDE,
    PONTIANAK_SEARCH_RADIUS_METERS,
    activity_text_search_request_body,
    collect_place_ids_text_search_new,
    resolve_api_key,
)

_SCRIPTS_PLACES = Path(__file__).resolve().parent
if str(_SCRIPTS_PLACES) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_PLACES))

from activity_text_search_queries import ACTIVITY_TEXT_SEARCH_QUERIES  # noqa: E402

load_dotenv(ROOT / ".env")

VALID_INCLUDED_TYPES = frozenset({"cafe", "coffee_shop"})


def _load_place_ids_from_db() -> list[str]:
    from db_backend import dict_from_row, get_connection

    conn = get_connection()
    try:
        cur = conn.cursor()
        rows = cur.execute("SELECT place_id FROM coffee_shops ORDER BY place_id").fetchall()
        return [
            str((dict_from_row(cur, row) or {}).get("place_id") or "").strip()
            for row in rows
            if str((dict_from_row(cur, row) or {}).get("place_id") or "").strip()
        ]
    finally:
        conn.close()


def _load_place_ids_from_json(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    ids: list[str] = []
    for key in ("existing_place_ids", "place_ids"):
        for pid in data.get(key) or []:
            text = str(pid).strip()
            if text:
                ids.append(text)
    for shop in data.get("shops") or []:
        text = str(shop.get("place_id") or shop.get("db_place_id") or "").strip()
        if text:
            ids.append(text)
    seen: set[str] = set()
    out: list[str] = []
    for pid in ids:
        if pid in seen:
            continue
        seen.add(pid)
        out.append(pid)
    return out


def filter_place_ids(raw: list[str], allow: set[str] | None) -> list[str]:
    if not allow:
        return list(raw)
    return [pid for pid in raw if pid in allow]


def _activities_to_run(keys: set[str] | None) -> list[dict[str, Any]]:
    items = list(ACTIVITY_TEXT_SEARCH_QUERIES)
    if not keys:
        return items
    return [item for item in items if str(item["key"]) in keys]


def search_request_metadata(*, included_type: str, legacy: bool) -> dict[str, Any]:
    if legacy:
        return {
            "profile": "legacy_rectangle",
            "languageCode": "id",
            "includedType": None,
            "strictTypeFiltering": False,
        }
    sample = activity_text_search_request_body("contoh kueri", included_type=included_type)
    return {
        "profile": f"activity_{included_type}_strict_pontianak",
        "languageCode": sample.get("languageCode"),
        "includedType": sample.get("includedType"),
        "strictTypeFiltering": sample.get("strictTypeFiltering"),
        "locationRestriction": sample.get("locationRestriction"),
        "pontianak_center": {
            "latitude": PONTIANAK_LATITUDE,
            "longitude": PONTIANAK_LONGITUDE,
        },
    }


def run_fetch(
    included_type: str,
    *,
    default_output: str,
    argv: list[str] | None = None,
) -> int:
    place_type = included_type.strip()
    if place_type not in VALID_INCLUDED_TYPES:
        print(
            f"included_type tidak valid: {place_type!r} "
            f"(harus cafe atau coffee_shop)",
            file=sys.stderr,
        )
        return 1

    parser = argparse.ArgumentParser(
        description=(
            f"Text Search (New) per aktivitas, includedType={place_type} "
            "→ place_id (tanpa DB write)."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        default=default_output,
        help=f"Path JSON (default: {default_output})",
    )
    parser.add_argument("--activity", default="", help="Kunci aktivitas dipisah koma")
    parser.add_argument("--from-db", action="store_true")
    parser.add_argument("--staging", default="")
    parser.add_argument("--place-ids", default="")
    parser.add_argument("--only-known", action="store_true")
    parser.add_argument("--legacy-search", action="store_true")
    parser.add_argument("--max-pages", type=int, default=3)
    parser.add_argument("--delay", type=float, default=0.4)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    selected_keys: set[str] | None = None
    if args.activity.strip():
        selected_keys = {p.strip() for p in args.activity.split(",") if p.strip()}
        unknown = selected_keys - {str(i["key"]) for i in ACTIVITY_TEXT_SEARCH_QUERIES}
        if unknown:
            print(f"Kunci aktivitas tidak dikenal: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 1

    activities = _activities_to_run(selected_keys)
    if not activities:
        print("Tidak ada aktivitas dipilih.", file=sys.stderr)
        return 1

    allowlist: list[str] = []
    if args.from_db:
        try:
            allowlist.extend(_load_place_ids_from_db())
        except Exception as exc:
            print(f"Gagal baca database: {exc}", file=sys.stderr)
            return 1
    if args.staging.strip():
        path = Path(args.staging)
        if not path.is_file():
            print(f"File staging tidak ditemukan: {path}", file=sys.stderr)
            return 1
        allowlist.extend(_load_place_ids_from_json(path))
    if args.place_ids.strip():
        path = Path(args.place_ids)
        if not path.is_file():
            print(f"File place-ids tidak ditemukan: {path}", file=sys.stderr)
            return 1
        allowlist.extend(
            line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
        )

    allow_set: set[str] | None = set(allowlist) if allowlist else None
    if args.only_known and not allow_set:
        print("--only-known butuh --from-db, --staging, atau --place-ids", file=sys.stderr)
        return 1

    search_meta = search_request_metadata(included_type=place_type, legacy=bool(args.legacy_search))

    if args.dry_run:
        payload = {
            "dry_run": True,
            "included_type": place_type,
            "field_mask": NEW_SEARCH_FIELD_MASK_ID_ONLY,
            "search_request": search_meta,
            "only_known": bool(args.only_known),
            "allowlist_count": len(allow_set or []),
            "activities": [
                {
                    "key": item["key"],
                    "label": item["label"],
                    "text_query": item["text_query"],
                }
                for item in activities
            ],
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
        if args.output:
            out = Path(args.output)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(text, encoding="utf-8")
        else:
            print(text)
        return 0

    api_key, key_source = resolve_api_key()
    session = requests.Session()
    activity_rows: list[dict[str, Any]] = []
    errors = 0
    by_place: dict[str, list[str]] = {}

    for i, item in enumerate(activities):
        if i > 0 and args.delay > 0:
            time.sleep(args.delay)
        key = str(item["key"])
        query = str(item["text_query"])
        raw_ids, meta = collect_place_ids_text_search_new(
            session,
            api_key,
            query,
            max_pages=max(1, min(10, int(args.max_pages))),
            activity_profile=not args.legacy_search,
            activity_included_type=place_type,
        )
        if meta.get("error"):
            errors += 1
            print(f"[{place_type}:{key}] API error: {meta.get('error')[:300]}", file=sys.stderr)
        filtered = filter_place_ids(raw_ids, allow_set if args.only_known else None)
        for pid in filtered:
            by_place.setdefault(pid, []).append(key)
        activity_rows.append(
            {
                "key": key,
                "label": item["label"],
                "text_query": query,
                "place_ids": filtered,
                "raw_place_id_count": len(raw_ids),
                "filtered_place_id_count": len(filtered),
                "pages_fetched": meta.get("pages_fetched"),
                "error": meta.get("error"),
            }
        )
        print(
            f"[{place_type}:{key}] raw={len(raw_ids)} filtered={len(filtered)} "
            f"pages={meta.get('pages_fetched')}",
            file=sys.stderr,
        )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "api": "places_search_text_new",
        "included_type": place_type,
        "api_key_env": key_source,
        "field_mask": NEW_SEARCH_FIELD_MASK_ID_ONLY,
        "search_request": search_meta,
        "only_known": bool(args.only_known),
        "allowlist_count": len(allow_set or []),
        "activity_count": len(activity_rows),
        "error_count": errors,
        "activities": activity_rows,
        "by_place_id": {pid: sorted(keys) for pid, keys in sorted(by_place.items())},
    }

    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.output:
        out_path = args.output
        parent = os.path.dirname(out_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Disimpan: {out_path}", file=sys.stderr)
    else:
        print(text)

    return 0 if errors == 0 else 1
