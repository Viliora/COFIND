"""Sampling per bintang + prioritas teks."""

from __future__ import annotations

from review_star_sampling import (
    review_has_text,
    sample_reviews_stratified_by_rating,
    select_review_ids_to_keep,
)


def test_prefers_reviews_with_text_in_star_bucket():
    rows = []
    for i in range(25):
        rows.append({"id": i, "rating": 1, "text": "", "review_text": ""})
    for i in range(25, 35):
        rows.append({"id": i, "rating": 1, "text": f"ulasan panjang {i}", "review_text": f"ulasan panjang {i}"})
    kept, telem = sample_reviews_stratified_by_rating(rows, cap=100)
    assert telem["per_star_selected"]["1"] == 20
    kept_with_text = sum(1 for r in kept if review_has_text(r))
    assert kept_with_text == 10


def test_strict_trim_does_not_exceed_per_star_quota():
    rows = [{"id": i, "rating": 1, "text": f"t{i}", "review_text": f"t{i}"} for i in range(76)]
    ids, telem = select_review_ids_to_keep(rows, cap=100)
    assert len(ids) == 20
    assert telem["per_star_selected"]["1"] == 20


def test_select_review_ids_to_keep_db_shape():
    rows = [{"id": 1, "rating": 5, "review_text": "enak"}, {"id": 2, "rating": 5, "review_text": ""}]
    ids, telem = select_review_ids_to_keep(rows, cap=1)
    assert ids == {1}
    assert telem["kept_with_text"] == 1


def test_star5_capped_at_20_like_other_stars():
    rows = []
    rid = 0
    for star in range(1, 5):
        for _ in range(10):
            rid += 1
            rows.append({"id": rid, "rating": star, "text": f"s{star}", "review_text": f"s{star}"})
    for _ in range(60):
        rid += 1
        rows.append({"id": rid, "rating": 5, "text": "five", "review_text": "five"})
    kept, telem = sample_reviews_stratified_by_rating(rows, cap=100, fill_to_cap=True)
    assert telem["per_star_selected"]["1"] == 10
    assert telem["per_star_selected"]["4"] == 10
    assert telem["per_star_selected"]["5"] == 20
    assert len(kept) == 60