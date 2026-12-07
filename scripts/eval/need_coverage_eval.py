"""
Evaluasi need coverage terhadap set gold (data/eval/need_gold.json).

Pertanyaan yang dijawab: seberapa akurat sistem menilai, per (query, toko, kebutuhan), apakah
ulasan MENDUKUNG / MENGELUHKAN / CAMPURAN / TIDAK MEMBAHAS kebutuhan itu?

Konfigurasi:
  L          leksikal saja (frasa terms + polaritas leksikal)        -> pembanding "slang map"
  S@t        semantik + leksikal, verdict data, ambang klausa t      -> sweep t = 0.78..0.92
  S+LLM      verdict LLM ringkasan (prompt Step 5 asli) divalidasi data (`validate_need_verdicts`),
             sweep ambang bukti kuat (strong_sim). Opsional: --with-llm (1 panggilan per sel toko).

Metrik: accuracy, macro-F1, P/R/F1 per kelas, confusion matrix,
  absence_error        = gold ada bukti (bukan tidak_dibahas) tetapi sistem bilang tidak_dibahas
                         (kasus "musala tidak dibahas" padahal ada 6 ulasan);
  hallucinated_support = gold tidak_dibahas tetapi sistem bilang didukung/campuran.

Hit semantik dikumpulkan SEKALI pada ambang 0.75 (semua hit disimpan), lalu verdict dihitung
ulang per ambang tanpa embedding tambahan. Hasil LLM di-cache di data/eval/need_llm_cache.json.

Contoh:
  python scripts/eval/need_coverage_eval.py
  python scripts/eval/need_coverage_eval.py --with-llm
  python scripts/eval/need_coverage_eval.py --with-llm --check-decomposition
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

GOLD_PATH = os.path.join(ROOT, 'data', 'eval', 'need_gold.json')
REPORT_PATH = os.path.join(ROOT, 'data', 'eval', 'need_coverage_report.json')
REPORT_MD_PATH = os.path.join(ROOT, 'data', 'eval', 'need_coverage_report.md')
LLM_CACHE_PATH = os.path.join(ROOT, 'data', 'eval', 'need_llm_cache.json')

LABELS = ('didukung', 'dikeluhkan', 'campuran', 'tidak_dibahas')
ABSENT = 'tidak_dibahas'
CLAUSE_SWEEP = (0.78, 0.80, 0.82, 0.84, 0.85, 0.86, 0.88, 0.90, 0.92)
STRONG_SWEEP = (0.86, 0.88, 0.90, 0.92, 0.94, 1.01)
COLLECT_FLOOR = 0.75


# --------------------------------------------------------------------------
# Metrik (murni, diuji di tests/test_need_gold.py)
# --------------------------------------------------------------------------


def confusion(
    pairs: Iterable[Tuple[str, str]], labels: Sequence[str] = LABELS
) -> Dict[str, Dict[str, int]]:
    """confusion[gold][pred] = jumlah."""
    matrix = {g: {p: 0 for p in labels} for g in labels}
    for gold, pred in pairs:
        matrix[gold][pred] += 1
    return matrix


def classification_report(
    pairs: Sequence[Tuple[str, str]], labels: Sequence[str] = LABELS
) -> Dict[str, object]:
    pairs = list(pairs)
    matrix = confusion(pairs, labels)
    per_class = {}
    f1s = []
    for label in labels:
        tp = matrix[label][label]
        pred_n = sum(matrix[g][label] for g in labels)
        gold_n = sum(matrix[label].values())
        precision = tp / pred_n if pred_n else 0.0
        recall = tp / gold_n if gold_n else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {
            'precision': round(precision, 3),
            'recall': round(recall, 3),
            'f1': round(f1, 3),
            'support': gold_n,
        }
        if gold_n:
            f1s.append(f1)
    total = len(pairs)
    correct = sum(1 for g, p in pairs if g == p)
    gold_present = [(g, p) for g, p in pairs if g != ABSENT]
    gold_absent = [(g, p) for g, p in pairs if g == ABSENT]
    absence_errors = sum(1 for _g, p in gold_present if p == ABSENT)
    hallucinated = sum(1 for _g, p in gold_absent if p in ('didukung', 'campuran'))
    return {
        'n': total,
        'accuracy': round(correct / total, 3) if total else 0.0,
        'macro_f1': round(sum(f1s) / len(f1s), 3) if f1s else 0.0,
        'absence_error': round(absence_errors / len(gold_present), 3) if gold_present else 0.0,
        'absence_error_n': absence_errors,
        'hallucinated_support': round(hallucinated / len(gold_absent), 3) if gold_absent else 0.0,
        'hallucinated_support_n': hallucinated,
        'per_class': per_class,
        'confusion': matrix,
    }


def verdict_from_hits(
    hits: Sequence[dict],
    *,
    threshold: Optional[float],
    use_lexical: bool = True,
    use_semantic: bool = True,
) -> str:
    """Verdict data dari daftar hit (`all_hits`) pada ambang tertentu."""
    from generation.need_evidence import data_verdict

    n_pos = n_neg = 0
    for hit in hits or ():
        source = str(hit.get('source') or '')
        lexical = 'lexical' in source
        semantic_ok = (
            use_semantic
            and 'semantic' in source
            and hit.get('sim') is not None
            and threshold is not None
            and float(hit['sim']) >= threshold
        )
        if not ((use_lexical and lexical) or semantic_ok):
            continue
        if hit.get('polarity') == 'negative':
            n_neg += 1
        else:
            n_pos += 1
    return data_verdict({'n_pos': n_pos, 'n_neg': n_neg})


def entry_at_threshold(entry: dict, threshold: float) -> dict:
    """Salinan entri need evidence seolah dikumpulkan pada ambang klausa `threshold`."""
    hits = [
        h
        for h in entry.get('all_hits') or []
        if 'lexical' in str(h.get('source'))
        or (h.get('sim') is not None and float(h['sim']) >= threshold)
    ]
    keep = {(h.get('review_id'), h.get('clause')) for h in hits}
    cands = [
        c for c in entry.get('candidates') or [] if (c.get('review_id'), c.get('clause')) in keep
    ]
    sims = [float(h['sim']) for h in hits if h.get('sim') is not None]
    out = dict(entry)
    out.update(
        candidates=cands,
        n_reviews=len(hits),
        n_pos=sum(1 for h in hits if h.get('polarity') != 'negative'),
        n_neg=sum(1 for h in hits if h.get('polarity') == 'negative'),
        best_sim=round(max(sims), 4) if sims else 0.0,
    )
    from generation.need_evidence import data_verdict

    out['data_verdict'] = data_verdict(out)
    return out


# --------------------------------------------------------------------------
# Pengumpulan bukti
# --------------------------------------------------------------------------


def gold_cells(gold: dict) -> List[dict]:
    cells = []
    for query in gold['queries']:
        for shop in query.get('shops') or []:
            for judgment in shop['judgments']:
                if judgment.get('gold_verdict') not in LABELS:
                    continue
                cells.append(
                    {
                        'qid': query['qid'],
                        'place_id': shop['place_id'],
                        'shop': shop['name'],
                        'need_id': judgment['need_id'],
                        'gold': judgment['gold_verdict'],
                        'status': judgment.get('status'),
                    }
                )
    return cells


def system_needs(query: dict) -> List[dict]:
    from generation import need_evidence as ne

    raw = [
        {'label': n['label'], 'query': n['query'], 'terms': n.get('terms') or []}
        for n in query['needs']
    ]
    needs = ne.needs_from_intent(raw)
    for need, src in zip(needs, query['needs']):
        need['id'] = src['id']
    return needs


def collect(gold: dict, corpus: Dict[str, dict]) -> Dict[Tuple[str, str], List[dict]]:
    """(qid, place_id) -> need evidence dengan all_hits pada ambang COLLECT_FLOOR."""
    from generation import need_evidence as ne

    out = {}
    for query in gold['queries']:
        needs = system_needs(query)
        for shop in query.get('shops') or []:
            reviews = corpus[shop['place_id']]['reviews']
            out[(query['qid'], shop['place_id'])] = ne.collect_need_evidence(
                reviews,
                needs,
                clause_threshold=COLLECT_FLOOR,
                keep_all=True,
            )
    return out


def _evidence_for(collected, cell) -> dict:
    rows = collected[(cell['qid'], cell['place_id'])]
    return next(e for e in rows if e['need_id'] == cell['need_id'])


# --------------------------------------------------------------------------
# LLM (opsional)
# --------------------------------------------------------------------------


def run_llm(
    gold: dict, corpus: Dict[str, dict], collected, *, clause_threshold: float, refresh: bool
) -> dict:
    """Verdict LLM mentah per (qid, place_id) dari prompt Step 5 asli; di-cache ke file."""
    cache = {}
    if os.path.exists(LLM_CACHE_PATH) and not refresh:
        with open(LLM_CACHE_PATH, 'r', encoding='utf-8') as handle:
            cache = json.load(handle)
    from recommendation.wiring import ensure_recommendation_wiring

    ensure_recommendation_wiring()
    import recommendation.helpers as h

    changed = False
    for query in gold['queries']:
        for shop in query.get('shops') or []:
            key = f'{query["qid"]}|{shop["place_id"]}|{clause_threshold}'
            if key in cache:
                continue
            entries = [
                entry_at_threshold(e, clause_threshold)
                for e in collected[(query['qid'], shop['place_id'])]
            ]
            shop_obj = {
                'place_id': shop['place_id'],
                'name': shop['name'],
                'evidence': {'need_evidence': entries},
                'profile': {'reviews': corpus[shop['place_id']]['reviews']},
                'score_detail': {},
            }
            pack = (
                h._llm_summary_for_one_shop(
                    shop_obj,
                    [],
                    [],
                    query['query'],
                    [shop_obj],
                    summary_route_mode='gemini',
                )
                or {}
            )
            cache[key] = {
                'llm_needs': pack.get('llm_needs') or [],
                'summary': pack.get('summary') or '',
                'citation_check': pack.get('citation_check') or {},
            }
            changed = True
            print(
                f'LLM {query["qid"]} {shop["name"]}: {[(n.get("id"), n.get("verdict")) for n in cache[key]["llm_needs"]]}'
            )
    if changed:
        with open(LLM_CACHE_PATH, 'w', encoding='utf-8') as handle:
            json.dump(cache, handle, ensure_ascii=False, indent=1)
    return cache


def check_decomposition(gold: dict) -> dict:
    """Kecocokan needs hasil intent LLM vs needs gold (kemiripan embedding query need)."""
    import numpy as np

    from query.intent import extract_search_intent
    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.wiring import ensure_recommendation_wiring
    from retrieval.dense import embed_texts

    ensure_recommendation_wiring()
    import recommendation.helpers as h

    per_query = []
    matched_total = gold_total = llm_total = 0
    for query in gold['queries']:
        result = (
            extract_search_intent(
                query['query'],
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
                chat_fn=h._llm_chat_for_pipeline,
                parse_json_fn=h._parse_llm_json_with_repair,
                max_tokens=700,
            )
            or {}
        )
        llm_needs = result.get('needs') or []
        gold_texts = [f'{n["label"]}: {n["query"]}' for n in query['needs']]
        llm_texts = [f'{n.get("label")}: {n.get("query")}' for n in llm_needs]
        vecs = embed_texts(gold_texts + llm_texts)
        matched = 0
        for g in gold_texts:
            best = 0.0
            for llm_text in llm_texts:
                if g in vecs and llm_text in vecs:
                    best = max(best, float(np.dot(vecs[g], vecs[llm_text])))
            matched += 1 if best >= 0.85 else 0
        matched_total += matched
        gold_total += len(gold_texts)
        llm_total += len(llm_texts)
        per_query.append(
            {
                'qid': query['qid'],
                'gold': [n['label'] for n in query['needs']],
                'llm': [n.get('label') for n in llm_needs],
                'gold_matched': matched,
            }
        )
    return {
        'need_recall': round(matched_total / gold_total, 3) if gold_total else 0.0,
        'llm_needs': llm_total,
        'gold_needs': gold_total,
        'per_query': per_query,
        'match_rule': 'cosine(gold "label: query", LLM "label: query") >= 0.85',
    }


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------


def _row(name: str, rep: dict) -> str:
    return (
        f'| {name} | {rep["accuracy"]:.3f} | {rep["macro_f1"]:.3f} | '
        f'{rep["absence_error"]:.3f} ({rep["absence_error_n"]}) | '
        f'{rep["hallucinated_support"]:.3f} ({rep["hallucinated_support_n"]}) |'
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--gold', default=GOLD_PATH)
    parser.add_argument('--with-llm', action='store_true')
    parser.add_argument('--refresh-llm', action='store_true')
    parser.add_argument('--check-decomposition', action='store_true')
    parser.add_argument('--verified-only', action='store_true')
    args = parser.parse_args()

    from generation import need_evidence as ne
    from scripts.eval.build_need_gold_sheet import load_corpus, load_gold

    gold = load_gold(args.gold)
    cells = gold_cells(gold)
    if args.verified_only:
        cells = [c for c in cells if c['status'] == 'verified']
    status = Counter(c['status'] for c in gold_cells(gold))
    corpus = load_corpus()
    collected = collect(gold, corpus)

    configs: Dict[str, dict] = {}
    preds: Dict[str, List[str]] = {}

    def add(name, fn):
        pred = [fn(cell) for cell in cells]
        preds[name] = pred
        configs[name] = classification_report(list(zip([c['gold'] for c in cells], pred)))

    add(
        'L (leksikal)',
        lambda c: verdict_from_hits(
            _evidence_for(collected, c).get('all_hits'), threshold=None, use_semantic=False
        ),
    )
    for t in CLAUSE_SWEEP:
        add(
            f'S@{t:.2f}',
            lambda c, t=t: verdict_from_hits(
                _evidence_for(collected, c).get('all_hits'), threshold=t
            ),
        )
        add(
            f'Ssem@{t:.2f}',
            lambda c, t=t: verdict_from_hits(
                _evidence_for(collected, c).get('all_hits'), threshold=t, use_lexical=False
            ),
        )

    default_clause = ne.clause_min_sim()
    if args.with_llm:
        cache = run_llm(
            gold, corpus, collected, clause_threshold=default_clause, refresh=args.refresh_llm
        )
        original_strong = ne.strong_sim
        try:
            for s in STRONG_SWEEP:
                ne.strong_sim = lambda s=s: s  # type: ignore[assignment]

                def _llm_pred(cell, s=s):
                    entries = [
                        entry_at_threshold(e, default_clause)
                        for e in collected[(cell['qid'], cell['place_id'])]
                    ]
                    raw = cache.get(f'{cell["qid"]}|{cell["place_id"]}|{default_clause}') or {}
                    final, _ = ne.validate_need_verdicts(raw.get('llm_needs'), entries)
                    return next(v['verdict'] for v in final if v['need_id'] == cell['need_id'])

                label = 'S+LLM (tanpa override)' if s > 1 else f'S+LLM strong@{s:.2f}'
                add(label, _llm_pred)
        finally:
            ne.strong_sim = original_strong  # type: ignore[assignment]

    s_only = {k: v for k, v in configs.items() if k.startswith('S@')}
    best_s = max(s_only, key=lambda k: (s_only[k]['macro_f1'], s_only[k]['accuracy']))
    report = {
        'gold_cells': len(cells),
        'gold_status': dict(status),
        'gold_distribution': dict(Counter(c['gold'] for c in cells)),
        'current_config': ne.need_config(),
        'best_semantic_threshold': best_s,
        'configs': configs,
        'errors': {
            name: [
                {**{k: c[k] for k in ('qid', 'shop', 'need_id', 'gold')}, 'pred': p}
                for c, p in zip(cells, pred)
                if c['gold'] != p
            ]
            for name, pred in preds.items()
            if name in ('L (leksikal)', best_s) or name.startswith('S+LLM strong@0.92')
        },
    }
    if args.check_decomposition:
        report['decomposition'] = check_decomposition(gold)

    with open(REPORT_PATH, 'w', encoding='utf-8') as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    lines = [
        '# Need coverage vs set gold',
        '',
        f'Sel gold: {len(cells)} (status: {dict(status)}); distribusi: {report["gold_distribution"]}',
        f'Konfigurasi aktif: {report["current_config"]}',
        '',
        '| konfigurasi | accuracy | macro-F1 | absence error | hallucinated support |',
        '|---|---|---|---|---|',
    ]
    lines += [_row(name, rep) for name, rep in configs.items()]
    if 'decomposition' in report:
        d = report['decomposition']
        lines += [
            '',
            f'Dekomposisi intent LLM: recall need gold = {d["need_recall"]} '
            f'({d["gold_needs"]} need gold, {d["llm_needs"]} need LLM)',
        ]
    with open(REPORT_MD_PATH, 'w', encoding='utf-8') as handle:
        handle.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    print(f'\nTerbaik (semantik, verdict data): {best_s}')
    print(f'Laporan: {REPORT_PATH}')


if __name__ == '__main__':
    main()
