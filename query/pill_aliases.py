"""Map kunci pill lama ke kanonik (rename aktivitas)."""

from __future__ import annotations

# Pill rekomendasi (API + PILL_MAPPING)
PILL_KEY_ALIASES: dict[str, str] = {
    'instagrammable': 'photogenic',
    'meeting_sosialisasi': 'meeting',
    'nongkrong_hangout': 'hangout',
}


def normalize_pill_key(raw: str) -> str:
    key = str(raw or '').strip().lower()
    if not key:
        return key
    return PILL_KEY_ALIASES.get(key, key)


def normalize_pill_keys(prefs: list | tuple | None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in prefs or []:
        canonical = normalize_pill_key(str(raw).strip())
        if not canonical or canonical in seen:
            continue
        seen.add(canonical)
        out.append(canonical)
    return out
