"""Pembaca env COFIND_* terpusat."""

from __future__ import annotations

import os


def env_flag(name: str, default: bool) -> bool:
    raw = (os.getenv(name) or '').strip().lower()
    if not raw:
        return default
    return raw in ('1', 'true', 'yes', 'on')
