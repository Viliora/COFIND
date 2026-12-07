"""Rating + ulasan satu kesatuan: rating wajib, teks opsional, tanpa hitung ganda (tanpa DB)."""

from __future__ import annotations

from unittest.mock import patch

import vote_utils as v
from review_utils import _has_review_text_sql, _validate_rating


def test_rating_label_star_mapping_roundtrip():
    for label, star in (('love', 5), ('like', 4), ('ok', 3), ('dislike', 2), ('hate', 1)):
        assert v._rating_label_to_star(label) == star
        assert v._star_to_rating_label(star) == label
    assert v._rating_label_to_star('meh') is None


def test_rating_is_required_for_any_entry():
    with patch('review_utils.upsert_user_review') as upsert:
        out = v.upsert_vote(1, 'ChIJx', text='enak')
        assert out == {'success': False, 'error': 'Rating wajib diisi'}
        upsert.assert_not_called()

        out = v.upsert_vote(1, 'ChIJx', rating='meh')
        assert out['success'] is False
        upsert.assert_not_called()


def test_rating_only_is_allowed_and_text_is_optional():
    with patch('review_utils.upsert_user_review', return_value={'success': True}) as upsert:
        out = v.upsert_vote(1, 'ChIJx', rating='like')
        assert out['success'] is True
        args, kwargs = upsert.call_args
        assert args[2] == 4                      # like -> 4 bintang
        assert kwargs['text'] is None            # None = pertahankan ulasan lama

        v.upsert_vote(1, 'ChIJx', rating='love', text='  Nyaman buat WFC  ')
        assert upsert.call_args.kwargs['text'] == 'Nyaman buat WFC'
        assert upsert.call_args.args[2] == 5

        v.upsert_vote(1, 'ChIJx', rating='ok', text='')
        assert upsert.call_args.kwargs['text'] == ''   # '' = hanya rating


def test_validate_rating_bounds():
    assert _validate_rating(5) and _validate_rating(1) and _validate_rating('3')
    assert not _validate_rating(None)
    assert not _validate_rating(0) and not _validate_rating(6) and not _validate_rating('x')


def test_cofind_entry_counts_once_and_google_only_adds_stars():
    acc = v._empty_vote_accumulator()
    cofind = {'review_source': 'cofind', 'rating': 5.0}
    google = {'review_source': 'google_places', 'rating': 4.0}

    v._accumulate_review_row(acc, cofind, include_review_stars=True)
    v._accumulate_review_row(acc, google, include_review_stars=True)
    assert acc['total_votes'] == 1                      # hanya entri Cofind
    assert acc['rating_counts']['love'] == 1            # tidak ganda
    assert acc['rating_counts']['like'] == 1            # bintang Google
    assert acc['review_star_counts']['5'] == 1 and acc['review_star_counts']['4'] == 1

    # Mode rekomendasi: bintang Google tidak ikut, sinyal komunitas hanya dari entri Cofind.
    rec = v._empty_vote_accumulator()
    v._accumulate_review_row(rec, cofind, include_review_stars=False)
    v._accumulate_review_row(rec, google, include_review_stars=False)
    assert rec['total_votes'] == 1
    assert rec['rating_counts'] == {'love': 1, 'like': 0, 'ok': 0, 'dislike': 0, 'hate': 0}
    assert sum(rec['review_star_counts'].values()) == 0


def test_summary_has_no_removed_attribute_keys():
    summary = v._finalize_vote_summary(v._empty_vote_accumulator())
    for key in ('presence_counts', 'best_for_counts', 'slider_averages', 'slider_distributions'):
        assert key not in summary


def test_rating_only_entries_are_excluded_from_text_listings():
    sql = _has_review_text_sql('r')
    assert "r.review_source" in sql and "TRIM(r.review_text)" in sql
    assert "<> 'cofind'" in sql      # ulasan Google tidak terpengaruh
