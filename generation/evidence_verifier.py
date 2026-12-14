"""
Evidence Verifier: memilah kutipan ulasan kandidat menjadi supporting / caveat / irrelevant.

Pengganti clause aspect sentiment (ABSA IndoBERT per klausa × pill), dengan dua sinyal:

1. **Relevansi** (apakah kutipan membahas kebutuhan pengguna), ditambah kecocokan kata
   kunci preferensi: cosine embedding (kebutuhan, kutipan) memakai model dan cache vektor
   yang sama dengan gerbang makna; satu panggilan batch per request. Kebutuhan bisa berupa label pill atau teks bebas, jadi jalur teks bebas ikut terlayani.
2. **Polaritas** (apakah kutipan memuji atau mengeluhkan aspek itu), secara bertingkat:
   aturan leksikal dulu (`generation.aspect_sentiment.review_sentiment_for_pill` untuk pill,
   `generation.weakness` untuk teks bebas), lalu kutipan berlabel ``supporting`` diperiksa
   ulang LLM (`generation.polarity_judge`). LLM hanya boleh menurunkan: supporting → caveat
   atau irrelevant; caveat/irrelevant dari aturan leksikal tidak pernah dikirim ke LLM.

Keputusan per kutipan:
  - keluhan terhadap aspek yang diminta → ``caveat``
  - relevan tanpa keluhan                → ``supporting``
  - tidak relevan                        → ``irrelevant`` (dibuang dari bukti)

Maksimal satu panggilan LLM per request (tahap cascade), tanpa tabel offline. LLM mati
atau gagal → label aturan leksikal dipakai apa adanya. Verdict dikunci dengan teks kutipan
yang dinormalisasi; `lookup_verdict` juga mencocokkan potongan kutipan, sehingga kutipan
yang dipotong ulang di Fase 3 tetap mendapat verdict.

Env:
  COFIND_EVIDENCE_VERIFIER          aktifkan (default true)
  COFIND_EVIDENCE_MIN_SIMILARITY    ambang cosine embedding (default = COFIND_SEMANTIC_THRESHOLD)
  COFIND_EVIDENCE_POOL              jumlah kandidat teratas yang diverifikasi (default 6)
"""

from __future__ import annotations

import os
import re
import time
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from core.config import env_flag as _env_flag
from core.log import get_logger

logger = get_logger('evidence_verifier')

LABEL_SUPPORTING = 'supporting'
LABEL_CAVEAT = 'caveat'
LABEL_IRRELEVANT = 'irrelevant'

_MIN_FRAGMENT_CHARS = 24


def evidence_verifier_enabled() -> bool:
    return _env_flag('COFIND_EVIDENCE_VERIFIER', True)


def candidate_pool() -> int:
    raw = (os.getenv('COFIND_EVIDENCE_POOL') or '').strip()
    try:
        value = int(raw) if raw else 6
    except ValueError:
        value = 6
    return max(1, min(20, value))


def min_similarity() -> float:
    raw = (os.getenv('COFIND_EVIDENCE_MIN_SIMILARITY') or '').strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    from retrieval.dense import similarity_threshold

    return similarity_threshold()


def verifier_config() -> Dict[str, object]:
    from generation.polarity_judge import polarity_llm_enabled
    from retrieval.dense import model_name

    model, threshold = model_name(), min_similarity()
    return {
        'enabled': evidence_verifier_enabled(),
        'pool': candidate_pool(),
        'relevance_backend': 'embedding',
        'relevance_model': model,
        'relevance_threshold': threshold,
        'polarity': ('lexical_rules+llm_downgrade' if polarity_llm_enabled() else 'lexical_rules'),
    }


def quote_key(text: object) -> str:
    """Kunci kutipan yang tahan beda spasi/kapitalisasi."""
    return re.sub(r'\s+', ' ', str(text or '')).strip().lower()


def lookup_verdict(verdicts: Optional[Dict[str, dict]], quote_text: object) -> Optional[dict]:
    """
    Verdict untuk satu kutipan. Bila teks persis tidak ditemukan (kutipan dipotong ulang),
    cari verdict dari kutipan asal yang memuat potongan tersebut, atau sebaliknya.
    """
    if not verdicts:
        return None
    key = quote_key(quote_text)
    if not key:
        return None
    hit = verdicts.get(key)
    if hit is not None:
        return hit
    if len(key) < _MIN_FRAGMENT_CHARS:
        return None
    probe = key.strip(' .,…')
    for other_key, verdict in verdicts.items():
        if probe in other_key or (
            len(other_key) >= _MIN_FRAGMENT_CHARS and other_key.strip(' .,…') in key
        ):
            return verdict
    return None


# --------------------------------------------------------------------------
# Sinyal
# --------------------------------------------------------------------------


def _polarity(
    text: str,
    *,
    pills: Sequence[str],
    keywords: Sequence[str],
) -> Tuple[str, Optional[str]]:
    """(positive|negative|neutral, aspek yang memicu)."""
    from generation.aspect_sentiment import review_sentiment_for_pill
    from generation.weakness import (
        review_has_weakness_near_preference_keywords,
        text_matches_any_keyword,
    )
    from query.pills import PILL_MAPPING

    seen_positive: Optional[str] = None
    for pill in pills or ():
        if pill not in PILL_MAPPING:
            continue
        sentiment = review_sentiment_for_pill(text, pill, PILL_MAPPING)
        if sentiment == 'negative':
            return 'negative', pill
        if sentiment == 'positive' and seen_positive is None:
            seen_positive = pill
    if keywords:
        if review_has_weakness_near_preference_keywords(text, list(keywords)):
            return 'negative', 'query'
        if seen_positive is None and text_matches_any_keyword(text, list(keywords)):
            seen_positive = 'query'
    if seen_positive is not None:
        return 'positive', seen_positive
    return 'neutral', None


def verify_quotes(
    quotes: Sequence[str],
    *,
    need_text: str,
    pills: Sequence[str] = (),
    keywords: Sequence[str] = (),
) -> Tuple[Dict[str, dict], Dict[str, object]]:
    """
    Verifikasi kutipan terhadap kebutuhan pengguna. Return (verdicts per quote_key, telemetry).
    """
    telemetry: Dict[str, object] = {
        'quotes': 0,
        'verdicts': 0,
        'supporting': 0,
        'caveat': 0,
        'irrelevant': 0,
        'relevance_source': 'lexical',
        'relevance_ms': 0.0,
    }
    unique: List[str] = []
    seen = set()
    for text in quotes or ():
        key = quote_key(text)
        if key and key not in seen:
            seen.add(key)
            unique.append(str(text).strip())
    telemetry['quotes'] = len(unique)
    if not unique:
        telemetry['skipped'] = 'no_quotes'
        return {}, telemetry

    need = str(need_text or '').strip()
    scores, source = _relevance_scores(need, unique, telemetry) if need else ([], 'lexical')
    telemetry['relevance_source'] = source
    threshold = min_similarity()
    telemetry['relevance_threshold'] = threshold

    verdicts: Dict[str, dict] = {}
    for idx, text in enumerate(unique):
        polarity, aspect = _polarity(text, pills=pills, keywords=keywords)
        score = scores[idx] if scores else None
        model_relevant = score is not None and score >= threshold
        relevant = polarity != 'neutral' or model_relevant
        if polarity == 'negative':
            label = LABEL_CAVEAT
        elif relevant:
            label = LABEL_SUPPORTING
        else:
            label = LABEL_IRRELEVANT
        verdicts[quote_key(text)] = {
            'label': label,
            'polarity': polarity,
            'aspect': aspect or '',
            'relevance': None if score is None else round(float(score), 4),
            'clause': '',
            'source': 'evidence_verifier',
            'text': text,
        }

    telemetry['polarity_judge'] = _downgrade_supporting_with_llm(verdicts, need)
    for verdict in verdicts.values():
        verdict.pop('text', None)
        telemetry[verdict['label']] = int(telemetry[verdict['label']]) + 1
    telemetry['verdicts'] = len(verdicts)
    return verdicts, telemetry


def _downgrade_supporting_with_llm(verdicts: Dict[str, dict], need: str) -> Dict[str, object]:
    """
    Tahap kedua cascade: kutipan ``supporting`` diperiksa ulang LLM. "keluhan" → caveat,
    "tidak_membahas" → irrelevant. caveat/irrelevant tidak dikirim dan tidak pernah naik.
    """
    from generation.polarity_judge import (
        ACTION_DROP,
        ACTION_NEGATIVE,
        downgrade_action,
        judge_clauses,
    )

    items = [
        {'key': key, 'need': need, 'clause': verdict['text']}
        for key, verdict in verdicts.items()
        if verdict['label'] == LABEL_SUPPORTING
    ]
    labels, judge_telemetry = judge_clauses(items)
    for key, llm_label in labels.items():
        action = downgrade_action(llm_label)
        verdict = verdicts.get(key)
        if action is None or verdict is None or verdict['label'] != LABEL_SUPPORTING:
            continue
        if action == ACTION_NEGATIVE:
            verdict['label'] = LABEL_CAVEAT
            verdict['polarity'] = 'negative'
        elif action == ACTION_DROP:
            verdict['label'] = LABEL_IRRELEVANT
        verdict['source'] = 'evidence_verifier+llm'
    return judge_telemetry


def _relevance_scores(
    need: str,
    quotes: List[str],
    telemetry: Dict[str, object],
) -> Tuple[List[float], str]:
    """Skor relevansi per kutipan + sumbernya; ([], 'lexical') bila model tidak tersedia."""
    backend = 'embedding'
    started = time.perf_counter()
    scores: List[float] = []
    try:
        from retrieval.dense import score_documents

        scores, meta = score_documents(need, quotes)
        if meta.get('skipped') or not int(meta.get('encoded') or 0):
            scores = []
    except Exception as err:  # pragma: no cover - model opsional
        logger.warning('Evidence verifier: relevansi %s gagal: %s', backend, str(err)[:160])
        scores = []
    telemetry['relevance_ms'] = round((time.perf_counter() - started) * 1000.0, 1)
    if len(scores) != len(quotes):
        return [], 'lexical'
    return [float(s) for s in scores], backend


def need_text_for(pills: Sequence[str], free_text: str = '') -> str:
    """Kalimat kebutuhan pengguna untuk skor relevansi embedding."""
    free = str(free_text or '').strip()
    if free:
        return free
    from query.pills import PILL_LABELS

    labels = [str(PILL_LABELS.get(p, p) or p).strip() for p in (pills or ()) if p]
    labels = [label for label in labels if label]
    if not labels:
        return ''
    return 'coffee shop yang cocok untuk ' + ', '.join(labels)


def collect_keywords(pills: Sequence[str], extra: Iterable[str] = ()) -> List[str]:
    from generation.aspect_sentiment import expand_pill_keywords
    from query.pills import PILL_MAPPING

    out: List[str] = []
    for pill in pills or ():
        if pill in PILL_MAPPING:
            out.extend(expand_pill_keywords(pill, PILL_MAPPING))
    out.extend(str(t).strip() for t in extra or () if str(t or '').strip())
    return list(dict.fromkeys(out))
