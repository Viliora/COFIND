"""Gerbang aktivitas: bukti aktivitas wajib; fasilitas saja tidak cukup."""

import os
import unittest

os.environ.setdefault('COFIND_SEMANTIC_GATE', 'false')

from hybrid_retrieval import (
    compile_activity_matcher,
    extract_activity_support_text,
    retrieve_top_k,
    shop_has_activity_signal,
    text_has_activity_signal,
    text_rejects_requested_activity,
)


PILL_LABELS = {
    'belajar': 'Belajar',
    'kerja': 'Kerja/WFC',
    'meeting': 'Meeting/Rapat',
    'keluarga': 'Keluarga',
    'photogenic': 'Foto-foto',
    'wifi_kencang': 'Wifi kencang',
    'banyak_colokan_terminal': 'Banyak colokan / terminal',
}
PILL_MAPPING = {
    'belajar': {
        'review_keywords': [
            'belajar', 'tugas', 'nugas', 'skripsi', 'baca buku', 'kuliah',
        ],
    },
    'kerja': {
        'review_keywords': [
            'kerja', 'wfc', 'work from cafe', 'laptopan', 'ngantor',
        ],
    },
    'meeting': {
        'review_keywords': ['meeting', 'rapat', 'diskusi', 'untuk rapat'],
    },
    'keluarga': {
        'review_keywords': ['keluarga', 'ramah keluarga', 'ramah anak', 'family'],
    },
    'photogenic': {
        'review_keywords': ['instagrammable', 'spot foto', 'estetik'],
    },
    'wifi_kencang': {
        'review_keywords': ['wifi kencang', 'wifi lancar', 'wifi'],
    },
    'banyak_colokan_terminal': {
        'review_keywords': ['colokan', 'banyak colokan', 'ngecas'],
    },
}


class AllActivityPillGateTests(unittest.TestCase):
    def test_activity_only_shop_kept_when_others_have_facilities(self):
        profiles = [
            {
                'place_id': 'belajar-only',
                'name': 'Kafe Tugas',
                'reviews': [
                    {'text': 'Tempatnya enak untuk nugas skripsi sampai malam.'},
                ],
            },
            {
                'place_id': 'wifi-only',
                'name': 'Kafe Wifi',
                'reviews': [
                    {'text': 'Wifi kencang, colokan banyak, nge-charge laptop nyaman.'},
                ],
            },
            {
                'place_id': 'belajar-wifi',
                'name': 'Kafe Lengkap',
                'reviews': [
                    {'text': 'Cocok belajar skripsi. Wifi kencang dan colokan di tiap meja.'},
                ],
            },
        ]
        result = retrieve_top_k(
            profiles,
            ['belajar', 'wifi_kencang', 'banyak_colokan_terminal'],
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            quality_by_place={
                'belajar-only': 0.5,
                'wifi-only': 0.95,
                'belajar-wifi': 0.7,
            },
            top_k=7,
            activity_pills=['belajar'],
            attribute_pills=['wifi_kencang', 'banyak_colokan_terminal'],
        )
        ids = [c['place_id'] for c in result['candidates']]
        self.assertIn('belajar-only', ids)
        self.assertIn('belajar-wifi', ids)
        self.assertNotIn('wifi-only', ids)
        self.assertEqual(ids[0], 'belajar-wifi')

    def test_kerja_review_without_facilities_still_gates(self):
        matcher = compile_activity_matcher(
            ['kerja'], pill_labels=PILL_LABELS, pill_mapping=PILL_MAPPING,
        )
        self.assertTrue(text_has_activity_signal('santai wfc seharian di sini', matcher))
        self.assertFalse(text_has_activity_signal('colokan banyak ngecas laptop', matcher))
        profiles = [
            {
                'place_id': 'wfc-only',
                'name': 'WFC Corner',
                'reviews': [{'text': 'Nyaman wfc dan ngerjain kerjaan kantor.'}],
            },
            {
                'place_id': 'colokan-only',
                'name': 'Charge Cafe',
                'reviews': [{'text': 'Banyak colokan, ngecas laptop aman.'}],
            },
        ]
        result = retrieve_top_k(
            profiles,
            ['kerja', 'banyak_colokan_terminal'],
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            top_k=7,
            activity_pills=['kerja'],
            attribute_pills=['banyak_colokan_terminal'],
        )
        ids = [c['place_id'] for c in result['candidates']]
        self.assertEqual(ids, ['wfc-only'])

    def test_meeting_and_keluarga_phrases(self):
        meeting = compile_activity_matcher(
            ['meeting'], pill_labels=PILL_LABELS, pill_mapping=PILL_MAPPING,
        )
        family = compile_activity_matcher(
            ['keluarga'], pill_labels=PILL_LABELS, pill_mapping=PILL_MAPPING,
        )
        self.assertTrue(text_has_activity_signal('ruangnya pas untuk rapat tim', meeting))
        self.assertTrue(text_has_activity_signal('ramah anak, cocok kumpul keluarga', family))
        self.assertFalse(text_has_activity_signal('wifi kencang colokan banyak', meeting))


if __name__ == '__main__':
    unittest.main()
