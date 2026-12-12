from recommendation.summary_evidence_spans import build_summary_evidence_spans


def test_matches_substring_from_quote_in_summary():
    summary = 'Suasana tenang dan wifi stabil cocok untuk kerja dari kafe.'
    quotes = [
        {
            'quote': 'wifi stabil dan cocok untuk kerja',
            'quote_full': 'wifi stabil dan cocok untuk kerja dari kafe, tempatnya nyaman.',
            'review_id': 42,
            'rating': 5,
        },
    ]
    spans = build_summary_evidence_spans(summary, quotes)
    assert spans
    assert any('wifi stabil' in s['text'].lower() for s in spans)
    assert spans[0]['evidence']['review_id'] == 42


def test_quoted_span_in_summary_links_to_quote():
    summary = 'Pengunjung bilang "tempatnya cozy untuk nongkrong" di ulasan.'
    quotes = [
        {
            'quote': 'tempatnya cozy untuk nongkrong',
            'quote_full': 'tempatnya cozy untuk nongkrong sambil ngopi',
            'review_id': 7,
        },
    ]
    spans = build_summary_evidence_spans(summary, quotes)
    assert spans
    assert spans[0]['text'].lower().startswith('tempatnya cozy')
    assert spans[0]['evidence']['review_id'] == 7


def test_span_dropped_when_clause_does_not_support_query():
    summary = 'Wifi stabil dan kencang, tempatnya juga punya parkiran luas.'
    quotes = [
        {
            'quote': 'wifi stabil dan kencang, parkiran luas banget',
            'quote_full': 'wifi stabil dan kencang, parkiran luas banget',
            'review_id': 1,
        }
    ]

    def supports(clause):
        return 'wifi' in clause.lower()

    spans = build_summary_evidence_spans(summary, quotes, supports_query=supports)
    assert spans
    assert all('parkiran' not in s['text'].lower() for s in spans)
    assert any('wifi' in s['text'].lower() for s in spans)


def test_no_span_when_nothing_supports_query():
    summary = 'Tempatnya luas dan bersih sekali.'
    quotes = [{'quote': 'tempatnya luas dan bersih sekali', 'review_id': 2}]
    assert build_summary_evidence_spans(summary, quotes, supports_query=lambda c: False) == []


def _supports_cool_room(clause):
    from generation.need_evidence import clause_polarity

    tokens = set(clause.lower().replace(',', ' ').split())
    return clause_polarity(clause) != 'negative' and bool(tokens & {'adem', 'dingin', 'sejuk'})


_MUSHOLA_REVIEW = (
    'di sini ada mushollah yang bersih, adem dan wangi '
    '(tapi sayang agak nyatu dan terlalu bersampingan dengan toilet)'
)


def test_complaint_after_parenthesized_contrast_is_not_evidence():
    # Kasus nyata: keluhan toilet menumpang kata "adem" di klausa yang sama.
    summary = 'Ruangannya adem dan wangi, letaknya terlalu bersampingan dengan toilet.'
    quotes = [{'quote': _MUSHOLA_REVIEW, 'quote_full': _MUSHOLA_REVIEW, 'review_id': 3}]
    spans = build_summary_evidence_spans(summary, quotes, supports_query=_supports_cool_room)
    assert all('toilet' not in s['text'].lower() for s in spans)


def test_phrase_in_summary_caveat_is_not_evidence():
    # Pujian dan keluhan satu klausa tanpa penanda kontras: hanya konteks ringkasan yang
    # menunjukkan bahwa frasa ini catatan, bukan bukti.
    review = 'ruangannya adem dan posisinya dekat dengan toilet umum'
    summary = 'Tempatnya nyaman, meski ada catatan posisinya dekat dengan toilet umum.'
    quotes = [{'quote': review, 'quote_full': review, 'review_id': 4}]
    spans = build_summary_evidence_spans(summary, quotes, supports_query=_supports_cool_room)
    assert all('toilet' not in s['text'].lower() for s in spans)


def test_supporting_phrase_still_linked_next_to_contrast():
    review = 'ruangannya adem banget dan sejuk, tapi parkirannya sempit'
    summary = 'Satu pengunjung menyebut ruangannya adem banget dan sejuk untuk duduk lama.'
    quotes = [{'quote': review, 'quote_full': review, 'review_id': 5}]
    spans = build_summary_evidence_spans(summary, quotes, supports_query=_supports_cool_room)
    assert any('adem banget' in s['text'].lower() for s in spans)
