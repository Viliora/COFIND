"""Aturan normalisasi teks: tahap 1-4 (dense + sparse) dan tahap 5-6 (khusus sparse)."""

import unittest

from preprocessing.normalize import (
    add_negation_tokens,
    casefold_text,
    clean_format,
    normalize_elongation,
    normalize_for_embedding,
    normalize_for_sparse,
    normalize_text_with_slang,
    tidy_whitespace_punct,
    tokenize_normalized,
)


class FormatCleaningTests(unittest.TestCase):
    def test_emoji_does_not_delete_following_text(self):
        out = normalize_for_embedding('enak 😍😍 banget tempatnya')
        self.assertEqual(out, 'enak banget tempatnya')

    def test_url_html_and_zero_width_removed_text_kept(self):
        out = clean_format('cek https://x.com/a lalu <b>mantap</b>​ ya')
        self.assertIn('mantap', out)
        self.assertIn('ya', out)
        self.assertNotIn('http', out)
        self.assertNotIn('<b>', out)

    def test_decorative_symbols_become_space(self):
        self.assertEqual(normalize_for_embedding('bagus**nyaman~~murah'), 'bagus nyaman murah')


class WhitespacePunctuationTests(unittest.TestCase):
    def test_newline_becomes_sentence_break_without_double_punct(self):
        self.assertEqual(
            tidy_whitespace_punct('Enak!!!\nTempatnya  nyaman'), 'Enak! Tempatnya nyaman'
        )
        self.assertEqual(tidy_whitespace_punct('Enak\nTempatnya'), 'Enak. Tempatnya')

    def test_repeated_punctuation_collapsed(self):
        self.assertEqual(tidy_whitespace_punct('mantap!!! ok... ya??'), 'mantap! ok. ya?')

    def test_numbers_with_separators_protected(self):
        out = normalize_for_embedding('Harga Rp 15.000, rating 4,5, buka 24 jam, 2 lantai')
        self.assertIn('15.000', out)
        self.assertIn('4,5', out)
        self.assertIn('24 jam', out)
        self.assertIn('2 lantai', out)

    def test_period_and_comma_kept_as_clause_boundary(self):
        self.assertIn(',', normalize_for_embedding('tidak ramai, musala bersih'))
        self.assertIn(',', normalize_for_sparse('tidak ramai, musala bersih').split())


class CaseAndElongationTests(unittest.TestCase):
    def test_casefold_and_accents(self):
        self.assertEqual(casefold_text('CAFÉ Nyaman'), 'cafe nyaman')

    def test_elongation_capped_then_matched_to_dictionary(self):
        self.assertEqual(normalize_elongation('banyakkkk'), 'banyak')
        self.assertEqual(
            normalize_elongation('saaaat'), 'saat'
        )  # bentuk 2-huruf dikenal, jangan jadi "sat"

    def test_elongation_unknown_word_capped_at_two(self):
        self.assertEqual(normalize_elongation('zzzzqq'), 'zzqq')

    def test_normal_words_and_digits_untouched(self):
        self.assertEqual(normalize_elongation('saat 1000 kopi'), 'saat 1000 kopi')


class DictionaryTests(unittest.TestCase):
    def test_dense_does_not_apply_dictionaries(self):
        self.assertEqual(normalize_for_embedding('WFC sama ga berisik'), 'wfc sama ga berisik')

    def test_sparse_applies_domain_dictionary(self):
        out = normalize_for_sparse('WFC dekat wi-fi dan colokan')
        self.assertIn('work from cafe', out)
        self.assertIn('wifi', out)
        self.assertIn('stopkontak', out)

    def test_musala_variants_unified(self):
        for raw in ('musala', 'mushola', 'musolla', 'Mushala'):
            self.assertIn('musholla', normalize_text_with_slang(raw).split(), raw)

    def test_numbers_survive_tokenization(self):
        toks = tokenize_normalized('buka 24 jam, 2 lantai')
        self.assertIn('24', toks)
        self.assertIn('2', toks)
        self.assertIn('lantai', toks)

    def test_slash_24_7_folded_to_24_jam(self):
        self.assertEqual(tokenize_normalized('buka 24/7'), ['buka', '24', 'jam'])

    def test_no_stopword_removal(self):
        toks = tokenize_normalized('tempatnya bagus tapi kurang nyaman dan sangat sempit')
        for word in ('tapi', 'kurang', 'dan', 'sangat'):
            self.assertIn(word, toks)


class NegationContrastTests(unittest.TestCase):
    def test_negators_unified_to_tidak(self):
        for raw in ('ga', 'gak', 'nggak', 'ngga', 'enggak', 'tdk', 'ndak', 'kagak'):
            self.assertEqual(tokenize_normalized(f'{raw} berisik'), ['tidak', 'berisik'], raw)

    def test_intensifier_unified_and_position_kept(self):
        self.assertEqual(tokenize_normalized('berisik banget'), ['berisik', 'sangat'])
        self.assertEqual(tokenize_normalized('bgt'), ['sangat'])

    def test_contrast_unified_to_tapi(self):
        for raw in ('tp', 'tetapi', 'namun'):
            self.assertIn('tapi', tokenize_normalized(f'bagus {raw} mahal'), raw)

    def test_negation_compound_token(self):
        toks = add_negation_tokens(normalize_for_sparse('ga berisik').split())
        self.assertEqual(toks, ['tidak', 'berisik', 'tidak_berisik'])

    def test_intensified_positive_has_no_negation_compound(self):
        toks = add_negation_tokens(normalize_for_sparse('berisik banget').split())
        self.assertEqual(toks, ['berisik', 'sangat'])
        self.assertFalse(any(t.startswith('tidak_') for t in toks))

    def test_negation_skips_filler_word(self):
        toks = add_negation_tokens(normalize_for_sparse('tidak ada musala').split())
        self.assertIn('tidak_musholla', toks)

    def test_negation_scope_stops_at_punctuation_and_contrast(self):
        toks = add_negation_tokens(normalize_for_sparse('tidak ramai, musala bersih').split())
        self.assertIn('tidak_ramai', toks)
        self.assertNotIn('tidak_musholla', toks)
        toks = add_negation_tokens(normalize_for_sparse('kursinya bagus tp ga nyaman').split())
        self.assertIn('tidak_nyaman', toks)
        self.assertNotIn('tidak_bagus', toks)

    def test_negation_compound_is_idempotent(self):
        once = add_negation_tokens(['tidak', 'berisik'])
        self.assertEqual(add_negation_tokens(once), once)


class IdempotencyTests(unittest.TestCase):
    def test_compatibility_punctuation_folded_before_tidy(self):
        out = normalize_for_embedding('bagus buat foto-foto.\n\n‼ flow antrian')
        self.assertNotIn('!!', out)
        self.assertEqual(normalize_for_embedding(out), out)

    def test_clean_clause_for_embedding_idempotent_when_truncated(self):
        from retrieval.dense import clean_clause_for_embedding

        text = ('kopinya enak sekali dan tempatnya nyaman. ' * 20) + 'antrian mengular.'
        once = clean_clause_for_embedding(text)
        self.assertLessEqual(len(once), 350)
        self.assertEqual(clean_clause_for_embedding(once), once)

    def test_embedding_normalization_is_idempotent(self):
        raw = 'Enak!!!\nTempatnya  nyaman 😍 banyakkkk, Rp 15.000'
        once = normalize_for_embedding(raw)
        self.assertEqual(normalize_for_embedding(once), once)


if __name__ == '__main__':
    unittest.main()
