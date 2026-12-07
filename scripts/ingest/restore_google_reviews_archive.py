#!/usr/bin/env python3
"""
Pulihkan ulasan dari arsip trim (JSON dari trim_google_reviews_by_star --archive).

  python scripts/ingest/restore_google_reviews_archive.py data/archives/foo.json --dry-run
  python scripts/ingest/restore_google_reviews_archive.py data/archives/foo.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from db_backend import get_connection  # noqa: E402
from review_text_normalize import compute_review_text_normalized  # noqa: E402
from google_reviews_snapshot_import import (  # noqa: E402
    GOOGLE_REVIEW_SOURCE,
    _publish_time_to_created_at,
    ensure_reviews_unified_schema,
)
from review_trim_archive import load_trim_archive  # noqa: E402
from shop_search_store import refresh_shop_search_document  # noqa: E402

REVIEW_COLS = (
    "user_id",
    "shop_id",
    "place_id",
    "rating",
    "review_text",
    "created_at",
    "updated_at",
    "review_source",
    "author_display_name",
    "relative_time",
    "external_publish_time",
)


def _parse_int(value) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def restore_archive(path: str | Path, *, dry_run: bool) -> dict:
    payload = load_trim_archive(path)
    rows = payload.get("reviews") or []
    if not isinstance(rows, list):
        raise ValueError("reviews bukan array")

    inserted = 0
    embedding_pending: list[tuple[int, str]] = []
    skipped_dup = 0
    skipped_missing_shop = 0
    place_ids: set[str] = set()

    conn = get_connection()
    ensure_reviews_unified_schema(conn)
    cur = conn.cursor()
    try:
        for row in rows:
            if not isinstance(row, dict):
                continue
            place_id = str(row.get("place_id") or "").strip()
            if not place_id:
                continue
            author = str(row.get("author_display_name") or "").strip() or "Google User"
            pub_int = _parse_int(row.get("external_publish_time"))

            cur.execute(
                """
                SELECT 1 FROM reviews
                WHERE place_id = ? AND review_source = ?
                  AND author_display_name = ? AND external_publish_time IS NOT DISTINCT FROM ?
                """,
                (place_id, GOOGLE_REVIEW_SOURCE, author, pub_int),
            )
            if cur.fetchone():
                skipped_dup += 1
                continue

            cur.execute("SELECT id FROM coffee_shops WHERE place_id = ?", (place_id,))
            shop_row = cur.fetchone()
            if not shop_row:
                skipped_missing_shop += 1
                continue
            shop_id = (
                shop_row[0]
                if shop_row and not isinstance(shop_row, dict)
                else shop_row.get("id")
            )

            rating_int = _parse_int(row.get("rating"))
            text = str(row.get("review_text") or "")
            created = row.get("created_at")
            if not created:
                created = _publish_time_to_created_at(pub_int)
            updated = row.get("updated_at") or created

            if dry_run:
                inserted += 1
                place_ids.add(place_id)
                continue

            cur.execute(
                """
                INSERT INTO reviews (
                    user_id, shop_id, place_id, rating, review_text,
                    review_text_normalized,
                    created_at, updated_at, review_source,
                    author_display_name, relative_time, external_publish_time
                )
                VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                RETURNING id
                """,
                (
                    shop_id,
                    place_id,
                    rating_int,
                    text,
                    compute_review_text_normalized(text),
                    created,
                    updated,
                    str(row.get("review_source") or GOOGLE_REVIEW_SOURCE),
                    author,
                    row.get("relative_time"),
                    pub_int,
                ),
            )
            new_row = cur.fetchone()
            if new_row and new_row[0] is not None and text.strip():
                embedding_pending.append((int(new_row[0]), text))
            inserted += 1
            place_ids.add(place_id)

        if not dry_run:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    if not dry_run and embedding_pending:
        # Ulasan hasil restore harus ikut lajur dense (ANN hanya melihat ulasan bervektor).
        from review_embedding_store import schedule_review_embedding_after_write

        for review_id, review_text in embedding_pending:
            try:
                schedule_review_embedding_after_write(review_id, review_text)
            except Exception:
                pass

    if not dry_run:
        for pid in sorted(place_ids):
            try:
                refresh_shop_search_document(pid)
            except Exception:
                pass

    return {
        "archive": str(path),
        "dry_run": dry_run,
        "candidates": len(rows),
        "inserted": inserted,
        "skipped_duplicate": skipped_dup,
        "skipped_missing_shop": skipped_missing_shop,
        "shops_touched": len(place_ids),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore ulasan google_places dari arsip trim")
    parser.add_argument("archive", type=Path, help="Path file JSON arsip")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if not args.archive.is_file():
        print(f"File tidak ada: {args.archive}", file=sys.stderr)
        return 1
    summary = restore_archive(args.archive, dry_run=bool(args.dry_run))
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())