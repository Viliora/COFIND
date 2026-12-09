"""Lokasi bersama untuk cache runtime Cofind.

Folder cache/ di-gitignore. Dipakai embedding semantik dan verdict evidence. Bukan source tree frontend.
"""

from __future__ import annotations

import os

# core/paths.py -> naik satu tingkat ke root repo
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE_DIR = os.path.join(REPO_ROOT, 'cache')
