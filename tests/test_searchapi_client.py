"""Unit test SearchApi client (tanpa panggilan jaringan)."""

from __future__ import annotations

from searchapi_client import (
    extract_data_id_from_maps_uri,
    searchapi_review_to_snapshot_row,
)


def test_extract_data_id_from_standard_maps_url():
    url = (
        'https://www.google.com/maps/place/Aming+Coffee+Ilham/@-0.02633,109.342503,15z/'
        'data=!4m6!3m5!1s0x2e1d5940389df3e9:0x1d63e19c7dd55d71!8m2!3d-0.0542376!4d109.3055719'
    )
    assert extract_data_id_from_maps_uri(url) == '0x2e1d5940389df3e9:0x1d63e19c7dd55d71'


def test_extract_data_id_bare():
    assert extract_data_id_from_maps_uri('0x89c25a21fb011c85:0x33df10e49762f8e4') == (
        '0x89c25a21fb011c85:0x33df10e49762f8e4'
    )


def test_extract_data_id_missing():
    assert extract_data_id_from_maps_uri('') is None
    assert extract_data_id_from_maps_uri('https://example.com') is None


def test_google_maps_reviews_search_includes_place_id_with_token():
    from unittest.mock import MagicMock, patch

    from searchapi_client import google_maps_reviews_search

    session_resp = MagicMock()
    session_resp.raise_for_status = MagicMock()
    session_resp.json.return_value = {
        'search_metadata': {'status': 'Success'},
        'reviews': [],
    }
    with (
        patch('searchapi_client.resolve_searchapi_key', return_value='test-key'),
        patch(
            'searchapi_client.requests.get',
            return_value=session_resp,
        ) as get_mock,
    ):
        google_maps_reviews_search(
            place_id='ChIJx',
            next_page_token='PAGE2',
        )
    params = get_mock.call_args.kwargs['params']
    assert params['place_id'] == 'ChIJx'
    assert params['next_page_token'] == 'PAGE2'


def test_searchapi_review_to_snapshot_row():
    row = searchapi_review_to_snapshot_row(
        {
            'review_id': 'abc',
            'rating': 5,
            'text': 'Enak',
            'date': '2 bulan lalu',
            'iso_date': '2026-01-15T10:00:00Z',
            'user': {'name': 'Budi'},
        }
    )
    assert row['rating'] == 5
    assert row['text'] == 'Enak'
    assert row['author_display_name'] == 'Budi'
    assert row['review_id'] == 'abc'
    assert row['publish_time'] is not None
