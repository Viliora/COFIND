#!/usr/bin/env python
"""
Catat label manual dari antrean ke data/eval/relevance_judgments_manual.json.

Usage:
  python scripts/eval/record_manual_labels.py 1=3 2=0 3=2 4=1
  python scripts/eval/record_manual_labels.py 5=2 --note 5="parkir sempit tapi ada"
  python scripts/eval/record_manual_labels.py --status

Format sama dengan relevance_judgments.json (dibaca relevance_metrics._load_judgments).
Label otomatis lama tidak disentuh.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUEUE = ROOT / 'data' / 'eval' / 'manual_label_queue.json'
OUT = ROOT / 'data' / 'eval' / 'relevance_judgments_manual.json'
ANNOTATOR = 'manual_1'

PROTOCOL = {
    'annotators': 1,
    'annotator_id': ANNOTATOR,
    'method': (
        'Pooling: gabungan top-7 dari semua varian yang dibandingkan (baseline, vektor per klausa, '
        'RRF k 5/10/20/40/100). Penilai buta terhadap varian; urutan acak (seed tetap).'
    ),
    'evidence_shown': 'nama toko, jumlah ulasan, jumlah ulasan memuat kata kunci, 3 kutipan teratas',
    'rubric': {
        '3': 'Sangat relevan: kebutuhan jelas terpenuhi, didukung beberapa ulasan',
        '2': 'Relevan: kebutuhan terpenuhi, bukti 1-2 ulasan',
        '1': 'Sedikit relevan: disinggung lemah atau ambigu',
        '0': 'Tidak relevan: tidak ada bukti atau bertentangan',
    },
    'relevant_threshold_recall': 'grade >= 1',
    'align_queries': 'data/eval/eval_queries.json',
}


def _load_out() -> dict:
    if OUT.is_file():
        return json.loads(OUT.read_text(encoding='utf-8'))
    return {
        'schema_version': 1,
        'description': 'Label relevansi 0-3 per (query, toko) oleh penilai manusia.',
        'protocol': PROTOCOL,
        'judgments': [],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('pairs', nargs='*', help='n=grade, n dari antrean')
    parser.add_argument('--note', action='append', default=[], help='n="catatan"')
    parser.add_argument('--status', action='store_true')
    args = parser.parse_args()

    queue = {int(it['n']): it for it in json.loads(QUEUE.read_text(encoding='utf-8'))['items']}
    data = _load_out()
    blocks = {b['query_id']: b for b in data['judgments']}
    notes = {int(k): v for k, v in (n.split('=', 1) for n in args.note)}

    for pair in args.pairs:
        n_str, grade_str = pair.split('=', 1)
        n, grade = int(n_str), int(grade_str)
        if grade not in (0, 1, 2, 3):
            raise SystemExit(f'grade {grade} untuk #{n} harus 0-3')
        item = queue[n]
        block = blocks.setdefault(item['query_id'], {'query_id': item['query_id'], 'labels': []})
        if block not in data['judgments']:
            data['judgments'].append(block)
        block['labels'] = [lb for lb in block['labels'] if lb['place_id'] != item['place_id']]
        block['labels'].append(
            {
                'place_id': item['place_id'],
                'grade': grade,
                'annotator': ANNOTATOR,
                'queue_n': n,
                'notes': notes.get(n, ''),
                'labeled_at': datetime.now(timezone.utc).isoformat(),
            }
        )

    if args.pairs:
        OUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')

    done = {lb['queue_n'] for b in data['judgments'] for lb in b['labels']}
    pending = [n for n in sorted(queue) if n not in done]
    print(
        json.dumps(
            {
                'labeled': len(done),
                'total': len(queue),
                'next': pending[:4],
            }
        )
    )
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
