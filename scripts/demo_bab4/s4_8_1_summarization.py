"""
4.8.1 Summarization (LLM tergrounding + fallback deterministik).

Contoh:
  python scripts/demo_bab4/s4_8_1_summarization.py --pills kerja,wifi_kencang --save docs/examples/bab4-pipeline.json
  python scripts/demo_bab4/s4_8_1_summarization.py --load docs/examples/bab4-pipeline.json
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    add_run_cache_args,
    banner,
    block,
    clip,
    get_pipeline_run,
    kv,
    line,
    section,
    stat_dict,
)


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.8.1.')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--pills', metavar='LIST')
    group.add_argument('--query', metavar='TEXT')
    add_run_cache_args(parser)
    args = parser.parse_args()

    from generation.grounding import grounding_check_enabled
    from recommendation.config import (
        COFIND_SUMMARY_MIN_CHARS,
        COFIND_SUMMARY_MIN_SENTENCES,
    )

    banner('4.8.1 Summarization')
    kv('COFIND_LLM_GROUNDING_CHECK', grounding_check_enabled())
    kv('COFIND_SUMMARY_MIN_CHARS', COFIND_SUMMARY_MIN_CHARS)
    kv('min kalimat', COFIND_SUMMARY_MIN_SENTENCES)

    body, status = get_pipeline_run(args)
    stage = stat_dict(body, 'stage_ms')
    section('A. Waktu tahap')
    kv('llm_summary_ms', stage.get('llm_summary_ms'))
    kv('summary_llm_count', stage.get('summary_llm_count'))
    kv('summary_fallback_count', stage.get('summary_fallback_count'))

    section('B. Ringkasan per toko')
    for rec in body.get('recommendations') or []:
        print(f'\n  * {rec.get("name")} ({rec.get("place_id")})')
        block(rec.get('explanation') or rec.get('summary') or '(kosong)', indent=6)
        quotes = ((rec.get('supporting_evidence') or {}).get('modal_display_quotes') or [])[:2]
        for q in quotes:
            print(f'      kutipan modal: {clip(q.get("quote") if isinstance(q, dict) else q, 100)}')

    print()
    print(line('='))
    return 0 if status < 400 else 1


if __name__ == '__main__':
    sys.exit(main())
