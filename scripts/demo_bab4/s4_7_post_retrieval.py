"""
4.7 Post-retrieval: bukti kutipan + Evidence Verifier (masih dalam Fase 2 pipeline).

Menjalankan retrieval lalu membangun evidence dan verifikasi kutipan seperti produksi
(relevansi embedding + polaritas leksikal).

Contoh:
  python scripts/demo_bab4/s4_7_post_retrieval.py --pills kerja --top-k 3
"""

from __future__ import annotations

import argparse
import sys

from _common import (
    EarlyExit,
    banner,
    block,
    build_query_bundle,
    clip,
    kv,
    line,
    load_profiles,
    parse_pills,
    run_retrieval_for_bundle,
    section,
)


def main() -> int:
    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.7.')
    parser.add_argument('--pills', required=True, metavar='LIST')
    parser.add_argument('--top-k', type=int, default=3)
    args = parser.parse_args()

    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.evidence import (
        _build_retrieval_evidence,
        _run_evidence_verification,
    )
    from recommendation.pipeline import _split_preference_pills
    from retrieval.hybrid import compile_activity_matcher

    banner('4.7 Post-Retrieval (evidence + Evidence Verifier)')
    pills = parse_pills(args.pills)
    try:
        bundle = build_query_bundle(pills, '')
    except EarlyExit:
        return 1

    profiles, _ = load_profiles()
    result = run_retrieval_for_bundle(profiles, bundle, top_k=args.top_k)
    activity, attribute = _split_preference_pills(list(bundle.pills))
    matcher = compile_activity_matcher(
        activity,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
    )

    scored = []
    for item in result.get('candidates') or []:
        profile = item.get('profile') or {}
        ev = _build_retrieval_evidence(
            profile,
            pills,
            query_text=result.get('query_text') or '',
            query_tokens=result.get('query_tokens') or [],
            activity_tokens=result.get('activity_tokens') or [],
            activity_query_text=result.get('activity_query_text') or '',
            attribute_tokens=result.get('attribute_tokens') or [],
            activity_matcher=matcher,
            activity_pills=activity,
            attribute_pills=attribute,
        )
        scored.append({'name': item.get('name'), 'place_id': item.get('place_id'), 'evidence': ev})

    verdicts, tele = _run_evidence_verification(
        [{'evidence': s['evidence']} for s in scored],
        pills,
    )

    section('A. Telemetri Evidence Verifier')
    kv('skipped', tele.get('skipped'))
    kv('quotes dinilai', tele.get('quotes'))
    kv('verdicts', tele.get('verdicts'))
    kv('supporting', tele.get('supporting'))
    kv('caveat', tele.get('caveat'))
    kv('irrelevant', tele.get('irrelevant'))
    kv('sumber relevansi', tele.get('relevance_source'))
    kv('relevance_ms', tele.get('relevance_ms'))

    for shop in scored:
        section(f'B. Kutipan — {shop.get("name")}')
        quotes = (shop.get('evidence') or {}).get('review_quotes') or []
        for i, row in enumerate(quotes[:4]):
            text = row.get('quote') or ''
            from generation.evidence_verifier import lookup_verdict

            verdict = lookup_verdict(verdicts, text)
            label = verdict.get('label') if isinstance(verdict, dict) else '-'
            print(f'  [{i}] label={label}  pill={row.get("pill")}')
            block(clip(text, 200), indent=6)

    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
