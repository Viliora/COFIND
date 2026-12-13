"""Endpoint panel admin: dashboard, user, coffee shop, review, dan pengaturan."""

from __future__ import annotations

import re
import time
from datetime import datetime

from flask import Blueprint, jsonify, request

from api.admin_coffee_shop import (
    normalize_shop_write_payload,
    shop_row_to_admin_list_item,
)
from core.db import dict_from_row, get_connection, sql_user_flag_false, sql_user_flag_true
from core.db_helpers import paginate_query
from core.log import get_logger
from core.redis_client import ping_redis
from core.telemetry import (
    fetch_pill_demand_stats,
    fetch_pipeline_dashboard_stats,
    full_pipeline_config,
)
from features.auth import hash_password, update_user_profile
from features.auth_guards import require_admin
from features.catalog_cache import invalidate_catalog_cache
from features.facilities import (
    default_facilities_entry,
    load_facility_entry,
    save_facilities_entry,
)
from features.feedback import ensure_recommendation_feedback_table
from features.reviews import ensure_review_report_snapshot_columns
from generation.llm import GEMINI_MODEL, llm_is_available
from retrieval.embedding_store import fetch_embedding_coverage_stats
from retrieval.search_store import refresh_shop_search_documents_safely

REVIEW_AUTHOR_COALESCE_SQL = """
    COALESCE(
        NULLIF(TRIM(u.username), ''),
        NULLIF(TRIM(p.full_name), ''),
        NULLIF(TRIM(r.author_display_name), '')
    )
"""


def _review_author_display(row: dict) -> str:
    """Nama penulis: akun Cofind, lalu profil, lalu author_display_name (Google)."""
    for key in ('username', 'full_name', 'author_display_name'):
        val = str((row or {}).get(key) or '').strip()
        if val:
            return val
    return 'Anonim'


def _close_reports_for_deleted_reviews(cursor, review_ids, note, *, with_snapshot):
    """Sebelum ulasan dihapus: simpan cuplikannya di laporan dan tutup laporan yang terbuka.

    Laporan tidak dihapus. Setelah migrasi 007, FK review_id ON DELETE SET NULL menjaga
    laporan tetap ada sebagai riwayat moderasi; sebelum migrasi, FK lama (CASCADE) masih
    ikut menghapusnya seperti dulu.
    """
    ids = [int(i) for i in review_ids or [] if i is not None]
    if not ids:
        return
    placeholders = ','.join('?' * len(ids))
    if with_snapshot:
        cursor.execute(
            f"""
            UPDATE review_reports rr
            SET review_text_snapshot = COALESCE(rr.review_text_snapshot, r.review_text),
                review_rating_snapshot = COALESCE(rr.review_rating_snapshot, r.rating),
                review_place_id_snapshot = COALESCE(rr.review_place_id_snapshot, r.place_id)
            FROM reviews r
            WHERE r.id = rr.review_id AND rr.review_id IN ({placeholders})
            """,
            ids,
        )
    cursor.execute(
        f"""
        UPDATE review_reports
        SET status = 'resolved',
            resolved_at = ?,
            admin_notes = TRIM(COALESCE(admin_notes, '') || ' ' || ?)
        WHERE review_id IN ({placeholders})
          AND LOWER(COALESCE(status, 'pending')) IN ('pending', 'reviewed')
        """,
        [datetime.utcnow().isoformat(), note, *ids],
    )


from features.pros_cons import fetch_pros_cons_stats_batch, refresh_pros_cons
from retrieval.dense import semantic_embedding_cache_stats

bp = Blueprint('admin', __name__)
LOG_API = get_logger('api')
LOG_ADMIN = get_logger('admin')


@bp.route('/api/admin/dashboard', methods=['GET'])
def admin_dashboard():
    admin_user, error_response = require_admin()
    if error_response:
        return error_response

    def _normalize_activity_created_at(value):
        """Samakan created_at ke ISO string agar aman untuk sort + JSON."""
        if value is None:
            return ''
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value)

    def _safe_int(value, default=0):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            LOG_API.exception('admin_dashboard gagal')
            return default

    def _fetch_count_map(sql, params=()):
        rows = cursor.execute(sql, params).fetchall()
        result = {}
        for row in rows or []:
            rd = dict_from_row(cursor, row) or {}
            key = rd.get('key')
            if key is None and len(row) >= 2:
                key = row[0]
            result[str(key or '')] = _safe_int(
                rd.get('cnt') if 'cnt' in rd else (row[1] if len(row) > 1 else 0)
            )
        return result

    try:
        conn = get_connection()
        cursor = conn.cursor()

        coffee_shop_count = cursor.execute('SELECT COUNT(*) FROM coffee_shops').fetchone()[0]
        stats = {
            'total_users': cursor.execute('SELECT COUNT(*) FROM users').fetchone()[0],
            'total_coffee_shops': coffee_shop_count,
            'total_facilities': coffee_shop_count,
            'total_reviews': cursor.execute('SELECT COUNT(*) FROM reviews').fetchone()[0],
            'total_review_reports': cursor.execute(
                'SELECT COUNT(*) FROM review_reports'
            ).fetchone()[0],
            'pending_reports': cursor.execute(
                "SELECT COUNT(*) FROM review_reports WHERE LOWER(COALESCE(status, 'pending')) = 'pending'"
            ).fetchone()[0],
        }

        # --- Feedback rekomendasi LLM (helpful / not_helpful) ---
        recommendation_feedback = {
            'helpful': 0,
            'not_helpful': 0,
            'total': 0,
            'helpful_rate': None,
            'unique_users': 0,
        }
        try:
            ensure_recommendation_feedback_table()
            vote_map = _fetch_count_map(
                """
                SELECT vote AS key, COUNT(*) AS cnt
                FROM recommendation_feedback
                GROUP BY vote
                """
            )
            recommendation_feedback['helpful'] = vote_map.get('helpful', 0)
            recommendation_feedback['not_helpful'] = vote_map.get('not_helpful', 0)
            recommendation_feedback['total'] = (
                recommendation_feedback['helpful'] + recommendation_feedback['not_helpful']
            )
            if recommendation_feedback['total'] > 0:
                recommendation_feedback['helpful_rate'] = round(
                    100.0 * recommendation_feedback['helpful'] / recommendation_feedback['total'],
                    1,
                )
            recommendation_feedback['unique_users'] = _safe_int(
                cursor.execute(
                    'SELECT COUNT(DISTINCT user_id) FROM recommendation_feedback'
                ).fetchone()[0]
            )
        except Exception as fb_err:
            LOG_ADMIN.warning(f'dashboard recommendation_feedback: {fb_err}')

        feedback_by_preference = []
        try:
            pref_rows = cursor.execute(
                """
                SELECT preferences_key,
                       SUM(CASE WHEN vote = 'helpful' THEN 1 ELSE 0 END) AS helpful,
                       SUM(CASE WHEN vote = 'not_helpful' THEN 1 ELSE 0 END) AS not_helpful,
                       COUNT(*) AS total
                FROM recommendation_feedback
                GROUP BY preferences_key
                ORDER BY total DESC
                LIMIT 24
                """
            ).fetchall()
            retired_pills = frozenset({'bersantai'})
            for row in pref_rows or []:
                rd = dict_from_row(cursor, row) or {}
                preferences_key = rd.get('preferences_key') or '(kosong)'
                key_pills = {
                    part.strip().lower() for part in str(preferences_key).split('+') if part.strip()
                }
                if key_pills & retired_pills:
                    continue
                feedback_by_preference.append(
                    {
                        'preferences_key': preferences_key,
                        'helpful': _safe_int(rd.get('helpful')),
                        'not_helpful': _safe_int(rd.get('not_helpful')),
                        'total': _safe_int(rd.get('total')),
                    }
                )
                if len(feedback_by_preference) >= 8:
                    break
        except Exception as pref_err:
            LOG_ADMIN.warning(f'dashboard feedback_by_preference: {pref_err}')

        # --- Kontribusi user terhadap pengayaan coffee shop (review + foto) ---
        top_contributors = []
        try:
            contrib_rows = cursor.execute(
                f"""
                SELECT u.id AS user_id,
                       u.username,
                       COUNT(r.id) AS review_count,
                       COUNT(DISTINCT r.place_id) AS shop_count
                FROM users u
                INNER JOIN reviews r ON r.user_id = u.id
                WHERE {sql_user_flag_false('u.is_admin')}
                GROUP BY u.id, u.username
                ORDER BY review_count DESC
                LIMIT 8
                """
            ).fetchall()
            for row in contrib_rows or []:
                rd = dict_from_row(cursor, row) or {}
                top_contributors.append(
                    {
                        'user_id': rd.get('user_id'),
                        'username': rd.get('username') or 'Anonim',
                        'review_count': _safe_int(rd.get('review_count')),
                        'photo_count': 0,
                        'shop_count': _safe_int(rd.get('shop_count')),
                    }
                )
        except Exception as contrib_err:
            LOG_ADMIN.warning(f'dashboard top_contributors: {contrib_err}')

        most_reviewed_shops = []
        try:
            shop_rows = cursor.execute(
                """
                SELECT c.place_id,
                       c.name AS shop_name,
                       COUNT(r.id) AS review_count,
                       COUNT(DISTINCT r.user_id) AS unique_reviewers
                FROM coffee_shops c
                INNER JOIN reviews r ON r.place_id = c.place_id
                GROUP BY c.place_id, c.name
                ORDER BY review_count DESC
                LIMIT 8
                """
            ).fetchall()
            for row in shop_rows or []:
                rd = dict_from_row(cursor, row) or {}
                most_reviewed_shops.append(
                    {
                        'place_id': rd.get('place_id'),
                        'shop_name': rd.get('shop_name') or rd.get('place_id') or 'Coffee Shop',
                        'review_count': _safe_int(rd.get('review_count')),
                        'unique_reviewers': _safe_int(rd.get('unique_reviewers')),
                    }
                )
        except Exception as shop_err:
            LOG_ADMIN.warning(f'dashboard most_reviewed_shops: {shop_err}')

        # --- Tren review 14 hari terakhir ---
        reviews_trend = []
        try:
            trend_rows = cursor.execute(
                """
                SELECT TO_CHAR(DATE(created_at), 'YYYY-MM-DD') AS day_key,
                       COUNT(*) AS cnt
                FROM reviews
                WHERE created_at >= (CURRENT_DATE - INTERVAL '13 days')
                GROUP BY DATE(created_at)
                ORDER BY DATE(created_at)
                """
            ).fetchall()
            trend_map = {}
            for row in trend_rows or []:
                rd = dict_from_row(cursor, row) or {}
                day_key = str(rd.get('day_key') or (row[0] if row else '') or '')[:10]
                trend_map[day_key] = _safe_int(
                    rd.get('cnt') if 'cnt' in rd else (row[1] if len(row) > 1 else 0)
                )

            from datetime import timedelta

            today = datetime.utcnow().date()
            for offset in range(13, -1, -1):
                day = today - timedelta(days=offset)
                key = day.isoformat()
                reviews_trend.append(
                    {
                        'date': key,
                        'label': day.strftime('%d/%m'),
                        'count': trend_map.get(key, 0),
                    }
                )
        except Exception as trend_err:
            LOG_ADMIN.warning(f'dashboard reviews_trend: {trend_err}')

        # --- Ringkasan aktivitas (hanya review & laporan; user baru tidak ditonjolkan) ---
        activities = []

        recent_reviews = cursor.execute(f"""
            SELECT r.id, {REVIEW_AUTHOR_COALESCE_SQL} AS username, c.name AS shop_name, r.created_at
            FROM reviews r
            LEFT JOIN users u ON u.id = r.user_id
            LEFT JOIN user_profiles p ON p.user_id = u.id
            LEFT JOIN coffee_shops c ON c.place_id = r.place_id
            ORDER BY r.created_at DESC
            LIMIT 5
        """).fetchall()
        for row in recent_reviews:
            rd = dict_from_row(cursor, row)
            activities.append(
                {
                    'type': 'review',
                    'title': f'Review baru untuk {rd["shop_name"] or "Coffee Shop"}',
                    'description': f'Oleh {rd.get("username") or "Anonim"}',
                    'created_at': _normalize_activity_created_at(rd['created_at']),
                }
            )

        recent_reports = cursor.execute("""
            SELECT rr.id, rr.report_reason, rr.status, rr.created_at, c.name AS shop_name
            FROM review_reports rr
            LEFT JOIN reviews r ON r.id = rr.review_id
            LEFT JOIN coffee_shops c ON c.place_id = r.place_id
            ORDER BY rr.created_at DESC
            LIMIT 5
        """).fetchall()
        for row in recent_reports:
            rd = dict_from_row(cursor, row)
            activities.append(
                {
                    'type': 'report',
                    'title': f'Laporan review: {rd["report_reason"] or "Tanpa alasan"}',
                    'description': f'{rd["shop_name"] or "Coffee Shop"} • status {rd["status"] or "pending"}',
                    'created_at': _normalize_activity_created_at(rd['created_at']),
                }
            )

        activities = sorted(
            activities, key=lambda item: item.get('created_at') or '', reverse=True
        )[:6]

        pipeline_telemetry = {}
        try:
            pipeline_telemetry = fetch_pipeline_dashboard_stats(days=14)
        except Exception as pipe_err:
            LOG_ADMIN.warning(f'dashboard pipeline_telemetry: {pipe_err}')

        pill_demand = {}
        try:
            pill_demand = fetch_pill_demand_stats(days=14)
        except Exception as pill_err:
            LOG_ADMIN.warning(f'dashboard pill_demand: {pill_err}')

        try:
            from features.events import count_events_since

            stats['events_24h'] = count_events_since(hours=24)
        except Exception as events_err:
            LOG_ADMIN.warning(f'dashboard events_24h: {events_err}')

        embedding_stats = {}
        try:
            embedding_stats = fetch_embedding_coverage_stats()
        except Exception as emb_err:
            LOG_ADMIN.warning(f'dashboard embedding_stats: {emb_err}')

        conn.close()

        return jsonify(
            {
                'status': 'success',
                'stats': stats,
                'charts': {
                    'recommendation_feedback': recommendation_feedback,
                    'feedback_by_preference': feedback_by_preference,
                    'top_contributors': top_contributors,
                    'most_reviewed_shops': most_reviewed_shops,
                    'reviews_trend': reviews_trend,
                    'pipeline_telemetry': pipeline_telemetry,
                    'pill_demand': pill_demand,
                    'embedding_stats': embedding_stats,
                },
                'recent_activity': activities,
                'admin': {
                    'id': admin_user.get('id'),
                    'username': admin_user.get('username'),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_dashboard gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/users', methods=['GET'])
def admin_get_users():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(max(int(request.args.get('per_page', 10)), 1), 100)
        search = (request.args.get('search') or '').strip().lower()
        role_filter = (request.args.get('role') or '').strip().lower()
        status_filter = (request.args.get('status') or '').strip().lower()

        conn = get_connection()
        cursor = conn.cursor()

        where_clauses = []
        params = []

        if search:
            where_clauses.append(
                '(LOWER(u.username) LIKE ? OR LOWER(u.email) LIKE ? '
                "OR LOWER(COALESCE(p.full_name, '')) LIKE ?)"
            )
            like = f'%{search}%'
            params.extend([like, like, like])

        if role_filter == 'admin':
            where_clauses.append(sql_user_flag_true('u.is_admin'))
        elif role_filter == 'user':
            where_clauses.append(sql_user_flag_false('u.is_admin'))

        if status_filter == 'active':
            where_clauses.append(sql_user_flag_true('u.is_active'))
        elif status_filter == 'inactive':
            where_clauses.append(sql_user_flag_false('u.is_active'))

        where_sql = f'WHERE {" AND ".join(where_clauses)}' if where_clauses else ''

        count_row = cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM users u
            LEFT JOIN user_profiles p ON p.user_id = u.id
            {where_sql}
            """,
            params,
        ).fetchone()
        total = count_row[0] if count_row else 0

        rows = paginate_query(
            cursor,
            f"""
            SELECT u.id, u.email, u.username, u.is_admin, u.is_active, u.created_at, u.updated_at,
                   p.full_name, p.bio, p.phone
            FROM users u
            LEFT JOIN user_profiles p ON p.user_id = u.id
            {where_sql}
            ORDER BY u.created_at DESC
            """,
            params,
            page,
            per_page,
        )
        row_dicts = [dict_from_row(cursor, row) for row in rows]

        users = []
        for rd in row_dicts:
            review_count = cursor.execute(
                'SELECT COUNT(*) FROM reviews WHERE user_id = ?', (rd['id'],)
            ).fetchone()[0]
            favorite_count = cursor.execute(
                'SELECT COUNT(*) FROM favorites WHERE user_id = ?', (rd['id'],)
            ).fetchone()[0]
            want_count = cursor.execute(
                'SELECT COUNT(*) FROM want_to_visit WHERE user_id = ?', (rd['id'],)
            ).fetchone()[0]
            users.append(
                {
                    'id': rd['id'],
                    'email': rd['email'],
                    'username': rd['username'],
                    'is_admin': bool(rd['is_admin']),
                    'is_active': bool(rd['is_active']),
                    'created_at': rd['created_at'],
                    'updated_at': rd['updated_at'],
                    'full_name': rd['full_name'],
                    'bio': rd['bio'],
                    'phone': rd['phone'],
                    'review_count': review_count,
                    'favorite_count': favorite_count,
                    'want_to_visit_count': want_count,
                }
            )

        conn.close()

        return jsonify(
            {
                'status': 'success',
                'items': users,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': max((total + per_page - 1) // per_page, 1),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_users gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/users/<int:user_id>', methods=['PUT'])
def admin_update_user(user_id):
    admin_user, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}

        conn = get_connection()
        cursor = conn.cursor()

        existing = cursor.execute('SELECT id FROM users WHERE id = ?', (user_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'status': 'error', 'message': 'User not found'}), 404

        new_username = (data.get('username') or '').strip()
        if new_username:
            cursor.execute(
                'UPDATE users SET username = ?, updated_at = ? WHERE id = ?',
                (
                    new_username,
                    datetime.utcnow().isoformat(),
                    user_id,
                ),
            )

        if 'is_admin' in data:
            if user_id == admin_user.get('id') and not data.get('is_admin'):
                conn.close()
                return jsonify(
                    {
                        'status': 'error',
                        'message': 'Anda tidak dapat mencabut role admin dari akun sendiri.',
                    }
                ), 400
            cursor.execute(
                'UPDATE users SET is_admin = ?, updated_at = ? WHERE id = ?',
                (
                    bool(data.get('is_admin')),
                    datetime.utcnow().isoformat(),
                    user_id,
                ),
            )

        if 'is_active' in data:
            if user_id == admin_user.get('id') and not data.get('is_active'):
                conn.close()
                return jsonify(
                    {'status': 'error', 'message': 'Anda tidak dapat menonaktifkan akun sendiri.'}
                ), 400
            cursor.execute(
                'UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?',
                (
                    bool(data.get('is_active')),
                    datetime.utcnow().isoformat(),
                    user_id,
                ),
            )

        new_password = (data.get('password') or '').strip()
        if new_password:
            if len(new_password) < 6:
                conn.close()
                return jsonify({'status': 'error', 'message': 'Password minimal 6 karakter.'}), 400
            cursor.execute(
                'UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?',
                (hash_password(new_password), datetime.utcnow().isoformat(), user_id),
            )
            if user_id != admin_user.get('id'):
                cursor.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))

        conn.commit()
        conn.close()

        update_user_profile(
            user_id=user_id,
            full_name=data.get('full_name'),
            bio=data.get('bio'),
            avatar_url=data.get('avatar_url'),
            phone=data.get('phone'),
        )
        return jsonify({'status': 'success', 'message': 'User updated successfully'}), 200
    except Exception as e:
        LOG_API.exception('admin_update_user gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/users', methods=['POST'])
def admin_create_user():
    from features.auth import hash_password as _hash_password

    admin_user, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}
        email = (data.get('email') or '').strip().lower()
        username = (data.get('username') or '').strip()
        password = (data.get('password') or '').strip()
        full_name = (data.get('full_name') or '').strip()
        is_admin_flag = bool(data.get('is_admin', False))

        if not email or not username or not password:
            return jsonify(
                {'status': 'error', 'message': 'Email, username, dan password wajib diisi.'}
            ), 400
        if len(password) < 6:
            return jsonify({'status': 'error', 'message': 'Password minimal 6 karakter.'}), 400

        conn = get_connection()
        cursor = conn.cursor()

        if cursor.execute('SELECT id FROM users WHERE email = ?', (email,)).fetchone():
            conn.close()
            return jsonify({'status': 'error', 'message': 'Email sudah terdaftar.'}), 400
        if cursor.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone():
            conn.close()
            return jsonify({'status': 'error', 'message': 'Username sudah digunakan.'}), 400

        pwd_hash = _hash_password(password)
        cursor.execute(
            'INSERT INTO users (email, username, password_hash, is_admin, is_active, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
            (
                email,
                username,
                pwd_hash,
                is_admin_flag,
                True,
                datetime.utcnow().isoformat(),
                datetime.utcnow().isoformat(),
            ),
        )
        user_id = cursor.lastrowid
        cursor.execute(
            'INSERT INTO user_profiles (user_id, full_name) VALUES (?, ?)',
            (user_id, full_name or username),
        )
        conn.commit()
        conn.close()

        return jsonify(
            {'status': 'success', 'message': 'User berhasil dibuat.', 'id': user_id}
        ), 201
    except Exception as e:
        LOG_API.exception('admin_create_user gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/users/<int:user_id>', methods=['DELETE'])
def admin_delete_user(user_id):
    admin_user, error_response = require_admin()
    if error_response:
        return error_response

    try:
        if user_id == admin_user.get('id'):
            return jsonify(
                {'status': 'error', 'message': 'Anda tidak dapat menghapus akun admin sendiri.'}
            ), 400

        has_snapshot_columns = ensure_review_report_snapshot_columns()
        conn = get_connection()
        cursor = conn.cursor()

        existing = cursor.execute('SELECT id FROM users WHERE id = ?', (user_id,)).fetchone()
        if not existing:
            conn.close()
            return jsonify({'status': 'error', 'message': 'User tidak ditemukan.'}), 404

        user_reviews = cursor.execute(
            'SELECT id, place_id FROM reviews WHERE user_id = ?', (user_id,)
        ).fetchall()
        user_review_ids = [row[0] for row in user_reviews or []]
        touched_place_ids = sorted({row[1] for row in user_reviews or [] if row[1]})

        cursor.execute('DELETE FROM sessions WHERE user_id = ?', (user_id,))
        cursor.execute(
            'UPDATE reviews SET liked_by = array_remove(liked_by, ?::bigint) WHERE ? = ANY(liked_by)',
            (user_id, user_id),
        )
        cursor.execute('DELETE FROM favorites WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM want_to_visit WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM review_reports WHERE reported_by_user_id = ?', (user_id,))
        _close_reports_for_deleted_reviews(
            cursor,
            user_review_ids,
            'Akun penulis dihapus.',
            with_snapshot=has_snapshot_columns,
        )
        cursor.execute('DELETE FROM reviews WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM user_profiles WHERE user_id = ?', (user_id,))
        cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
        conn.commit()
        conn.close()

        # Teks ulasan user ini tidak boleh lagi ikut menentukan peringkat BM25 toko.
        refresh_shop_search_documents_safely(touched_place_ids)
        return jsonify({'status': 'success', 'message': 'User berhasil dihapus.'}), 200
    except Exception as e:
        LOG_API.exception('admin_delete_user gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/shops', methods=['GET'])
def admin_get_shops():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(max(int(request.args.get('per_page', 10)), 1), 100)
        search = (request.args.get('search') or '').strip().lower()
        pros_cons_filter = (request.args.get('pros_cons') or '').strip().lower()

        conn = get_connection()
        cursor = conn.cursor()

        where_parts = []
        params = []
        if search:
            where_parts.append('(LOWER(c.name) LIKE ? OR LOWER(c.address) LIKE ?)')
            like = f'%{search}%'
            params.extend([like, like])
        if pros_cons_filter == 'missing':
            where_parts.append('EXISTS (SELECT 1 FROM reviews r WHERE r.place_id = c.place_id)')
            where_parts.append(
                'NOT EXISTS (SELECT 1 FROM shop_pros_cons p WHERE p.place_id = c.place_id)'
            )
        where_sql = f'WHERE {" AND ".join(where_parts)}' if where_parts else ''

        total = cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM coffee_shops c
            {where_sql}
            """,
            params,
        ).fetchone()[0]

        rows = paginate_query(
            cursor,
            f"""
            SELECT *
            FROM coffee_shops c
            {where_sql}
            ORDER BY c.name ASC
            """,
            params,
            page,
            per_page,
        )

        place_ids = []
        row_dicts = []
        for row in rows:
            rd = dict_from_row(cursor, row)
            place_ids.append(rd['place_id'])
            row_dicts.append(rd)
        pros_cons_stats = fetch_pros_cons_stats_batch(cursor, place_ids)

        items = [
            shop_row_to_admin_list_item(rd, pros_cons_stats.get(rd['place_id'], {}))
            for rd in row_dicts
        ]

        conn.close()

        return jsonify(
            {
                'status': 'success',
                'items': items,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': max((total + per_page - 1) // per_page, 1),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_shops gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/shops/<place_id>/pros-cons/refresh', methods=['POST'])
def admin_refresh_shop_pros_cons(place_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    place_id = str(place_id or '').strip()
    if not place_id:
        return jsonify({'status': 'error', 'message': 'place_id wajib'}), 400

    try:
        conn = get_connection()
        cursor = conn.cursor()
        shop_row = cursor.execute(
            'SELECT name FROM coffee_shops WHERE place_id = ?',
            (place_id,),
        ).fetchone()
        conn.close()
        if not shop_row:
            return jsonify({'status': 'error', 'message': 'Coffee shop tidak ditemukan'}), 404

        shop_name = shop_row[0]
        result = refresh_pros_cons(place_id, shop_name, force=True)

        if result.get('reason') == 'llm_unavailable':
            return jsonify(
                {
                    'status': 'error',
                    'message': result.get('message') or 'LLM tidak tersedia',
                    'result': result,
                }
            ), 503

        if result.get('skipped'):
            return jsonify(
                {
                    'status': 'skipped',
                    'message': result.get('message') or 'Refresh dilewati',
                    'result': result,
                }
            ), 200

        if result.get('ok'):
            return jsonify(
                {
                    'status': 'success',
                    'message': result.get('message') or 'Berhasil',
                    'result': result,
                }
            ), 200

        return jsonify(
            {
                'status': 'error',
                'message': result.get('message') or 'Gagal memperbarui pros & cons',
                'result': result,
            }
        ), 500
    except Exception as e:
        LOG_API.exception('admin_refresh_shop_pros_cons gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/facilities/<place_id>', methods=['GET'])
def admin_get_facility_entry(place_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        conn = get_connection()
        cursor = conn.cursor()
        shop_row = cursor.execute(
            'SELECT name FROM coffee_shops WHERE place_id = ?', (place_id,)
        ).fetchone()
        conn.close()

        shop_name = shop_row[0] if shop_row else ''
        entry = load_facility_entry(place_id) or default_facilities_entry(place_id, shop_name)
        if shop_name and not entry.get('name'):
            entry['name'] = shop_name

        return jsonify({'status': 'success', 'item': entry}), 200
    except Exception as e:
        LOG_API.exception('admin_get_facility_entry gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/facilities/<place_id>', methods=['PUT'])
def admin_update_facility_entry(place_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}
        entry = data.get('item')
        if not isinstance(entry, dict):
            return jsonify({'status': 'error', 'message': 'item harus berupa object JSON'}), 400

        entry['place_id'] = place_id
        entry.setdefault('name', '')
        facilities = entry.get('facilities')
        if not isinstance(facilities, dict):
            return jsonify(
                {'status': 'error', 'message': 'facilities harus berupa object JSON'}
            ), 400

        facilities.setdefault('meta', {})
        if not isinstance(facilities['meta'], dict):
            facilities['meta'] = {}
        facilities['meta']['last_updated'] = datetime.utcnow().strftime('%Y-%m-%d')
        facilities['meta'].setdefault('source', 'admin_editor')

        save_facilities_entry(place_id, entry)

        return jsonify(
            {'status': 'success', 'message': 'Facilities berhasil diperbarui di database'}
        ), 200
    except Exception as e:
        LOG_API.exception('admin_update_facility_entry gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/shops', methods=['POST'])
def admin_create_shop():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}
        name = (data.get('name') or '').strip()
        address = (data.get('address') or '').strip()
        if not name or not address:
            return jsonify({'status': 'error', 'message': 'Name and address are required'}), 400

        place_id = (data.get('place_id') or '').strip()
        if not place_id:
            slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
            place_id = f'admin-{slug or "coffee-shop"}-{int(time.time())}'

        conn = get_connection()
        cursor = conn.cursor()

        exists = cursor.execute(
            'SELECT 1 FROM coffee_shops WHERE place_id = ?', (place_id,)
        ).fetchone()
        if exists:
            conn.close()
            return jsonify({'status': 'error', 'message': 'place_id already exists'}), 400

        now = datetime.utcnow().isoformat()
        fields = normalize_shop_write_payload({**data, 'name': name, 'address': address})
        cursor.execute(
            """
            INSERT INTO coffee_shops (
                place_id, name, address, rating, total_reviews, created_at, updated_at,
                map_embed_url, latitude, longitude, opening_hours_display,
                phone, website, google_maps_url, price_level, business_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
            (
                place_id,
                fields['name'],
                fields['address'],
                fields['rating'],
                fields['total_reviews'],
                now,
                now,
                fields['map_embed_url'],
                fields['latitude'],
                fields['longitude'],
                fields['opening_hours_display'],
                fields['phone'],
                fields['website'],
                fields['google_maps_url'],
                fields['price_level'],
                fields['business_status'],
            ),
        )

        conn.commit()
        conn.close()

        invalidate_catalog_cache()
        return jsonify({'status': 'success', 'message': 'Coffee shop created successfully'}), 201
    except Exception as e:
        LOG_API.exception('admin_create_shop gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/shops/<place_id>', methods=['PUT'])
def admin_update_shop(place_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}
        conn = get_connection()
        cursor = conn.cursor()

        existing = cursor.execute(
            'SELECT id FROM coffee_shops WHERE place_id = ?', (place_id,)
        ).fetchone()
        if not existing:
            conn.close()
            return jsonify({'status': 'error', 'message': 'Coffee shop not found'}), 404

        fields = normalize_shop_write_payload(data)
        cursor.execute(
            """
            UPDATE coffee_shops
            SET name = ?, address = ?, rating = ?, total_reviews = ?, map_embed_url = ?,
                latitude = ?, longitude = ?, opening_hours_display = ?,
                phone = ?, website = ?, google_maps_url = ?,
                price_level = ?, business_status = ?, updated_at = ?
            WHERE place_id = ?
        """,
            (
                fields['name'],
                fields['address'],
                fields['rating'],
                fields['total_reviews'],
                fields['map_embed_url'],
                fields['latitude'],
                fields['longitude'],
                fields['opening_hours_display'],
                fields['phone'],
                fields['website'],
                fields['google_maps_url'],
                fields['price_level'],
                fields['business_status'],
                datetime.utcnow().isoformat(),
                place_id,
            ),
        )

        conn.commit()
        conn.close()
        invalidate_catalog_cache()
        return jsonify({'status': 'success', 'message': 'Coffee shop updated successfully'}), 200
    except Exception as e:
        LOG_API.exception('admin_update_shop gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/shops/<place_id>', methods=['DELETE'])
def admin_delete_shop(place_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        conn = get_connection()
        cursor = conn.cursor()

        review_rows = cursor.execute(
            'SELECT id FROM reviews WHERE place_id = ?', (place_id,)
        ).fetchall()
        review_ids = [row[0] for row in review_rows]
        if review_ids:
            placeholders = ','.join('?' * len(review_ids))
            cursor.execute(
                f'DELETE FROM review_reports WHERE review_id IN ({placeholders})', review_ids
            )
            cursor.execute(f'DELETE FROM reviews WHERE id IN ({placeholders})', review_ids)

        cursor.execute('DELETE FROM favorites WHERE place_id = ?', (place_id,))
        cursor.execute('DELETE FROM want_to_visit WHERE place_id = ?', (place_id,))
        cursor.execute('DELETE FROM coffee_shops WHERE place_id = ?', (place_id,))

        conn.commit()
        conn.close()
        invalidate_catalog_cache()
        return jsonify({'status': 'success', 'message': 'Coffee shop deleted successfully'}), 200
    except Exception as e:
        LOG_API.exception('admin_delete_shop gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/reviews', methods=['GET'])
def admin_get_reviews():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(max(int(request.args.get('per_page', 10)), 1), 100)
        search = (request.args.get('search') or '').strip().lower()
        place_id = (request.args.get('place_id') or '').strip()

        conn = get_connection()
        cursor = conn.cursor()

        where_clauses = []
        params = []
        if search:
            where_clauses.append(
                "(LOWER(COALESCE(r.review_text, '')) LIKE ? "
                "OR LOWER(COALESCE(u.username, '')) LIKE ? "
                "OR LOWER(COALESCE(r.author_display_name, '')) LIKE ? "
                "OR LOWER(COALESCE(c.name, '')) LIKE ?)"
            )
            like = f'%{search}%'
            params.extend([like, like, like, like])

        if place_id:
            where_clauses.append('r.place_id = ?')
            params.append(place_id)

        where_sql = f'WHERE {" AND ".join(where_clauses)}' if where_clauses else ''

        total = cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM reviews r
            LEFT JOIN users u ON u.id = r.user_id
            LEFT JOIN coffee_shops c ON c.place_id = r.place_id
            {where_sql}
            """,
            params,
        ).fetchone()[0]

        rows = paginate_query(
            cursor,
            f"""
            SELECT r.id, r.place_id, r.rating, r.review_text, r.created_at,
                   r.review_source, r.author_display_name,
                   u.username, p.full_name, c.name AS shop_name
            FROM reviews r
            LEFT JOIN users u ON u.id = r.user_id
            LEFT JOIN user_profiles p ON p.user_id = u.id
            LEFT JOIN coffee_shops c ON c.place_id = r.place_id
            {where_sql}
            ORDER BY r.created_at DESC
            """,
            params,
            page,
            per_page,
        )
        row_dicts = [dict_from_row(cursor, row) for row in rows]

        items = []
        for rd in row_dicts:
            like_count = cursor.execute(
                'SELECT COALESCE(cardinality(liked_by), 0) FROM reviews WHERE id = ?', (rd['id'],)
            ).fetchone()[0]
            author = _review_author_display(rd)
            items.append(
                {
                    'id': rd['id'],
                    'place_id': rd['place_id'],
                    'shop_name': rd['shop_name'],
                    'username': author,
                    'author_display_name': (rd.get('author_display_name') or '').strip() or None,
                    'review_source': rd.get('review_source') or 'cofind',
                    'rating': rd['rating'],
                    'text': rd['review_text'],
                    'created_at': rd['created_at'],
                    'photo_count': 0,
                    'like_count': like_count,
                }
            )

        conn.close()

        return jsonify(
            {
                'status': 'success',
                'items': items,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': max((total + per_page - 1) // per_page, 1),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_reviews gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/review-reports', methods=['GET'])
def admin_get_review_reports():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        page = max(int(request.args.get('page', 1)), 1)
        per_page = min(max(int(request.args.get('per_page', 10)), 1), 100)
        search = (request.args.get('search') or '').strip().lower()
        status_filter = (request.args.get('status') or '').strip().lower()

        # Ulasan yang sudah dihapus tetap terbaca lewat cuplikan di laporan (migrasi 007).
        if ensure_review_report_snapshot_columns():
            text_sql = 'COALESCE(r.review_text, rr.review_text_snapshot)'
            rating_sql = 'COALESCE(r.rating, rr.review_rating_snapshot)'
            place_sql = 'COALESCE(r.place_id, rr.review_place_id_snapshot)'
        else:
            text_sql, rating_sql, place_sql = 'r.review_text', 'r.rating', 'r.place_id'

        conn = get_connection()
        cursor = conn.cursor()

        where_clauses = []
        params = []

        if search:
            where_clauses.append(
                "(LOWER(COALESCE(rr.report_reason, '')) LIKE ? "
                "OR LOWER(COALESCE(rr.report_text, '')) LIKE ? "
                "OR LOWER(COALESCE(u.username, '')) LIKE ? "
                "OR LOWER(COALESCE(c.name, '')) LIKE ?)"
            )
            like = f'%{search}%'
            params.extend([like, like, like, like])

        if status_filter:
            where_clauses.append("LOWER(COALESCE(rr.status, 'pending')) = ?")
            params.append(status_filter)

        where_sql = f'WHERE {" AND ".join(where_clauses)}' if where_clauses else ''

        total = cursor.execute(
            f"""
            SELECT COUNT(*)
            FROM review_reports rr
            LEFT JOIN reviews r ON r.id = rr.review_id
            LEFT JOIN users u ON u.id = rr.reported_by_user_id
            LEFT JOIN coffee_shops c ON c.place_id = {place_sql}
            {where_sql}
            """,
            params,
        ).fetchone()[0]

        rows = paginate_query(
            cursor,
            f"""
            SELECT rr.id, rr.review_id, rr.report_reason, rr.report_text, rr.reported_by_user_id,
                   COALESCE(rr.status, 'pending') AS status, rr.admin_notes, rr.created_at, rr.resolved_at,
                   u.username AS reported_by_username,
                   {text_sql} AS review_text, {rating_sql} AS rating, {place_sql} AS place_id,
                   (r.id IS NULL) AS review_deleted,
                   c.name AS shop_name
            FROM review_reports rr
            LEFT JOIN reviews r ON r.id = rr.review_id
            LEFT JOIN users u ON u.id = rr.reported_by_user_id
            LEFT JOIN coffee_shops c ON c.place_id = {place_sql}
            {where_sql}
            ORDER BY rr.created_at DESC
            """,
            params,
            page,
            per_page,
        )

        items = [dict_from_row(cursor, row) for row in rows]
        conn.close()

        return jsonify(
            {
                'status': 'success',
                'items': items,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'total_pages': max((total + per_page - 1) // per_page, 1),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_review_reports gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/review-reports/<int:report_id>', methods=['PUT'])
def admin_update_review_report(report_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        data = request.get_json() or {}
        status = (data.get('status') or 'pending').strip()
        admin_notes = (data.get('admin_notes') or '').strip()

        conn = get_connection()
        cursor = conn.cursor()

        existing = cursor.execute(
            'SELECT id FROM review_reports WHERE id = ?', (report_id,)
        ).fetchone()
        if not existing:
            conn.close()
            return jsonify({'status': 'error', 'message': 'Review report not found'}), 404

        resolved_at = (
            datetime.utcnow().isoformat()
            if status in ['resolved', 'dismissed', 'reviewed']
            else None
        )
        cursor.execute(
            """
            UPDATE review_reports
            SET status = ?, admin_notes = ?, resolved_at = ?
            WHERE id = ?
        """,
            (status, admin_notes or None, resolved_at, report_id),
        )
        conn.commit()
        conn.close()

        return jsonify({'status': 'success', 'message': 'Review report berhasil diperbarui'}), 200
    except Exception as e:
        LOG_API.exception('admin_update_review_report gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/reviews/<int:review_id>', methods=['DELETE'])
def admin_delete_review(review_id):
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        has_snapshot_columns = ensure_review_report_snapshot_columns()
        conn = get_connection()
        cursor = conn.cursor()

        place_row = cursor.execute(
            'SELECT place_id FROM reviews WHERE id = ?', (review_id,)
        ).fetchone()
        place_id = place_row[0] if place_row else None

        _close_reports_for_deleted_reviews(
            cursor,
            [review_id],
            'Review dihapus admin.',
            with_snapshot=has_snapshot_columns,
        )
        cursor.execute('DELETE FROM reviews WHERE id = ?', (review_id,))

        conn.commit()
        conn.close()

        # Teks ulasan yang dihapus tidak boleh lagi ikut menentukan peringkat BM25 toko.
        refresh_shop_search_documents_safely([place_id])
        return jsonify({'status': 'success', 'message': 'Review deleted successfully'}), 200
    except Exception as e:
        LOG_API.exception('admin_delete_review gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/embedding-stats', methods=['GET'])
def admin_get_embedding_stats():
    _, error_response = require_admin()
    if error_response:
        return error_response
    try:
        return jsonify(
            {
                'status': 'success',
                'embedding_stats': fetch_embedding_coverage_stats(),
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_embedding_stats gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/cache-health', methods=['GET'])
def admin_get_cache_health():
    _, error_response = require_admin()
    if error_response:
        return error_response
    try:
        redis_ok = False
        try:
            redis_ok = ping_redis()
        except Exception as redis_err:
            LOG_ADMIN.warning(f'cache-health redis: {redis_err}')
        return jsonify(
            {
                'status': 'success',
                'cache_health': {
                    'redis_ok': redis_ok,
                    'semantic_embeddings': semantic_embedding_cache_stats(),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_cache_health gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/api/admin/settings', methods=['GET'])
def admin_get_settings_summary():
    _, error_response = require_admin()
    if error_response:
        return error_response

    try:
        return jsonify(
            {
                'status': 'success',
                'settings': {
                    'llm_available': llm_is_available(),
                    'llm_model': GEMINI_MODEL,
                    'api_base_note': 'Frontend memakai VITE_API_BASE untuk mengakses Flask API',
                    'pipeline_config': full_pipeline_config(),
                },
            }
        ), 200
    except Exception as e:
        LOG_API.exception('admin_get_settings_summary gagal')
        return jsonify({'status': 'error', 'message': str(e)}), 500
