"""
Satu pintu masuk lookup leksikon pill di RAM (tanpa LLM / DB saat request).

Menggabungkan:
  - query.pills.PILL_MAPPING (dense_query, review_keywords)
  - query.activity_lexicon (via compile_activity_matcher / sparse tokens)
  - query.expansion RAM lookup (~5 string/pill, O(1) via lookup_pill_expansion_phrases)

Panggil `lookup_pill_retrieval` dari hybrid retrieval jalur pill.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from query.expansion import pill_query_expansion_tokens
from retrieval.hybrid import (
    activity_signal_tokens,
    build_dense_query_text,
    build_sparse_query_tokens,
    compile_activity_matcher,
    empty_activity_matcher,
)


@dataclass(frozen=True)
class PillRetrievalLexicon:
    sparse_tokens: List[str]
    expansion_tokens: List[str]
    dense_query_text: str
    activity_tokens: List[str]
    attribute_tokens: List[str]
    activity_phrases: List[str]
    activity_matcher: dict
    bm25_tokens: List[str]


def lookup_pill_retrieval(
    pills: Sequence[str],
    *,
    pill_labels: Dict[str, str],
    pill_mapping: Dict[str, dict],
    activity_pills: Optional[Sequence[str]] = None,
    attribute_pills: Optional[Sequence[str]] = None,
    expansion_tokens_override: Optional[Sequence[str]] = None,
) -> PillRetrievalLexicon:
    """Bangun token sparse, expansion, dense, dan matcher aktivitas untuk satu request pill."""
    pill_list = list(pills or [])
    if activity_pills is None:
        activity_list = pill_list
        attribute_list = list(attribute_pills or [])
    else:
        activity_list = list(activity_pills or [])
        attribute_list = list(attribute_pills or [])

    query_tokens = build_sparse_query_tokens(
        pill_list,
        pill_labels=pill_labels,
        pill_mapping=pill_mapping,
    )
    activity_matcher = (
        compile_activity_matcher(
            activity_list,
            pill_labels=pill_labels,
            pill_mapping=pill_mapping,
        )
        if activity_list
        else empty_activity_matcher()
    )
    activity_tokens = list(activity_matcher.get('bm25_tokens') or [])
    if not activity_tokens and activity_list:
        activity_tokens = activity_signal_tokens(
            build_sparse_query_tokens(
                activity_list,
                pill_labels=pill_labels,
                pill_mapping=pill_mapping,
            ),
            activity_list,
        )
    activity_phrases = list(activity_matcher.get('phrases') or [])
    attribute_tokens = (
        build_sparse_query_tokens(
            attribute_list,
            pill_labels=pill_labels,
            pill_mapping=pill_mapping,
        )
        if attribute_list
        else []
    )
    dense_query_text = build_dense_query_text(
        pill_list,
        pill_labels=pill_labels,
        pill_mapping=pill_mapping,
    )
    bm25_tokens = query_tokens or attribute_tokens or activity_tokens

    if expansion_tokens_override is not None:
        expansion_tokens = [
            str(t).strip() for t in expansion_tokens_override if str(t or '').strip()
        ]
    else:
        expansion_tokens = pill_query_expansion_tokens(
            pill_list,
            original_tokens=bm25_tokens,
        )

    return PillRetrievalLexicon(
        sparse_tokens=list(query_tokens),
        expansion_tokens=expansion_tokens,
        dense_query_text=dense_query_text,
        activity_tokens=activity_tokens,
        attribute_tokens=attribute_tokens,
        activity_phrases=activity_phrases,
        activity_matcher=activity_matcher,
        bm25_tokens=list(bm25_tokens),
    )
