"""
Fetch place_id per aktivitas — Places Text Search (New), includedType=coffee_shop.

    python scripts/ingest/places/fetch_activity_place_ids_coffee_shop.py -o data/activity_place_ids_coffee_shop.json
"""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS_PLACES = Path(__file__).resolve().parent
if str(_SCRIPTS_PLACES) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_PLACES))

from fetch_activity_place_ids_common import run_fetch  # noqa: E402


def main() -> int:
    return run_fetch(
        "coffee_shop",
        default_output="data/activity_place_ids_coffee_shop.json",
    )


if __name__ == "__main__":
    raise SystemExit(main())
