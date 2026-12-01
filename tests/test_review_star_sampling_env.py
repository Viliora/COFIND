"""Kuota sampling per bintang harus mengikuti COFIND_STAR_MAX_PER_BUCKET_1_4.

Nilai dibaca sekali saat import, jadi modul di-reload di bawah env yang diatur
eksplisit, lalu dikembalikan ke keadaan semula agar test lain tidak terpengaruh.
"""

from __future__ import annotations

import importlib

import pytest

import review_star_sampling


@pytest.fixture
def reload_sampling(monkeypatch):
    def _reload(value):
        if value is None:
            monkeypatch.delenv("COFIND_STAR_MAX_PER_BUCKET_1_4", raising=False)
        else:
            monkeypatch.setenv("COFIND_STAR_MAX_PER_BUCKET_1_4", str(value))
        return importlib.reload(review_star_sampling)

    yield _reload
    monkeypatch.delenv("COFIND_STAR_MAX_PER_BUCKET_1_4", raising=False)
    importlib.reload(review_star_sampling)


def _rows(n: int, rating: int = 1):
    return [{"id": i, "rating": rating, "text": f"t{i}", "review_text": f"t{i}"} for i in range(n)]


def test_default_quota_is_20(reload_sampling):
    mod = reload_sampling(None)
    assert mod.per_star_take_count(76) == 20
    ids, telem = mod.select_review_ids_to_keep(_rows(76), cap=100)
    assert len(ids) == 20
    assert telem["per_star_selected"]["1"] == 20


def test_quota_follows_env_value_10(reload_sampling):
    """Konfigurasi .env aplikasi (10) benar-benar dipakai."""
    mod = reload_sampling(10)
    assert mod.per_star_take_count(76) == 10
    assert mod.per_star_take_count(7) == 7
    ids, telem = mod.select_review_ids_to_keep(_rows(76), cap=100)
    assert len(ids) == 10
    assert telem["per_star_selected"]["1"] == 10


def test_quota_never_below_one(reload_sampling):
    mod = reload_sampling(0)
    assert mod.per_star_take_count(50) == 1
