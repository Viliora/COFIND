"""
Fetch aktivitas: includedType=cafe, strictTypeFiltering=true → data/activity_place_ids.json.

Profil sama dengan fetch_activity_place_ids_cafe.py (file output berbeda).
Untuk coffee_shop: fetch_activity_place_ids_coffee_shop.py.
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
        "cafe",
        default_output="data/activity_place_ids.json",
    )


if __name__ == "__main__":
    raise SystemExit(main())
