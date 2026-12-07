"""
Lembar anotasi set gold need coverage (data/eval/need_gold.json).

Langkah:
  1. --select-shops   pilih 3 toko per query bila belum ada: 1 teratas semantik (rata-rata
                      kemiripan ulasan terbaik per need), 1 teratas leksikal (jumlah need yang
                      frasanya muncul), 1 acak (seed tetap). Sel verdict diisi null.
  2. (selalu)         tulis data/eval/human_validation/need_gold_sheet.md: grid need x toko per
                      query + SEMUA ulasan bernomor per toko (bukan hanya hasil saring sistem,
                      supaya verifikator tidak bias recall).
  3. --candidates P   tulis kandidat recall luas per sel (leksikal terms+recall_terms dan
                      8 klausa semantik teratas ambang 0.75) untuk mempercepat drafting.

Contoh:
  python scripts/eval/build_need_gold_sheet.py --select-shops --candidates tmp/need_candidates.md
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from typing import Dict, List

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

GOLD_PATH = os.path.join(ROOT, 'data', 'eval', 'need_gold.json')
SHEET_PATH = os.path.join(ROOT, 'data', 'eval', 'human_validation', 'need_gold_sheet.md')


def load_gold(path: str = GOLD_PATH) -> dict:
    with open(path, 'r', encoding='utf-8') as handle:
        return json.load(handle)


def save_gold(gold: dict, path: str = GOLD_PATH) -> None:
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(gold, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


def load_corpus() -> Dict[str, dict]:
    """place_id -> {name, reviews} untuk semua toko (tanpa LLM)."""
    from dotenv import load_dotenv

    load_dotenv(os.path.join(ROOT, '.env'))
    from recommendation.wiring import ensure_recommendation_wiring

    ensure_recommendation_wiring()
    import recommendation.helpers as h
    from preprocessing.review_text import review_display_text
    from retrieval.search_store import list_coffee_shop_place_ids, load_coffee_shop_profile

    ids = list_coffee_shop_place_ids()
    by_place = h.get_reviews_for_recommendation_batch(ids).get('by_place') or {}
    corpus = {}
    for pid in ids:
        reviews = [r for r in by_place.get(pid) or [] if review_display_text(r)]
        corpus[pid] = {
            'name': (load_coffee_shop_profile(pid) or {}).get('name') or pid,
            'reviews': reviews,
        }
    return corpus


def _system_needs(query: dict) -> List[dict]:
    """Needs untuk sistem: id/label/query/terms saja (recall_terms tidak ikut)."""
    return [
        {
            'id': n['id'],
            'label': n['label'],
            'query': n['query'],
            'terms': [n['label'], *n.get('terms', [])],
        }
        for n in query['needs']
    ]


def select_shops(gold: dict, corpus: Dict[str, dict]) -> int:
    from generation import need_evidence as ne
    from preprocessing.review_text import review_display_text
    from retrieval.dense import score_reviews_by_id

    rng = random.Random(int(gold.get('seed') or 42))
    changed = 0
    for query in gold['queries']:
        if query.get('shops'):
            continue
        needs = _system_needs(query)
        sem_scores, lex_scores = {}, {}
        for pid, shop in corpus.items():
            items = [(r.get('id'), review_display_text(r)) for r in shop['reviews']]
            per_need = []
            lex_needs = 0
            for need in needs:
                scores, _ = score_reviews_by_id(need['query'], items)
                per_need.append(max(scores) if scores else 0.0)
                lex_needs += 1 if ne._lexical_hits(shop['reviews'], need['terms']) else 0
            sem_scores[pid] = sum(per_need) / max(1, len(per_need))
            lex_scores[pid] = lex_needs
        sem_top = max(sem_scores, key=sem_scores.get)
        lex_rank = sorted(lex_scores, key=lambda p: (-lex_scores[p], -sem_scores[p]))
        lex_top = next(p for p in lex_rank if p != sem_top)
        rest = sorted(p for p in corpus if p not in (sem_top, lex_top))
        rand_pid = rng.choice(rest)
        query['shops'] = []
        for pid, how in ((sem_top, 'semantic_top'), (lex_top, 'lexical_top'), (rand_pid, 'random')):
            query['shops'].append(
                {
                    'place_id': pid,
                    'name': corpus[pid]['name'],
                    'selected_by': how,
                    'judgments': [
                        {
                            'need_id': n['id'],
                            'gold_verdict': None,
                            'gold_review_ids': [],
                            'note': '',
                            'status': 'todo',
                        }
                        for n in query['needs']
                    ],
                }
            )
        changed += 1
        print(f'{query["qid"]}: {[s["name"] for s in query["shops"]]}')
    return changed


def _review_line(idx: int, review: dict) -> str:
    from preprocessing.review_text import review_display_text

    text = ' '.join(review_display_text(review).split())
    return f'- **r{review.get("id")}** (#{idx}, rating {review.get("rating")}): {text}'


def write_sheet(gold: dict, corpus: Dict[str, dict], path: str = SHEET_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = [
        '# Lembar verifikasi set gold need coverage',
        '',
        'Cara verifikasi: untuk tiap query, periksa grid verdict (draf Claude) terhadap ulasan '
        'lengkap toko di bagian bawah. Koreksi `gold_verdict` / `gold_review_ids` di '
        '`data/eval/need_gold.json` lalu ubah `status` menjadi `verified`.',
        '',
        'Panduan verdict:',
    ]
    for key, desc in (gold.get('verdict_guide') or {}).items():
        lines.append(f'- `{key}`: {desc}')
    used = []
    for query in gold['queries']:
        lines += ['', f'## {query["qid"]} — {query["query"]}', '']
        for need in query['needs']:
            lines.append(f'- **{need["id"]} {need["label"]}**: {need["query"]}')
        for shop in query.get('shops') or []:
            if shop['place_id'] not in used:
                used.append(shop['place_id'])
            lines += [
                '',
                f'### {shop["name"]} ({shop["selected_by"]}) — lihat [ulasan](#{_anchor(shop["place_id"])})',
                '',
            ]
            lines.append('| need | verdict | review_ids | catatan | status |')
            lines.append('|---|---|---|---|---|')
            by_need = {j['need_id']: j for j in shop['judgments']}
            for need in query['needs']:
                j = by_need.get(need['id']) or {}
                ids = ', '.join(f'r{r}' for r in j.get('gold_review_ids') or [])
                note = str(j.get('note') or '').replace('|', '/')
                lines.append(
                    f'| {need["id"]} {need["label"]} | {j.get("gold_verdict")} | {ids} | {note} | {j.get("status")} |'
                )
    lines += ['', '---', '', '# Ulasan lengkap per toko']
    for pid in used:
        shop = corpus[pid]
        lines += [
            '',
            f'<a id="{_anchor(pid)}"></a>',
            f'## {shop["name"]} ({len(shop["reviews"])} ulasan)',
            '',
        ]
        lines += [_review_line(i + 1, r) for i, r in enumerate(shop['reviews'])]
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    print(f'Sheet: {path}')


def _anchor(pid: str) -> str:
    return 'shop-' + ''.join(ch for ch in pid.lower() if ch.isalnum())[:24]


def write_candidates(gold: dict, corpus: Dict[str, dict], path: str) -> None:
    """Kandidat recall luas per sel untuk drafting verdict."""
    from generation import need_evidence as ne
    from preprocessing.review_text import review_display_text
    from retrieval.dense import match_reviews, score_reviews_by_id

    lines = []
    for query in gold['queries']:
        lines.append(f'\n# {query["qid"]} {query["query"]}')
        for shop in query.get('shops') or []:
            reviews = corpus[shop['place_id']]['reviews']
            texts = [review_display_text(r) for r in reviews]
            lines.append(f'\n## {shop["name"]}')
            for need in query['needs']:
                lines.append(f'### {need["id"]} {need["label"]}')
                found = {}
                recall = [need['label'], *need.get('terms', []), *need.get('recall_terms', [])]
                for idx in ne._lexical_hits(reviews, recall):
                    clause = ne._best_lexical_clause(texts[idx], recall) or texts[idx][:160]
                    found[idx] = f'lex | {clause[:170]}'
                items = [(r.get('id'), t) for r, t in zip(reviews, texts)]
                scores, _ = score_reviews_by_id(need['query'], items)
                ranked = sorted(range(len(reviews)), key=lambda i: -scores[i])[:8]
                matches, _ = match_reviews(
                    [{'text': texts[i]} for i in ranked],
                    [need['query']],
                    threshold=0.75,
                    max_clauses=80,
                )
                for local, hit in matches.items():
                    owner = ranked[local]
                    tag = f'{float(hit.get("score") or 0):.3f}'
                    if owner in found:
                        found[owner] = f'lex+{tag} | {found[owner].split(" | ", 1)[1]}'
                    else:
                        found[owner] = f'{tag} | {str(hit.get("clause") or "")[:170]}'
                if not found:
                    lines.append('- (tidak ada kandidat)')
                for idx, desc in found.items():
                    lines.append(
                        f'- r{reviews[idx].get("id")} ({reviews[idx].get("rating")}) {desc}'
                    )
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    print(f'Kandidat: {path}')


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--gold', default=GOLD_PATH)
    parser.add_argument('--sheet', default=SHEET_PATH)
    parser.add_argument('--select-shops', action='store_true')
    parser.add_argument('--candidates', default='')
    args = parser.parse_args()

    gold = load_gold(args.gold)
    corpus = load_corpus()
    if args.select_shops and select_shops(gold, corpus):
        save_gold(gold, args.gold)
    write_sheet(gold, corpus, args.sheet)
    if args.candidates:
        write_candidates(gold, corpus, args.candidates)


if __name__ == '__main__':
    main()
