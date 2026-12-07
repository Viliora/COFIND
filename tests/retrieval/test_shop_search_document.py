"""Dokumen FTS per toko: metadata + ulasan."""

from __future__ import annotations

from retrieval.bm25 import coffee_shop_search_document_text, shop_document_text


def test_coffee_shop_search_document_includes_metadata_and_reviews():
    shop = {
        'name': "Rice 'N Shine",
        'address': 'Jl. Danau Sentarum Pontianak',
        'google_places_snapshot': {
            'editorialSummary': {'text': 'Kafe rice bowl dan kopi.'},
            'types': ['cafe', 'restaurant'],
        },
    }
    reviews = [{'text': 'WiFi kencang colokan banyak.'}]
    doc = coffee_shop_search_document_text(shop, reviews)
    assert "Rice 'N Shine" in doc
    assert 'Danau Sentarum' in doc
    assert 'rice bowl' in doc
    assert 'WiFi kencang' in doc
    assert shop_document_text(reviews) in doc


def test_coffee_shop_search_document_reviews_only_fallback():
    doc = coffee_shop_search_document_text({}, [{'text': 'kopinya enak'}])
    assert doc == shop_document_text([{'text': 'kopinya enak'}])
