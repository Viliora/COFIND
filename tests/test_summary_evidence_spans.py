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