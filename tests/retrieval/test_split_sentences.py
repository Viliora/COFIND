"""Pemisah kalimat (satuan vektor lajur dense): hanya tanda baca kuat yang memecah."""

from retrieval.dense import clean_clause_for_embedding, review_embedding_chunks, split_sentences


def test_contrast_word_and_comma_do_not_split():
    out = split_sentences('Tempatnya nyaman, wifinya kencang tapi parkirnya sempit. Kopinya enak!')
    assert out == ['Tempatnya nyaman, wifinya kencang tapi parkirnya sempit', 'Kopinya enak']


def test_numbers_stay_whole():
    out = split_sentences('Es kopi susu Rp. 18.000 enak. Rating 4,5 dari kami. Buka jam 10.30 pagi')
    assert out == ['Es kopi susu Rp 18.000 enak', 'Rating 4,5 dari kami', 'Buka jam 10.30 pagi']


def test_emoji_removed_and_short_or_wordless_fragments_dropped():
    out = split_sentences('🍰Coffee Bun: rasanya enak 😍. 4/5. Mantap')
    assert out == ['Coffee Bun: rasanya enak']


def test_duplicates_removed_case_insensitive():
    assert split_sentences('Kopinya enak. kopinya enak!') == ['Kopinya enak']


def test_empty_and_limit():
    assert split_sentences('') == []
    assert split_sentences(None) == []
    assert split_sentences('kopi enak. wifi cepat. parkir luas', limit=2) == [
        'kopi enak',
        'wifi cepat',
    ]


def test_embedding_chunks_are_sentences():
    out = review_embedding_chunks('Wifinya kencang, colokan banyak tapi berisik. Parkir luas')
    assert out == ['Wifinya kencang, colokan banyak tapi berisik', 'Parkir luas']


def test_embedding_chunks_fall_back_to_canonical_text():
    # Satu kata tidak lolos filter kalimat (< 2 token) tetapi tetap punya vektor.
    assert review_embedding_chunks('Mantapp!') == [clean_clause_for_embedding('Mantapp!')]
    assert review_embedding_chunks('ok') == []
