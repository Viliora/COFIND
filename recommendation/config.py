"""Flag env COFIND_*, logger, dan konstanta bersama pipeline rekomendasi."""

from __future__ import annotations

import os

from core.log import get_logger
from generation.llm import GEMINI_SUMMARY_MAX_TOKENS

LOG_RECOMMEND = get_logger('recommend')

LOG_METRIC = get_logger('metric')

COFIND_DEV_LLM_STRICT = os.getenv('COFIND_DEV_LLM_STRICT', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

COFIND_MODAL_QUOTE_LLM = os.getenv('COFIND_MODAL_QUOTE_LLM', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

COFIND_SUMMARY_MIN_CHARS = max(40, int(os.getenv('COFIND_SUMMARY_MIN_CHARS', '120') or '120'))

COFIND_SUMMARY_MIN_SENTENCES = 2

COFIND_SUMMARY_GEMINI_RETRY = os.getenv('COFIND_SUMMARY_GEMINI_RETRY', 'true').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

COFIND_SUMMARY_GEMINI_SINGLE_SHOT = os.getenv(
    'COFIND_SUMMARY_GEMINI_SINGLE_SHOT',
    'false',
).strip().lower() in ('1', 'true', 'yes', 'on')

COFIND_SUMMARY_DEBUG_LOG = os.getenv('COFIND_SUMMARY_DEBUG_LOG', 'true').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

COFIND_SUMMARY_MAX_TOKENS = max(
    256,
    # 480 (bukan 400): instruksi cakupan kebutuhan menambah 1 klausa wajib di paragraf;
    # ruang ekstra agar kalimat terakhir tidak terpotong sebelum tanda baca penutup.
    int(os.getenv('COFIND_SUMMARY_MAX_TOKENS', '480') or '480'),
)

COFIND_SUMMARY_GEMINI_MAX_TOKENS = max(
    COFIND_SUMMARY_MAX_TOKENS,
    int(
        os.getenv('GEMINI_SUMMARY_MAX_TOKENS', str(GEMINI_SUMMARY_MAX_TOKENS))
        or GEMINI_SUMMARY_MAX_TOKENS
    ),
)

COFIND_RECOMMEND_VERBOSE = os.getenv('COFIND_RECOMMEND_VERBOSE', 'false').strip().lower() in (
    '1',
    'true',
    'yes',
    'on',
)

_MANUAL_UNCLEAR_MESSAGE = (
    'Belum ada rekomendasi yang cukup jelas dari ulasan untuk preferensi ini. '
    'Coba pill lain atau perjelas kata kunci pencarian.'
)

PILL_TO_REVIEW_CATEGORY = {
    'belajar': 'rating_suasana',
    'kerja': 'rating_suasana',
    'meeting': 'rating_suasana',
    'keluarga': 'rating_suasana',
    'photogenic': 'rating_suasana',
    'hangout': 'rating_suasana',
}

REVIEW_BASED_MIN_REVIEWS = 1

RATING_VOTE_WEIGHTS = {
    'love': 1.0,
    'like': 0.75,
    'ok': 0.5,
    'dislike': 0.25,
    'hate': 0.0,
}
