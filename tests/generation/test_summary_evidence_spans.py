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
