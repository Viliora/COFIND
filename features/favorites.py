"""
Favorites Management Utilities
CRUD operations for favorite coffee shops
"""

from datetime import datetime

from core.db import db_cursor


def _resolve_shop_row(cursor, place_id):
    """Cari baris coffee_shops: exact place_id, lalu TRIM(place_id)."""
    trimmed = (place_id or '').strip()
    if not trimmed:
        return None
    shop = cursor.execute(
        'SELECT id, place_id FROM coffee_shops WHERE place_id = %s',
        (trimmed,),
    ).fetchone()
    if shop:
        return shop
    shop = cursor.execute(
        'SELECT id, place_id FROM coffee_shops WHERE TRIM(place_id) = %s',
        (trimmed,),
    ).fetchone()
    return shop


def add_favorite(user_id, place_id):
    """Add a coffee shop to favorites"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        trimmed_pid = (place_id or '').strip()
        if not trimmed_pid:
            return {'success': False, 'error': 'place_id required'}

        with db_cursor() as cursor:
            existing = cursor.execute(
                'SELECT id FROM favorites WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed_pid, trimmed_pid),
            ).fetchone()

            if existing:
                return {'success': False, 'error': 'Already in favorites'}

            shop = _resolve_shop_row(cursor, trimmed_pid)
            if not shop:
                return {'success': False, 'error': 'Coffee shop not found'}

            shop_id = shop[0]
            canonical_place_id = shop[1] if len(shop) > 1 else trimmed_pid

            cursor.execute(
                """
                INSERT INTO favorites (user_id, shop_id, place_id, added_at)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (user_id, shop_id, canonical_place_id, datetime.utcnow().isoformat()),
            )
            favorite_id = cursor.fetchone()[0]

            return {
                'success': True,
                'favorite_id': favorite_id,
                'message': 'Added to favorites',
            }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def remove_favorite(user_id, place_id):
    """Remove a coffee shop from favorites"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        trimmed = (place_id or '').strip()
        if not trimmed:
            return {'success': False, 'error': 'place_id required'}

        with db_cursor() as cursor:
            favorite = cursor.execute(
                'SELECT id FROM favorites WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            ).fetchone()

            if not favorite:
                return {'success': False, 'error': 'Not in favorites'}

            cursor.execute(
                'DELETE FROM favorites WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            )

            return {'success': True, 'message': 'Removed from favorites'}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_user_favorites(user_id, limit=100):
    """Get all favorites for a user"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        with db_cursor() as cursor:
            favorites = cursor.execute(
                """
                SELECT f.id, f.place_id, f.added_at,
                       c.name, c.address, c.rating
                FROM favorites f
                LEFT JOIN coffee_shops c ON f.place_id = c.place_id
                WHERE f.user_id = %s
                ORDER BY f.added_at DESC
                LIMIT %s
            """,
                (user_id, limit),
            ).fetchall()

            favorite_list = []
            for fav in favorites:
                favorite_list.append(
                    {
                        'id': fav[0],
                        'place_id': fav[1],
                        'created_at': fav[2],
                        'shop': {'name': fav[3], 'address': fav[4], 'rating': fav[5]}
                        if fav[3]
                        else None,
                    }
                )

            return {'success': True, 'favorites': favorite_list}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def is_favorite(user_id, place_id):
    """Check if a shop is in user's favorites"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        trimmed = (place_id or '').strip()
        if not trimmed:
            return {'success': True, 'is_favorite': False}

        with db_cursor() as cursor:
            favorite = cursor.execute(
                'SELECT id FROM favorites WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            ).fetchone()

            return {'success': True, 'is_favorite': favorite is not None}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_favorite_count(place_id):
    """Get number of times a coffee shop is favorited"""
    try:
        trimmed = (place_id or '').strip()
        if not trimmed:
            return {'success': True, 'count': 0}

        with db_cursor() as cursor:
            count = cursor.execute(
                'SELECT COUNT(*) FROM favorites WHERE place_id = %s OR TRIM(place_id) = %s',
                (trimmed, trimmed),
            ).fetchone()[0]

            return {'success': True, 'count': count}
    except Exception as e:
        return {'success': False, 'error': str(e)}
