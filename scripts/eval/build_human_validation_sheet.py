#!/usr/bin/env python
"""
Lembar validasi manusia untuk penilai LLM (RAGAS) — 40 pasangan kueri–jawaban.

  python scripts/eval/build_human_validation_sheet.py
  python scripts/eval/build_human_validation_sheet.py --dataset data/eval/ragas_cases_40.jsonl --seed 7

Keluaran di data/eval/human_validation/:
  validasi_penilai_1.csv, validasi_penilai_2.csv   lembar identik, urutan diacak berbeda per penilai
  validation_key.json                              KUNCI privat: pair_id -> id kasus RAGAS

Lembar TIDAK memuat skor RAGAS (penilaian buta). Tiga pertanyaan per pasangan, isi: ya / sebagian / tidak
  q1_didukung_kutipan   padanan Faithfulness
  q2_sesuai_kebutuhan   padanan Response Relevancy
  q3_kutipan_relevan    padanan Context Relevance
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = Path(__file__).resolve().parent
for _p in (ROOT, EVAL_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ragas_dataset import load_cases, normalize_case  # noqa: E402

DEFAULT_DATASET = ROOT / 'data' / 'eval' / 'ragas_cases_40.jsonl'
DEFAULT_OUT = ROOT / 'data' / 'eval' / 'human_validation'
RATERS = ('1', '2')
QUESTIONS = ('q1_didukung_kutipan', 'q2_sesuai_kebutuhan', 'q3_kutipan_relevan')


def main() -> int:
    parser = argparse.ArgumentParser(description='Bangun lembar validasi manusia (buta).')
    parser.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--limit', type=int, default=40)
    args = parser.parse_args()

    if not args.dataset.is_file():
        print(
            f'Dataset tidak ada: {args.dataset}. Jalankan export_ragas_dataset.py dulu.',
            file=sys.stderr,
        )
        return 1

    cases = []
    for raw in load_cases(args.dataset):
        row = normalize_case(raw)
        if raw.get('export_error') or not row['response'] or not row['retrieved_contexts']:
            print(f'Lewati {raw.get("id")}: {raw.get("export_error") or "jawaban/konteks kosong"}')
            continue
        cases.append((raw, row))
    cases = cases[: args.limit]
    if not cases:
        print('Tidak ada pasangan yang bisa dinilai.', file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    key = {}
    items = []
    for i, (raw, row) in enumerate(cases, start=1):
        pair_id = f'V{i:02d}'
        key[pair_id] = {
            'case_id': raw.get('id'),
            'query_id': raw.get('query_id'),
            'rank': raw.get('rank'),
            'route': raw.get('route'),
        }
        quotes = '\n'.join(f'{n}. {q}' for n, q in enumerate(row['retrieved_contexts'], start=1))
        items.append(
            {
                'pair_id': pair_id,
                'kueri_pengguna': row['user_input'],
                'jawaban_sistem': row['response'],
                'kutipan_ulasan': quotes,
            }
        )

    header = [
        'pair_id',
        'kueri_pengguna',
        'jawaban_sistem',
        'kutipan_ulasan',
        *QUESTIONS,
        'catatan',
    ]
    for rater in RATERS:
        order = items[:]
        random.Random(f'{args.seed}-{rater}').shuffle(order)
        path = args.out / f'validasi_penilai_{rater}.csv'
        with path.open('w', encoding='utf-8-sig', newline='') as fh:
            writer = csv.writer(fh)
            writer.writerow(header)
            for it in order:
                writer.writerow(
                    [
                        it['pair_id'],
                        it['kueri_pengguna'],
                        it['jawaban_sistem'],
                        it['kutipan_ulasan'],
                        '',
                        '',
                        '',
                        '',
                    ]
                )
        print(f'Tulis {path} ({len(order)} pasangan)')

    (args.out / 'validation_key.json').write_text(
        json.dumps(
            {'dataset': str(args.dataset), 'seed': args.seed, 'pairs': key},
            ensure_ascii=False,
            indent=1,
        ),
        encoding='utf-8',
    )
    print(f'Kunci: {args.out / "validation_key.json"} (jangan dibagikan ke penilai)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
