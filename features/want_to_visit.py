"""
Want-to-visit Management Utilities
CRUD operations for want_to_visit coffee shops
"""

from datetime import datetime

from core.db import db_cursor
from features.favorites import _resolve_shop_row


def add_want_to_visit(user_id, place_id):
    """Add a coffee shop to want_to_visit"""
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
                'SELECT id FROM want_to_visit WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed_pid, trimmed_pid),
            ).fetchone()

            if existing:
                return {'success': False, 'error': 'Already in want_to_visit'}

            shop = _resolve_shop_row(cursor, trimmed_pid)
            if not shop:
                return {'success': False, 'error': 'Coffee shop not found'}

            shop_id = shop[0]
            canonical_place_id = shop[1] if len(shop) > 1 else trimmed_pid

            cursor.execute(
                """
                INSERT INTO want_to_visit (user_id, shop_id, place_id, added_at)
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (user_id, shop_id, canonical_place_id, datetime.utcnow().isoformat()),
            )
            want_id = cursor.fetchone()[0]

            return {
                'success': True,
                'want_to_visit_id': want_id,
                'message': 'Added to want_to_visit',
            }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def remove_want_to_visit(user_id, place_id):
    """Remove a coffee shop from want_to_visit"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        trimmed = (place_id or '').strip()
        if not trimmed:
            return {'success': False, 'error': 'place_id required'}

        with db_cursor() as cursor:
            existing = cursor.execute(
                'SELECT id FROM want_to_visit WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            ).fetchone()

            if not existing:
                return {'success': False, 'error': 'Not in want_to_visit'}

            cursor.execute(
                'DELETE FROM want_to_visit WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            )

            return {'success': True, 'message': 'Removed from want_to_visit'}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_user_want_to_visit(user_id, limit=100):
    """Get all want_to_visit for a user"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        with db_cursor() as cursor:
            rows = cursor.execute(
                """
                SELECT w.id, w.place_id, w.added_at,
                       c.name, c.address, c.rating, c.total_reviews AS user_ratings_total
                FROM want_to_visit w
                LEFT JOIN coffee_shops c ON w.place_id = c.place_id
                WHERE w.user_id = %s
                ORDER BY w.added_at DESC
                LIMIT %s
                """,
                (user_id, limit),
            ).fetchall()

            want_list = []
            for row in rows:
                want_list.append(
                    {
                        'id': row[0],
                        'place_id': row[1],
                        'added_at': row[2],
                        'shop': {
                            'name': row[3],
                            'address': row[4],
                            'rating': row[5],
                            'user_ratings_total': row[6],
                        }
                        if row[3]
                        else None,
                    }
                )

            return {'success': True, 'want_to_visit': want_list}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def is_want_to_visit(user_id, place_id):
    """Check if a shop is in user's want_to_visit"""
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        trimmed = (place_id or '').strip()
        if not trimmed:
            return {'success': True, 'is_want_to_visit': False}

        with db_cursor() as cursor:
            existing = cursor.execute(
                'SELECT id FROM want_to_visit WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)',
                (user_id, trimmed, trimmed),
            ).fetchone()

            return {'success': True, 'is_want_to_visit': existing is not None}
    except Exception as e:
        return {'success': False, 'error': str(e)}
