"""
Bangun data/review_vocab.txt: kosakata dikenal dari korpus ulasan, dipakai normalisasi
huruf berulang ("banyakkkk" -> "banyak") untuk memilih bentuk 1-huruf yang benar.

Hanya kata tanpa huruf berulang >= 3 yang dihitung; kata dengan frekuensi >= --min-freq
disimpan. Skrip hanya membaca tabel reviews.

  python scripts/ops/build_review_vocab.py
  python scripts/ops/build_review_vocab.py --min-freq 3 --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv

load_dotenv(ROOT / '.env')

from core.db import get_connection  # noqa: E402
from preprocessing.normalize import casefold_text, clean_format, tidy_whitespace_punct  # noqa: E402

OUT_PATH = ROOT / 'data' / 'review_vocab.txt'
_WORD_RE = re.compile(r'[a-z]{3,}')
_ELONGATED_RE = re.compile(r'([a-z])\1{2,}')


def build_vocab(*, min_freq: int) -> Counter:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute('SELECT review_text FROM reviews WHERE review_text IS NOT NULL')
    counts: Counter = Counter()
    for row in cur.fetchall() or []:
        raw = row[0] if not isinstance(row, dict) else row.get('review_text')
        text = casefold_text(tidy_whitespace_punct(clean_format(raw or '')))
        for word in _WORD_RE.findall(text):
            if not _ELONGATED_RE.search(word):
                counts[word] += 1
    conn.close()
    return Counter({w: c for w, c in counts.items() if c >= min_freq})


def main() -> int:
    parser = argparse.ArgumentParser(description='Bangun kosakata korpus ulasan')
    parser.add_argument('--min-freq', type=int, default=2)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    vocab = build_vocab(min_freq=max(1, args.min_freq))
    print({'words': len(vocab), 'min_freq': args.min_freq, 'dry_run': args.dry_run})
    if not args.dry_run:
        lines = [
            f'{word}\t{count}'
            for word, count in sorted(vocab.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        OUT_PATH.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        print(f'Saved: {OUT_PATH}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
