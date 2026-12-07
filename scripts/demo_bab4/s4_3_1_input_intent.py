"""
4.3.1 Input & Intent Validation (Query Understanding).

Menampilkan (1) gerbang validasi masukan pipeline, (2) sanitasi teks bebas, dan
(3) hasil pemahaman kueri untuk jalur pill atau free text.

Contoh:
  python scripts/demo_bab4/s4_3_1_input_intent.py --pills kerja,wifi_kencang
  python scripts/demo_bab4/s4_3_1_input_intent.py --query "wifi kencang buat wfc"
  python scripts/demo_bab4/s4_3_1_input_intent.py --query "tempat paling jelek"
  python scripts/demo_bab4/s4_3_1_input_intent.py --query "wifi kencang buat wfc" --fallback
"""

from __future__ import annotations

import argparse
import os
import sys

from _common import add_route_args, banner, clip, extract_intent, kv, line, parse_pills, section

DEMO_TEXT = 'Wifi KENCANG!!! buat wfc, #colokan banyak & tenang (maks 100 karakter) ' + 'x' * 40

GATE_CASES = (
    ('pill + teks bebas bersamaan', ['kerja'], 'wifi kencang'),
    ('tanpa masukan', [], ''),
    ('pill tidak dikenal', ['tidak_ada'], ''),
)


def _gate_result(prefs: list, query: str) -> tuple:
    from recommendation.pipeline import recommendation_pipeline_events

    for kind, payload in recommendation_pipeline_events(prefs, {'id': 0}, query_text=query):
        if kind == 'result':
            return payload
    return ({}, 0)


def show_gate() -> None:
    section('A. Gerbang validasi masukan (pipeline sungguhan, kasus tolak dini)')
    for label, prefs, query in GATE_CASES:
        body, status = _gate_result(prefs, query)
        print(f'  - {label}')
        print(f'      prefs={prefs} query_text={query!r}')
        print(f'      -> HTTP {status}: {body.get("message")}')


def show_sanitization() -> None:
    from free_text_intent import (
        MAX_FREE_TEXT_CHARS,
        is_valid_free_text_query,
        normalize_free_text_query,
    )

    section('B. Sanitasi teks bebas (normalize_free_text_query)')
    cleaned = normalize_free_text_query(DEMO_TEXT)
    kv('masukan mentah', clip(DEMO_TEXT, 200))
    kv('panjang mentah', len(DEMO_TEXT))
    kv('valid sebelum sanitasi', is_valid_free_text_query(DEMO_TEXT))
    kv('hasil sanitasi', repr(cleaned))
    kv('panjang hasil', f'{len(cleaned)} (batas {MAX_FREE_TEXT_CHARS})')
    kv('valid sesudah sanitasi', is_valid_free_text_query(cleaned))


def show_pill_route(pills: list) -> None:
    from pill_config import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING
    from recommendation.pipeline import _split_preference_pills

    section('C. Jalur pill (deterministik, tanpa LLM)')
    valid = [p for p in pills if p in PILL_MAPPING]
    unknown = [p for p in pills if p not in PILL_MAPPING]
    activity, attribute = _split_preference_pills(valid)
    kv('pill diminta', pills)
    kv('pill valid', valid)
    kv('pill tidak dikenal', unknown or '-')
    kv('pill aktivitas', activity)
    kv('pill atribut fasilitas', attribute)
    for pill in valid:
        spec = PILL_MAPPING[pill]
        layer = 'atribut' if pill in FACILITY_ATTRIBUTE_PILLS else 'aktivitas'
        print(f'\n  * {pill} [{layer}] - {PILL_LABELS.get(pill, pill)}')
        print(f'      definition   : {clip(spec.get("definition"), 110)}')
        print(f'      dense_query  : {spec.get("dense_query") or "-"}')
        print(f'      review_keywords: {len(spec.get("review_keywords") or [])} istilah')


def show_free_text_route(query: str) -> None:
    section('C. Jalur free text (ekstraksi intent LLM + klasifikasi kueri)')
    raw, intent, handling = extract_intent(query)
    tele = intent.get('telemetry') or {}
    kv('kueri ternormalisasi', repr(raw))
    kv('backend intent', tele.get('backend'))
    if tele.get('error'):
        kv('error intent', clip(tele.get('error'), 120))
    kv('keywords (-> BM25)', intent.get('keywords'))
    kv('keyword_expansions', intent.get('keyword_expansions') or '-')
    kv('dense_query (-> embedding)', intent.get('dense_query'))
    kv('matched_pill (hint saja)', intent.get('matched_pill'))
    kv(
        'query_class',
        f'{handling.get("query_class")} (sumber: {handling.get("query_class_source")})',
    )
    kv('early_exit', bool(handling.get('early_exit')))
    for key in ('response_message', 'impossible_detail', 'alternative_keywords'):
        if handling.get(key):
            kv(key, handling.get(key))


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.3.1.')
    add_route_args(parser)
    parser.add_argument(
        '--fallback',
        action='store_true',
        help='Matikan LLM intent (COFIND_FREE_TEXT_INTENT=false) untuk memperlihatkan jalur cadangan',
    )
    args = parser.parse_args()
    if args.fallback:
        os.environ['COFIND_FREE_TEXT_INTENT'] = 'false'

    banner('4.3.1 Input & Intent Validation (Query Understanding)')
    show_gate()
    show_sanitization()
    if args.pills:
        pills = parse_pills(args.pills)
        show_pill_route(pills)
    else:
        show_free_text_route(args.query)
    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
