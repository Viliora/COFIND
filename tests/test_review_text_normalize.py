from review_text_normalize import (
    compute_review_text_normalized,
    review_match_text,
    tokenize_precomputed_match_text,
    tokenize_review_for_match,
)


def test_offline_tokenize_uses_stored_column_not_raw_slang_pass():
    review = {
        'text': 'WFC enak colokan banyak',
        'review_text_normalized': 'work from cafe enak stopkontak banyak',
    }
    assert review_match_text(review) == 'work from cafe enak stopkontak banyak'
    tokens = tokenize_review_for_match(review)
    assert 'stopkontak' in tokens
    assert 'wfc' not in tokens


def test_compute_matches_runtime_helper():
    raw = 'WFC + colokan oke'
    stored = compute_review_text_normalized(raw)
    assert 'work from cafe' in stored
    assert 'stopkontak' in tokenize_precomputed_match_text(stored)