"""
4.4.2.1 Pembentukan teks kueri dense (pill dense_query / free-text dense_query).

Contoh:
  python scripts/demo_bab4/s4_4_2_1_dense_query_text.py --pills kerja,wifi_kencang
  python scripts/demo_bab4/s4_4_2_1_dense_query_text.py --query "tenang buat belajar deket kampus"
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    EarlyExit,
    add_route_args,
    banner,
    build_query_bundle,
    kv,
    line,
    parse_pills,
    section,
)


def main() -> int:
    from query.pills import PILL_LABELS, PILL_MAPPING
    from retrieval.dense import _embedding_encode_text, _uses_e5_prefix
    from retrieval.hybrid import build_dense_query_text

    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.4.2.1.')
    add_route_args(parser)
    args = parser.parse_args()

    banner('4.4.2.1 Pembentukan Teks Query Dense')
    try:
        bundle = build_query_bundle(parse_pills(args.pills), args.query or '')
    except EarlyExit as stop:
        print(f'Kueri dihentikan: {stop}')
        return 0

    section('A. Teks dense yang diteruskan ke embed_query_vector / ANN')
    if bundle.route == 'pill':
        for pill in bundle.pills:
            spec = PILL_MAPPING.get(pill) or {}
            kv(f'dense_query [{pill}]', spec.get('dense_query') or '(fallback definition/label)')
        full = build_dense_query_text(
            bundle.pills,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
        )
        kv('gabungan (Fase 2)', full)
    else:
        kv('kueri mentah', bundle.raw_query)
        kv('dense_query (LLM)', bundle.dense_text)

    section('B. Awalan model E5 saat encoding')
    kv('model memakai awalan query:/passage:', _uses_e5_prefix())
    sample = bundle.dense_text or 'cocok buat kerja'
    kv('passage (ulasan)', _embedding_encode_text(sample[:80], role='passage'))
    kv('query (kueri)', _embedding_encode_text(sample[:80], role='query'))
    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
