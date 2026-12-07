"""Pemisah klausa: angka/rupiah utuh, tanpa emoji, tanpa kata sambung di awal."""

from retrieval.dense import split_clauses


def test_thousand_separator_does_not_split_sentence():
    out = split_clauses(
        'Harga makanannya mulai dari Rp 15.000 sampai Rp 45.000, enak dan porsinya banyak.'
    )
    assert 'Harga makanannya mulai dari Rp 15.000 sampai Rp 45.000' in out
    assert 'enak dan porsinya banyak' in out
    assert not any(c.endswith('Rp 15') or c.startswith('000') for c in out)


def test_rupiah_with_dot_prefix_stays_whole():
    out = split_clauses('Es kopi susu Rp. 18.000 enak banget')
    assert out == ['Es kopi susu Rp 18.000 enak banget']


def test_decimal_comma_and_time_not_split():
    out = split_clauses('Rating 4,5 dari kami. Buka jam 10.30 pagi')
    assert 'Rating 4,5 dari kami' in out
    assert 'Buka jam 10.30 pagi' in out


def test_leading_contrast_word_is_removed():
    out = split_clauses('Wifi nya kenceng banget. Tapi parkirnya sempit, kadang susah cari tempat.')
    assert 'parkirnya sempit' in out
    assert not any(c.lower().startswith('tapi ') for c in out)


def test_short_remainder_keeps_leading_word():
    # "walaupun mahal" -> sisa "mahal" hanya 1 kata, jadi kata sambung dipertahankan
    assert split_clauses('Walaupun mahal.') == ['Walaupun mahal']


def test_contrast_split_still_separates_mixed_sentiment():
    out = split_clauses('minumannya enak tapi lama nunggu')
    assert out == ['minumannya enak', 'lama nunggu']


def test_emoji_removed_and_wordless_fragments_dropped():
    out = split_clauses('🍰Coffee Bun: rasanya enak 😍. 4/5. 5/5')
    assert out == ['Coffee Bun: rasanya enak']


def test_empty_and_limit():
    assert split_clauses('') == []
    assert split_clauses(None) == []
    assert split_clauses('kopi enak. wifi cepat. parkir luas', limit=2) == [
        'kopi enak',
        'wifi cepat',
    ]
