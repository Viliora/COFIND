from gmaps_scraper_bridge import (
    collect_reviews_from_entry,
    entry_to_snapshot_shop,
    normalize_gmaps_review,
    place_id_maps_url,
)


def test_place_id_maps_url():
    assert 'place_id:ChIJabc' in place_id_maps_url('ChIJabc')


def test_normalize_gmaps_review_micros():
    rev = {
        'Name': 'Alice',
        'text_original': 'Kopi enak',
        'rating_float': 4.5,
        'posted_at_unix_micros': 1_700_000_000_000_000,
        'When': '2 bulan lalu',
        'review_id': 'r1',
    }
    out = normalize_gmaps_review(rev)
    assert out['author_display_name'] == 'Alice'
    assert out['rating'] == 4
    assert out['text'] == 'Kopi enak'
    assert out['publish_time'] == 1_700_000_000


def test_collect_reviews_dedupes_extended():
    entry = {
        'input_id': 'ChIJx',
        'user_reviews': [
            {'review_id': 'a', 'Name': 'U1', 'text_original': 'x', 'rating_float': 5},
        ],
        'user_reviews_extended': [
            {'review_id': 'a', 'Name': 'U1', 'text_original': 'x', 'rating_float': 5},
            {'review_id': 'b', 'Name': 'U2', 'text_original': 'y', 'rating_float': 4},
        ],
    }
    reviews = collect_reviews_from_entry(entry)
    assert len(reviews) == 2


def test_entry_to_snapshot_shop():
    entry = {
        'input_id': 'ChIJdb',
        'place_id': 'ChIJgoogle',
        'title': 'Test Cafe',
        'review_rating': 4.8,
        'review_count': 120,
        'link': 'https://maps.google.com/?cid=1',
        'address': 'Jl. Test',
        'user_reviews': [
            {
                'review_id': 'z',
                'Name': 'Bob',
                'text_original': 'ok',
                'rating_float': 5,
                'posted_at_unix_micros': 1_600_000_000_000_000,
            }
        ],
    }
    shop = entry_to_snapshot_shop(entry)
    assert shop['db_place_id'] == 'ChIJdb'
    assert shop['google_place_id'] == 'ChIJgoogle'
    assert shop['reviews_count_returned'] == 1
    assert shop['reviews'][0]['author_display_name'] == 'Bob'
