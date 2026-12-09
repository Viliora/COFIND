#!/usr/bin/env python3
"""Top-up bintang 5 sisa toko (SerpAPI), tanpa embedding."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts' / 'ingest'))
load_dotenv(ROOT / '.env')
os.environ.setdefault('COFIND_DEFER_REVIEW_EMBEDDING', '1')

from fetch_star5_topup import (  # noqa: E402
    _count_star5,
    _load_all_shops,
    _resolve_sort_phases,
    topup_shop,
)


def main() -> int:
    target = 20
    shops = [s for s in _load_all_shops() if _count_star5(str(s['place_id'])) < target]
    sort = _resolve_sort_phases('relevant', provider='serpapi')
    print(f'remaining {len(shops)}', flush=True)
    total_ins = 0
    for i, shop in enumerate(shops, 1):
        print(f'[{i}/{len(shops)}] {shop.get("name")}', flush=True)
        out = topup_shop(
            shop,
            provider='serpapi',
            target=target,
            sort_phases=sort,
            delay=2.0,
            dry_run=False,
        )
        if out.get('error'):
            print(f'  ERROR: {out["error"]}', flush=True)
            continue
        total_ins += int(out.get('inserted') or 0)
        print(
            f'  insert={out.get("inserted")} dup={out.get("dup")} → {out.get("after")}/{target}',
            flush=True,
        )
    print(f'done total_insert={total_ins}', flush=True)
    print('Embedding: python scripts/ops/backfill_review_embeddings.py', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
