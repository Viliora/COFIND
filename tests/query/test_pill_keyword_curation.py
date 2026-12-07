"""Kebijakan kurasi review_keywords: sparse = jangkar leksikal, bukan parafrase (itu tugas dense)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')

from query.activity_lexicon import ACTIVITY_PILL_KEYS, activity_terms
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_MAPPING
from retrieval.hybrid import tokenize_for_match

MAX_KEYWORDS_ACTIVITY = 8
MAX_KEYWORDS_ATTRIBUTE = 7

# BM25 meratakan frasa jadi unigram: modifier/kata umum ini membawa query ke aspek lain.
# Contoh nyata: "kopi susunya manis banget" (dessert), "nge-charge laptop" (kerja),
# "luar biasa" (outdoor), "tanggal 24" (24 jam), "kopi dingin" (AC).
DRIFT_TOKENS = frozenset(
    {
        'laptop',
        'manis',
        'kantor',
        'bisnis',
        'dokumen',
        'taman',
        'dingin',
        'cepat',
        'lancar',
        'stabil',
        'kencang',
        'bersih',
        'luas',
        'kenyang',
        'luar',
        'terbuka',
        'malam',
        'siang',
        'bersama',
        'ber',
        'produktif',
        'deadline',
        'buku',
    }
)
# Kata fungsi dari frasa seperti "untuk rapat" / "bisa merokok" / "banyak colokan"
# menyentuh 40-70% review (baseline audit) tanpa membawa makna aspek.
FUNCTION_TOKENS = frozenset(
    {
        'untuk',
        'buat',
        'di',
        'bisa',
        'ada',
        'banyak',
        'tidak',
        'enggak',
        'ga',
        'gak',
        'nggak',
        'cocok',
        'yang',
        'dan',
        'dengan',
        'tempat',
        'suasana',
        'menu',
    }
)
# Token pendek hanya boleh bila memang istilah khas.
SHORT_TOKEN_ALLOW = frozenset({'ac', 'wc', 'ml', '24'})


def _keywords(pill: str) -> list:
    return list((PILL_MAPPING.get(pill) or {}).get('review_keywords') or [])


def _curation_scope(pill: str) -> list:
    """Atribut: semua keyword. Aktivitas: 8 jangkar utama (urutan terms)."""
    if pill in ACTIVITY_PILL_KEYS:
        return list(activity_terms(pill)[:MAX_KEYWORDS_ACTIVITY])
    return _keywords(pill)


def _flat_tokens(pill: str) -> set:
    out = set()
    for kw in _curation_scope(pill):
        out.update(tokenize_for_match(kw))
    return out


class PillKeywordCurationTests(unittest.TestCase):
    def test_keyword_count_capped(self):
        for pill in FACILITY_ATTRIBUTE_PILLS:
            self.assertLessEqual(
                len(_keywords(pill)),
                MAX_KEYWORDS_ATTRIBUTE,
                f'{pill} melebihi {MAX_KEYWORDS_ATTRIBUTE} keyword',
            )
        for pill in ACTIVITY_PILL_KEYS:
            self.assertGreaterEqual(len(_keywords(pill)), 1, f'{pill} terms kosong')
            self.assertLessEqual(
                len(_keywords(pill)[:MAX_KEYWORDS_ACTIVITY]),
                MAX_KEYWORDS_ACTIVITY,
                f'{pill}: urutan {MAX_KEYWORDS_ACTIVITY} jangkar utama',
            )

    def test_no_duplicate_after_normalization(self):
        """Varian ejaan yang dilipat slang normalizer = pekerjaan ganda untuk sparse."""
        for pill in FACILITY_ATTRIBUTE_PILLS:
            seen = {}
            for kw in _keywords(pill):
                key = tuple(tokenize_for_match(kw))
                self.assertNotIn(key, seen, f"{pill}: '{kw}' duplikat '{seen.get(key)}'")
                seen[key] = kw

    def test_no_drift_prone_unigrams(self):
        for pill in FACILITY_ATTRIBUTE_PILLS:
            bad = _flat_tokens(pill) & DRIFT_TOKENS
            self.assertFalse(bad, f'{pill}: token rawan drift {sorted(bad)}')

    def test_no_function_word_tokens(self):
        for pill in FACILITY_ATTRIBUTE_PILLS:
            bad = _flat_tokens(pill) & FUNCTION_TOKENS
            self.assertFalse(bad, f'{pill}: kata fungsi {sorted(bad)}')

    def test_no_junk_short_tokens(self):
        for pill in FACILITY_ATTRIBUTE_PILLS:
            bad = {t for t in _flat_tokens(pill) if len(t) < 3 and t not in SHORT_TOKEN_ALLOW}
            self.assertFalse(bad, f'{pill}: token pendek {sorted(bad)}')

    def test_activity_primary_anchors_curation(self):
        for pill in ACTIVITY_PILL_KEYS:
            bad_drift = _flat_tokens(pill) & DRIFT_TOKENS
            self.assertFalse(bad_drift, f'{pill}: drift jangkar utama {sorted(bad_drift)}')
            bad_fn = _flat_tokens(pill) & FUNCTION_TOKENS
            self.assertFalse(bad_fn, f'{pill}: kata fungsi jangkar utama {sorted(bad_fn)}')

    def test_distinctive_anchors_retained(self):
        # Bentuk kanonik setelah slang normalizer (wfc -> work from cafe, mabar -> main bareng,
        # colokan -> stopkontak).
        required = {
            'kerja': {'work', 'cafe', 'laptopan'},
            'belajar': {'nugas', 'skripsi'},
            'hangout': {'nongkrong', 'hangout', 'mengobrol'},
            'wifi_kencang': {'wifi'},
            'banyak_colokan_terminal': {'stopkontak'},
            'musholla': {'musholla'},
            'parkir_luas': {'parkir'},
            'dessert': {'cheesecake'},
            'smoking_area': {'smoking'},
            'toilet_bersih': {'toilet'},
        }
        for pill, anchors in required.items():
            missing = anchors - _flat_tokens(pill)
            self.assertFalse(missing, f'{pill} kehilangan jangkar {sorted(missing)}')

    def test_informal_terms_from_real_reviews_present(self):
        """Hasil ekspansi sekali jalan dari ulasan nyata (bukan parafrase generik)."""
        required = {
            'photogenic': {'aesthetic'},
            'keluarga': {'babychair'},
            'banyak_colokan_terminal': {'charger'},
            'suasana_tenang': {'ketenangan'},
            'meeting': {'berdiskusi'},
            'area_outdoor': {'semi'},
            'dessert': {'cake', 'brownies'},
        }
        for pill, anchors in required.items():
            missing = anchors - _flat_tokens(pill)
            self.assertFalse(missing, f'{pill} belum memuat {sorted(missing)}')

    def test_keywords_follow_label_meaning(self):
        """Label = makna yang dituju; key hanya identitas teknis."""
        required = {
            'ruangan_dingin': {'sejuk', 'adem'},  # "Ruangan sejuk", bukan hanya AC
            'meeting': {'pertemuan'},  # "Meeting/Rapat"
            'photogenic': {'selfie'},  # "Foto-foto": foto untuk feed sosmed
        }
        for pill, anchors in required.items():
            missing = anchors - _flat_tokens(pill)
            self.assertFalse(missing, f'{pill} belum memuat {sorted(missing)}')


if __name__ == '__main__':
    unittest.main()
