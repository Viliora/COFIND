#!/usr/bin/env python3
"""
Bangkitkan / validasi data/lexicon/query_expansion.json (offline).

Skema v2 per pill — expansion_groups:
  standard (1), typo (1-2), english (1-2), local Pontianak/Kalbar (1) → max 5 frasa.

- --validate : cek kelengkapan vs PILL_MAPPING dan slot policy
- --flatten  : tulis field legacy `expansions` dari groups (debug)
- --print-prompt : cetak prompt batch LLM (tanpa API)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_PATH = ROOT / 'data' / 'lexicon' / 'query_expansion.json'
MAX_PER_PILL = 5
GROUP_LIMITS: Dict[str, int] = {
    'standard': 1,
    'typo': 2,
    'english': 2,
    'local': 1,
}
GROUP_MIN: Dict[str, int] = {
    'standard': 1,
    'typo': 1,
    'english': 1,
    'local': 1,
}

PROMPT_TEMPLATE = """Saya punya aplikasi rekomendasi kafe di Pontianak.
Isi expansion_groups untuk pill berikut (tanpa kata umum: enak, tempat, kafe).

Pill: {pill_id}
Label: {label}
Kategori: {category}

Keluaran HANYA JSON:
{{
  "expansion_groups": {{
    "standard": ["..."],
    "typo": ["...", "..."],
    "english": ["...", "..."],
    "local": ["..."]
  }}
}}

Aturan:
1. standard (1): istilah resmi pill/dokumentasi.
2. typo (1-2): salah ketik/penulisan cepat populer.
3. english (1-2): istilah/menu/branding Inggris di kafe.
4. local (1): slang Pontianak / Kalbar.
Total frasa: 4-5.
"""


def _load(path: Path) -> dict:
    if not path.is_file():
        return {'schema_version': 2, 'global': {'stop_terms': []}, 'pills': {}}
    return json.loads(path.read_text(encoding='utf-8'))


def _flatten_groups(groups: dict) -> List[str]:
    out: List[str] = []
    for key in ('standard', 'typo', 'english', 'local'):
        cap = GROUP_LIMITS.get(key, 2)
        items = groups.get(key) or []
        if not isinstance(items, list):
            continue
        for term in items[:cap]:
            text = str(term or '').strip()
            if text:
                out.append(text)
    return out


def _validate_groups(pill_id: str, groups: object) -> List[str]:
    errors: List[str] = []
    if not isinstance(groups, dict):
        return [f'{pill_id}: expansion_groups wajib objek']
    for key, lo in GROUP_MIN.items():
        items = groups.get(key) or []
        hi = GROUP_LIMITS.get(key, 2)
        if not isinstance(items, list):
            errors.append(f'{pill_id}.{key}: bukan list')
            continue
        n = len([t for t in items if str(t or '').strip()])
        if n < lo:
            errors.append(f'{pill_id}.{key}: butuh min {lo}, ada {n}')
        if n > hi:
            errors.append(f'{pill_id}.{key}: max {hi}, ada {n}')
    flat = _flatten_groups(groups)
    if len(flat) > MAX_PER_PILL:
        errors.append(f'{pill_id}: total {len(flat)} frasa (max {MAX_PER_PILL})')
    if len(flat) < 4:
        errors.append(f'{pill_id}: total {len(flat)} frasa (min 4)')
    return errors


def validate(path: Path) -> int:
    from pill_config import PILL_MAPPING

    data = _load(path)
    pills = data.get('pills') or {}
    errors: List[str] = []
    for pill_id in PILL_MAPPING:
        if pill_id not in pills:
            errors.append(f'missing pill: {pill_id}')
            continue
        entry = pills.get(pill_id) or {}
        if not isinstance(entry, dict):
            errors.append(f'{pill_id}: entry bukan objek')
            continue
        groups = entry.get('expansion_groups')
        if groups is None and entry.get('expansions'):
            if len(entry['expansions']) > MAX_PER_PILL:
                errors.append(f'{pill_id}: legacy expansions > {MAX_PER_PILL}')
            continue
        errors.extend(_validate_groups(pill_id, groups))
    for pid in pills:
        if pid not in PILL_MAPPING:
            errors.append(f'unknown pill in JSON: {pid}')
    print(f'schema_version={data.get("schema_version")}, pills json={len(pills)}')
    if errors:
        for e in errors:
            print('ERROR:', e)
        return 1
    print('OK: query_expansion.json valid')
    return 0


def flatten_legacy(path: Path) -> None:
    data = _load(path)
    for spec in (data.get('pills') or {}).values():
        if not isinstance(spec, dict):
            continue
        groups = spec.get('expansion_groups')
        if isinstance(groups, dict):
            spec['expansions'] = _flatten_groups(groups)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'flatten legacy expansions -> {path}')


def print_prompt() -> None:
    from pill_config import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING

    for pill_id in sorted(PILL_MAPPING.keys()):
        category = 'fasilitas' if pill_id in FACILITY_ATTRIBUTE_PILLS else 'aktivitas'
        label = PILL_LABELS.get(pill_id, pill_id)
        print('---')
        print(PROMPT_TEMPLATE.format(pill_id=pill_id, label=label, category=category))
        print()


def main() -> int:
    parser = argparse.ArgumentParser(description='Query expansion JSON offline')
    parser.add_argument('--path', type=Path, default=DEFAULT_PATH)
    parser.add_argument('--validate', action='store_true')
    parser.add_argument('--flatten', action='store_true')
    parser.add_argument('--print-prompt', action='store_true')
    args = parser.parse_args()
    if args.flatten:
        flatten_legacy(args.path)
    if args.print_prompt:
        print_prompt()
    if args.validate or (not args.flatten and not args.print_prompt):
        return validate(args.path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
