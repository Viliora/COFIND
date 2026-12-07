"""
Utilitas eval bersama: jalankan retrieval 19 query golden dengan env tertentu (in-process),
hitung metrik per query, dan bandingkan varian secara berpasangan (menang/kalah + bootstrap).

Dipakai threshold_tuning.py, build_manual_label_pool.py, dan compare_variants.py.
"""

from __future__ import annotations

import os
import random
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
for _p in (str(ROOT), str(ROOT / 'scripts' / 'eval')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import relevance_metrics as rm  # noqa: E402

Rankings = Dict[str, List[str]]
Judgments = Dict[str, Dict[str, float]]


@contextmanager
def env_overrides(overrides: Mapping[str, str]) -> Iterator[None]:
    """Set env sementara; nilai lama dikembalikan setelahnya. Cache vektor ulasan dibersihkan."""
    old = {k: os.environ.get(k) for k in overrides}
    os.environ.update({k: str(v) for k, v in overrides.items()})
    _clear_embedding_memo()
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        _clear_embedding_memo()


def _clear_embedding_memo() -> None:
    try:
        from retrieval.embedding_store import clear_embedding_memo

        clear_embedding_memo()
    except Exception:
        pass


EVAL_TOP_K = '7'


def run_rankings(overrides: Optional[Mapping[str, str]] = None) -> Rankings:
    """Peringkat top-k per query golden (sama dengan relevance_metrics --run-retrieval).

    COFIND_RETRIEVAL_TOP_K dipatok 7 agar metrik @7 tidak bergantung pada .env produksi
    (yang boleh lebih kecil, mis. 3 = MAX_REC). Override eksplisit tetap menang.
    """
    with env_overrides({'COFIND_RETRIEVAL_TOP_K': EVAL_TOP_K, **(overrides or {})}):
        return rm._rankings_from_retrieval()


def load_judgments(path: Path) -> Judgments:
    return rm._load_judgments(path)


def per_query_metrics(
    rankings: Rankings, rel: Judgments, k: int = 7
) -> Dict[str, Tuple[float, float, float]]:
    out = {}
    for qid, rel_map in rel.items():
        ranked = rankings.get(qid, [])
        out[qid] = (
            rm.ndcg_at_k(ranked, rel_map, k),
            rm.recall_at_k(ranked, rel_map, k),
            rm.mrr_at_k(ranked, rel_map, k),
        )
    return out


def macro(per_query: Mapping[str, Tuple[float, float, float]]) -> Tuple[float, float, float]:
    n = len(per_query) or 1
    return tuple(sum(v[i] for v in per_query.values()) / n for i in range(3))  # type: ignore[return-value]


def unjudged_at_k(rankings: Rankings, judged: Mapping[str, Sequence[str]], k: int = 7) -> int:
    """Jumlah (query, toko) di top-k yang belum punya label (dihitung 0 oleh metrik)."""
    return sum(
        1
        for qid, ranked in rankings.items()
        for pid in ranked[:k]
        if pid not in set(judged.get(qid, ()))
    )


def paired_compare(
    base: Mapping[str, Tuple[float, float, float]],
    other: Mapping[str, Tuple[float, float, float]],
    *,
    metric: int = 0,
    n_boot: int = 5000,
    seed: int = 7,
) -> Dict[str, float]:
    """Selisih per query (other - base) untuk metrik terpilih; CI95 bootstrap berpasangan."""
    qids = [q for q in base if q in other]
    diffs = [other[q][metric] - base[q][metric] for q in qids]
    if not diffs:
        return {'mean': 0.0, 'wins': 0, 'losses': 0, 'ties': 0, 'ci_low': 0.0, 'ci_high': 0.0}
    rng = random.Random(seed)
    boots = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(n_boot))
    return {
        'mean': sum(diffs) / len(diffs),
        'wins': sum(d > 1e-9 for d in diffs),
        'losses': sum(d < -1e-9 for d in diffs),
        'ties': sum(abs(d) <= 1e-9 for d in diffs),
        'ci_low': boots[int(0.025 * n_boot)],
        'ci_high': boots[int(0.975 * n_boot) - 1],
    }
