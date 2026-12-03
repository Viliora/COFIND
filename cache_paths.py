"""Lokasi bersama untuk cache runtime Cofind.

Folder cache/ di-gitignore. Dipakai embedding semantik dan verdict evidence. Bukan source tree frontend.
"""

from __future__ import annotations

import os

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
