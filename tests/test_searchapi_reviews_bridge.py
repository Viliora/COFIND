"""Batas fetch ulasan SearchApi per coffee shop."""

from __future__ import annotations

from review_star_sampling import (
    _review_dedupe_key,
    per_star_take_count,
    sample_reviews_stratified_by_rating,
)
from searchapi_reviews_bridge import (
    DEFAULT_MAX_REVIEWS_PER_SHOP,
    SORT_FETCH_ALL_WITH_TEXT,
    is_small_shop_full_text_fetch,
    merge_reviews_low_then_high,
    resolve_max_pages_for_small_text_fetch,
    resolve_max_pages_for_target,
    resolve_shop_review_fetch_target,
    shop_total_reviews_from_row,
)


def test_shop_total_reviews_from_row():
    assert shop_total_reviews_from_row({'total_reviews': 805}) == 805
    assert shop_total_reviews_from_row({'total_reviews': 0}) is None
    assert shop_total_reviews_from_row({}) is None


def test_resolve_target_default_cap_100():
    shop = {'total_reviews': 3125}
    assert (
        resolve_shop_review_fetch_target(shop, max_reviews_override=None)
        == DEFAULT_MAX_REVIEWS_PER_SHOP
    )


def test_resolve_target_respects_smaller_db_total():
    shop = {'total_reviews': 40}
    assert resolve_shop_review_fetch_target(shop, max_reviews_override=None) == 40


def test_small_shop_full_text_fetch_flag():
    assert is_small_shop_full_text_fetch({'total_reviews': 40}) is True
    assert is_small_shop_full_text_fetch({'total_reviews': 100}) is True
    assert is_small_shop_full_text_fetch({'total_reviews': 101}) is False
    assert is_small_shop_full_text_fetch({}) is False


def test_small_shop_pages_at_least_as_many_as_stratified():
    small_pages = resolve_max_pages_for_small_text_fetch(80, max_pages_override=None)
    strat_pages = resolve_max_pages_for_target(80, max_pages_override=None)
    assert small_pages >= strat_pages
    assert SORT_FETCH_ALL_WITH_TEXT == 'fetch_all_with_text'


def test_resolve_target_override_caps():
    shop = {'total_reviews': 3125}
    assert resolve_shop_review_fetch_target(shop, max_reviews_override=60) == 60


def test_resolve_max_pages_scales_with_cap():
    pages = resolve_max_pages_for_target(100, max_pages_override=None)
    assert 10 <= pages <= 20


def test_resolve_max_pages_override_fixed():
    assert resolve_max_pages_for_target(900, max_pages_override=7) == 7


def test_review_dedupe_key_prefers_review_id():
    a = _review_dedupe_key({'review_id': 'abc', 'text': 'x'})
    b = _review_dedupe_key({'review_id': 'abc', 'text': 'y'})
    assert a == b


def test_per_star_take_count_example_76():
    assert per_star_take_count(76) == 76
    assert per_star_take_count(19) == 19
    assert per_star_take_count(0) == 0


def test_sample_stratified_caps_at_100():
    rows = []
    for star in range(1, 6):
        rows += [
            {'review_id': f's{star}-{i}', 'rating': star, 'text': f'a{star}-{i}'} for i in range(40)
        ]
    sampled, telem = sample_reviews_stratified_by_rating(rows, cap=100)
    assert telem['per_star_selected']['5'] == 40
    assert telem['per_star_selected']['4'] == 40
    assert telem['per_star_selected']['3'] == 20
    assert len(sampled) == 100
    assert all(_review_dedupe_key(r) for r in sampled)


def test_sample_stratified_small_star_takes_all():
    rows = [{'review_id': f's1-{i}', 'rating': 1, 'text': str(i)} for i in range(8)]
    rows += [{'review_id': f's2-{i}', 'rating': 2, 'text': str(i)} for i in range(50)]
    sampled, telem = sample_reviews_stratified_by_rating(rows, cap=100)
    assert telem['per_star_selected']['1'] == 8
    assert telem['per_star_selected']['2'] == 50


def test_merge_reviews_low_then_high_order_and_cap():
    low = [{'review_id': '1', 'rating': 1, 'text': 'a'}]
    high = [
        {'review_id': '2', 'rating': 5, 'text': 'b'},
        {'review_id': '1', 'rating': 1, 'text': 'a'},
    ]
    merged = merge_reviews_low_then_high(low, high, cap=2)
    assert len(merged) == 2
    assert merged[0]['review_id'] == '1'
    assert merged[1]['review_id'] == '2'
