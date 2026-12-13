"""
Review Management Utilities
CRUD operations for coffee shop reviews
"""

from datetime import datetime, timezone

from core.db import dict_from_row
from core.log import get_logger
from features.auth import get_db_connection
from preprocessing.review_text import (
    compute_review_text_normalized,
)
from retrieval.embedding_store import (
    delete_review_embedding,
    schedule_review_embedding_after_write,
)

logger = get_logger('reviews')


def _validate_rating(r, allow_none=False):
    if allow_none and r is None:
        return True
    try:
        return r is not None and 1 <= float(r) <= 5
    except (TypeError, ValueError):
        return False


def upsert_user_review(user_id, place_id, rating, text=None):
    """
    Rating + ulasan satu kesatuan: satu baris reviews (sumber cofind) per pengguna per toko.

    - rating (bintang 1-5) WAJIB.
    - text opsional: None = pertahankan teks lama; '' = hanya rating (tanpa ulasan).
    Return {'success', 'review': {...}, 'created': bool}.
    """
    conn = None
    try:
        if not _validate_rating(rating):
            return {'success': False, 'error': 'Rating wajib diisi (1-5)'}
        rating = int(round(float(rating)))
        trimmed_pid = (place_id or '').strip()
        if not trimmed_pid:
            return {'success': False, 'error': 'place_id required'}

        conn = get_db_connection()
        cursor = conn.cursor()
        shop = cursor.execute(
            'SELECT id, place_id FROM coffee_shops WHERE place_id = ? OR TRIM(place_id) = ?',
            (trimmed_pid, trimmed_pid),
        ).fetchone()
        if not shop:
            return {'success': False, 'error': 'Coffee shop not found'}
        shop_id, canonical_pid = shop[0], shop[1]

        now = datetime.now(timezone.utc).isoformat()
        existing = cursor.execute(
            """
            SELECT id, review_text FROM reviews
            WHERE user_id = ? AND place_id = ? AND review_source = 'cofind'
            """,
            (user_id, canonical_pid),
        ).fetchone()

        if existing:
            review_id = existing[0]
            new_text = (existing[1] or '') if text is None else (text or '')
            sets = ['rating = ?', 'review_text = ?', 'review_text_normalized = ?', 'updated_at = ?']
            params = [rating, new_text, compute_review_text_normalized(new_text), now]
            params.append(review_id)
            cursor.execute(f'UPDATE reviews SET {", ".join(sets)} WHERE id = ?', params)
            created = False
        else:
            new_text = text or ''
            cols = [
                'user_id',
                'shop_id',
                'place_id',
                'rating',
                'review_text',
                'review_text_normalized',
                'created_at',
                'updated_at',
                'review_source',
                'ingested_at',
            ]
            params = [
                user_id,
                shop_id,
                canonical_pid,
                rating,
                new_text,
                compute_review_text_normalized(new_text),
                now,
                now,
                'cofind',
                now,
            ]
            cursor.execute(
                f'INSERT INTO reviews ({", ".join(cols)}) VALUES ({", ".join("?" * len(cols))})',
                params,
            )
            review_id = cursor.lastrowid
            created = True
        conn.commit()
        row = cursor.execute(
            'SELECT id, user_id, shop_id, place_id, rating, review_text, created_at, updated_at '
            'FROM reviews WHERE id = ?',
            (review_id,),
        ).fetchone()
        conn.close()
        conn = None

        if (new_text or '').strip():
            schedule_review_embedding_after_write(review_id, new_text)
        else:
            delete_review_embedding(review_id)

        return {
            'success': True,
            'created': created,
            'review': {
                'id': row[0],
                'user_id': row[1],
                'shop_id': row[2],
                'place_id': row[3],
                'rating': row[4],
                'text': row[5],
                'created_at': row[6],
                'updated_at': row[7],
            },
        }
    except Exception as e:
        if conn:
            try:
                conn.rollback()
            except Exception:
                pass
        return {'success': False, 'error': str(e)}
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def create_review(user_id, place_id, rating, text=''):
    """Kirim rating (wajib) + ulasan (opsional); memperbarui entri lama bila sudah ada."""
    return upsert_user_review(user_id, place_id, rating, text=text if text is not None else '')


def get_review(review_id):
    """Get a single review."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        review = cursor.execute(
            'SELECT id, user_id, shop_id, place_id, rating, review_text, created_at, updated_at FROM reviews WHERE id = ?',
            (review_id,),
        ).fetchone()
        if not review:
            conn.close()
            return {'success': False, 'error': 'Review not found'}
        conn.close()
        return {
            'success': True,
            'review': {
                'id': review[0],
                'user_id': review[1],
                'shop_id': review[2],
                'place_id': review[3],
                'rating': review[4],
                'text': review[5],
                'created_at': review[6],
                'updated_at': review[7],
            },
        }
    except Exception as e:
        return {'success': False, 'error': str(e)}


REVIEW_SOURCE_COFIND = 'cofind'
REVIEW_SOURCE_GOOGLE_PLACES = 'google_places'
# Semua sumber ini ikut pipeline rekomendasi (keyword, semantic, LLM, pros/cons).
PIPELINE_REVIEW_SOURCES = (REVIEW_SOURCE_COFIND, REVIEW_SOURCE_GOOGLE_PLACES)

_REVIEW_SELECT_SQL = """
    SELECT r.id, r.user_id, r.shop_id, r.place_id, r.rating, r.review_text,
           r.review_text_normalized,
           r.created_at, r.updated_at, r.review_source, r.author_display_name,
           r.relative_time,
           COALESCE(u.username, r.author_display_name) AS display_name
    FROM reviews r
    LEFT JOIN users u ON r.user_id = u.id
"""


def _pipeline_review_source_sql(alias: str = 'r') -> str:
    """Predicate SQL: ulasan yang boleh masuk corpus pipeline rekomendasi."""
    allowed = "', '".join(PIPELINE_REVIEW_SOURCES)
    return f"COALESCE({alias}.review_source, '{REVIEW_SOURCE_COFIND}') IN ('{allowed}')"


def _cofind_community_review_source_sql(alias: str = 'r') -> str:
    """Predicate SQL: hanya ulasan komunitas Cofind (stat user, edit/hapus, aside)."""
    return f"COALESCE({alias}.review_source, '{REVIEW_SOURCE_COFIND}') = '{REVIEW_SOURCE_COFIND}'"


def _has_review_text_sql(alias: str = 'r') -> str:
    """
    Predicate SQL: entri Cofind yang hanya memberi rating (tanpa teks) bukan ulasan,
    jadi tidak tampil di daftar ulasan dan tidak masuk corpus teks pipeline.
    Ulasan sumber lain (Google Places) tidak terpengaruh.
    """
    return (
        f"(COALESCE({alias}.review_source, '{REVIEW_SOURCE_COFIND}') <> '{REVIEW_SOURCE_COFIND}' "
        f"OR COALESCE(TRIM({alias}.review_text), '') <> '')"
    )


def _review_input_timestamp_sql(alias: str = 'r') -> str:
    """Timestamp masuk DB (bukan publish Google) untuk urutan 'terbaru'."""
    return f'COALESCE({alias}.ingested_at, {alias}.created_at)'


def _numeric_rating_to_vote_key(rating):
    """Map rating bintang 1–5 ke kunci badge yang sama dengan vote shop (love/like/…)."""
    try:
        n = int(rating)
    except (TypeError, ValueError):
        return None
    if n >= 5:
        return 'love'
    if n >= 4:
        return 'like'
    if n >= 3:
        return 'ok'
    if n >= 2:
        return 'dislike'
    if n >= 1:
        return 'hate'
    return None


def _author_display_review_counts(cursor, author_names):
    names = [str(n).strip() for n in (author_names or []) if str(n).strip()]
    if not names:
        return {}
    placeholders = ','.join('?' * len(names))
    rows = cursor.execute(
        f"""
        SELECT author_display_name, COUNT(*)
        FROM reviews
        WHERE review_source = 'google_places'
          AND author_display_name IN ({placeholders})
        GROUP BY author_display_name
        """,
        names,
    ).fetchall()
    return {row[0]: int(row[1]) for row in rows}


def _review_row_to_api_dict(
    review,
    *,
    display_name=None,
    user_total_reviews=0,
    like_count=0,
    user_has_liked=False,
):
    row = review if isinstance(review, dict) else {}
    if not row and review is not None and not isinstance(review, dict):
        (
            review_id,
            uid,
            shop_id,
            place_id,
            rating,
            text,
            created_at,
            updated_at,
            review_source,
            author_name,
            relative_time,
            name,
        ) = (list(review) + [None] * 12)[:12]
        row = {
            'id': review_id,
            'user_id': uid,
            'shop_id': shop_id,
            'place_id': place_id,
            'rating': rating,
            'review_text': text,
            'created_at': created_at,
            'updated_at': updated_at,
            'review_source': review_source or 'cofind',
            'author_display_name': author_name,
            'relative_time': relative_time,
            'display_name': name,
        }

    review_id = row.get('id')
    uid = row.get('user_id')
    shop_id = row.get('shop_id')
    place_id = row.get('place_id')
    rating = row.get('rating')
    text = row.get('review_text') or row.get('text')
    text_normalized = str(row.get('review_text_normalized') or '').strip()
    created_at = row.get('created_at')
    updated_at = row.get('updated_at')
    review_source = row.get('review_source') or 'cofind'
    relative_time = row.get('relative_time')
    author_display = str(row.get('author_display_name') or '').strip()
    name = str(
        display_name
        or row.get('display_name')
        or row.get('username')
        or row.get('full_name')
        or author_display
        or ''
    ).strip()
    if not name and review_source == 'google_places':
        name = author_display
    name = name or 'Anonim'
    rating_vote_key = _numeric_rating_to_vote_key(rating)
    return {
        'id': review_id,
        'user_id': uid,
        'shop_id': shop_id,
        'place_id': place_id,
        'rating': rating,
        'text': text or '',
        'text_normalized': text_normalized or None,
        'review_text_normalized': text_normalized or None,
        'created_at': created_at,
        'updated_at': updated_at,
        'review_source': review_source,
        'author_display_name': author_display or None,
        'relative_time': relative_time,
        'username': name,
        'full_name': name,
        'profiles': {
            'full_name': name,
            'username': name,
            'avatar_url': None,
        },
        'rating_vote_key': rating_vote_key,
        'user_total_reviews': user_total_reviews,
        'like_count': like_count,
        'user_has_liked': user_has_liked,
    }


def _row_dict_from_columns(columns, row):
    cols = columns or []
    if isinstance(row, dict):
        return row
    return {cols[i]: row[i] for i in range(min(len(cols), len(row)))}


def normalize_reviews_for_api(reviews):
    """Pastikan field tampilan (nama penulis) konsisten untuk frontend ReviewCard."""
    normalized = []
    for raw in reviews or []:
        item = dict(raw) if isinstance(raw, dict) else {}
        source = str(item.get('review_source') or '').strip() or 'cofind'
        author = str(item.get('author_display_name') or '').strip()
        uid = item.get('user_id')

        if source == 'google_places' or (uid is None and author):
            source = 'google_places'
            name = (
                author
                or str(item.get('username') or item.get('full_name') or '').strip()
                or 'Anonim'
            )
            item['review_source'] = source
            item['author_display_name'] = author or name
            item['username'] = name
            item['full_name'] = name
            item['profiles'] = {
                'full_name': name,
                'username': name,
                'avatar_url': (item.get('profiles') or {}).get('avatar_url'),
            }
        normalized.append(item)
    return normalized


def get_reviews_for_shop(place_id, limit=50, current_user_id=None):
    """Get reviews for a coffee shop. Optionally include like_count and user_has_liked when current_user_id is set.
    limit=None: ambil semua baris (tanpa LIMIT), untuk pipeline rekomendasi / analisis LLM menyeluruh."""
    try:
        trimmed_place = (place_id or '').strip()
        if not trimmed_place:
            return {'success': True, 'reviews': []}

        conn = get_db_connection()
        cursor = conn.cursor()

        base_sql = (
            _REVIEW_SELECT_SQL
            + f"""
            WHERE {_review_place_id_predicate('r')}
              AND {_has_review_text_sql('r')}
            ORDER BY r.created_at DESC
        """
        )
        reviews = cursor.execute(base_sql, (trimmed_place, trimmed_place)).fetchall()
        review_columns = [d[0] for d in (cursor.description or [])]
        if limit is not None:
            reviews = reviews[: int(limit)]

        user_ids = list({r[1] for r in reviews if r[1]})
        user_total_reviews = {}
        if user_ids:
            placeholders = ','.join('?' * len(user_ids))
            counts = cursor.execute(
                f"""
                SELECT user_id, COUNT(*) FROM reviews
                WHERE user_id IN ({placeholders}) AND COALESCE(review_source, 'cofind') = 'cofind'
                  AND COALESCE(TRIM(review_text), '') <> ''
                GROUP BY user_id
                """,
                user_ids,
            ).fetchall()
            user_total_reviews = {row[0]: row[1] for row in counts}
        review_ids = [r[0] for r in reviews]
        like_counts = {}
        user_liked = {}
        if review_ids:
            placeholders = ','.join('?' * len(review_ids))
            like_rows = cursor.execute(
                f'SELECT id, COALESCE(cardinality(liked_by), 0) FROM reviews WHERE id IN ({placeholders})',
                review_ids,
            ).fetchall()
            like_counts = {row[0]: row[1] for row in like_rows}
            if current_user_id:
                liked_rows = cursor.execute(
                    f'SELECT id FROM reviews WHERE ? = ANY(liked_by) AND id IN ({placeholders})',
                    [current_user_id] + review_ids,
                ).fetchall()
                user_liked = {row[0]: True for row in liked_rows}
        review_list = []
        for review in reviews:
            row_dict = _row_dict_from_columns(review_columns, review)
            review_id = review[0]
            uid = review[1]
            review_list.append(
                _review_row_to_api_dict(
                    row_dict,
                    user_total_reviews=user_total_reviews.get(uid, 0) if uid else 0,
                    like_count=like_counts.get(review_id, 0),
                    user_has_liked=user_liked.get(review_id, False),
                )
            )
        google_authors = [
            item.get('author_display_name')
            for item in review_list
            if item.get('review_source') == 'google_places' and item.get('author_display_name')
        ]
        author_counts = _author_display_review_counts(cursor, google_authors)
        for item in review_list:
            if item.get('review_source') == 'google_places' and item.get('author_display_name'):
                item['user_total_reviews'] = author_counts.get(
                    item['author_display_name'], item.get('user_total_reviews') or 0
                )
        conn.close()

        return {'success': True, 'reviews': normalize_reviews_for_api(review_list)}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_reviews_for_recommendation_batch(place_ids):
    """
    Ambil review lean untuk pipeline rekomendasi (tanpa foto/like).
    Termasuk ulasan Cofind dan Google Places (sama seperti corpus sebelum merge ke satu tabel).
    Return: {'success': True, 'by_place': {place_id: [review_dict, ...]}}
    """
    place_ids = [str(pid).strip() for pid in (place_ids or []) if str(pid).strip()]
    if not place_ids:
        return {'success': True, 'by_place': {}}
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        placeholders = ','.join('?' * len(place_ids))
        source_filter = _pipeline_review_source_sql('r')
        rows = cursor.execute(
            f"""
            {_REVIEW_SELECT_SQL}
            WHERE r.place_id IN ({placeholders})
              AND {source_filter}
              AND {_has_review_text_sql('r')}
            ORDER BY r.created_at DESC
            """,
            place_ids,
        ).fetchall()
        review_columns = [d[0] for d in (cursor.description or [])]
        conn.close()

        by_place = {pid: [] for pid in place_ids}
        for review in rows:
            pid = review[3]
            if pid not in by_place:
                by_place[pid] = []
            row_dict = _row_dict_from_columns(review_columns, review)
            by_place[pid].append(_review_row_to_api_dict(row_dict))
        return {'success': True, 'by_place': by_place}
    except Exception as e:
        return {'success': False, 'error': str(e), 'by_place': {}}


def get_latest_reviews(limit=10):
    """
    Aside Latest Reviews: ulasan komunitas (review_source cofind), urut waktu masuk DB.

    INSERT langsung ke tabel reviews: pakai DEFAULT review_source / ingested_at, atau isi
    ingested_at = NOW() agar muncul di atas sesuai tanggal input.
    Ulasan Google Places tidak ditampilkan di aside.
    """
    try:
        limit = min(max(int(limit), 1), 20)
    except (TypeError, ValueError):
        limit = 10

    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cofind_only = _cofind_community_review_source_sql('r')
        input_ts = _review_input_timestamp_sql('r')
        rows = cursor.execute(
            f"""
            SELECT r.id, r.place_id,
                   {input_ts} AS input_at,
                   COALESCE(u.username, r.author_display_name) AS username,
                   c.name AS shop_name,
                   c.address
            FROM reviews r
            LEFT JOIN users u ON u.id = r.user_id
            LEFT JOIN coffee_shops c ON c.place_id = r.place_id
            WHERE {cofind_only}
              AND COALESCE(TRIM(r.review_text), '') <> ''
            ORDER BY {input_ts} DESC NULLS LAST, r.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        items = []
        for row in rows:
            rd = dict_from_row(cursor, row) or {}
            input_at = rd.get('input_at')
            items.append(
                {
                    'id': rd.get('id'),
                    'place_id': rd.get('place_id'),
                    'shop_name': rd.get('shop_name') or 'Coffee shop',
                    'address': rd.get('address') or '',
                    'username': (rd.get('username') or '').strip() or 'Anonim',
                    'created_at': input_at,
                    'ingested_at': input_at,
                }
            )
        return {'success': True, 'items': items}
    except Exception as e:
        return {'success': False, 'error': str(e), 'items': []}
    finally:
        if conn is not None:
            conn.close()


def get_user_review_stats(user_id):
    """Get total review count and average rating for a user."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        row = cursor.execute(
            """
            SELECT COUNT(*) FILTER (WHERE COALESCE(TRIM(review_text), '') <> ''),
                   AVG(rating),
                   COUNT(*)
            FROM reviews
            WHERE user_id = ? AND COALESCE(review_source, 'cofind') = 'cofind'
            """,
            (user_id,),
        ).fetchone()
        conn.close()
        return {
            'success': True,
            # review_count = entri bertulisan; rating_count = semua entri (termasuk hanya rating)
            'review_count': row[0] or 0,
            'rating_count': row[2] or 0,
            'average_rating': round(row[1], 2) if row[1] is not None else 0,
        }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_user_reviews(user_id, limit=50):
    """Get all reviews by a user with shop name."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        reviews = cursor.execute(
            """
            SELECT r.id, r.user_id, r.shop_id, r.place_id, r.rating, r.review_text,
                   r.created_at, r.updated_at, c.name AS shop_name
            FROM reviews r
            LEFT JOIN coffee_shops c ON r.place_id = c.place_id
            WHERE r.user_id = ? AND COALESCE(r.review_source, 'cofind') = 'cofind'
              AND COALESCE(TRIM(r.review_text), '') <> ''
            ORDER BY r.created_at DESC
            LIMIT ?
        """,
            (user_id, limit),
        ).fetchall()
        review_list = []
        for review in reviews:
            review_id = review[0]
            like_count = cursor.execute(
                'SELECT COALESCE(cardinality(liked_by), 0) FROM reviews WHERE id = ?', (review_id,)
            ).fetchone()[0]
            review_list.append(
                {
                    'id': review_id,
                    'user_id': review[1],
                    'shop_id': review[2],
                    'place_id': review[3],
                    'rating': review[4],
                    'text': review[5],
                    'created_at': review[6],
                    'updated_at': review[7],
                    'shop_name': review[8],
                    'like_count': like_count,
                }
            )
        conn.close()
        return {'success': True, 'reviews': review_list}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def update_review(review_id, user_id, rating=None, text=None):
    """Update a review (rating and text only)."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        review = cursor.execute(
            'SELECT id, user_id, shop_id, place_id, rating, review_text, review_source FROM reviews WHERE id = ?',
            (review_id,),
        ).fetchone()
        if not review:
            conn.close()
            return {'success': False, 'error': 'Review not found'}
        if (review[6] if len(review) > 6 else 'cofind') != 'cofind' or review[1] is None:
            conn.close()
            return {'success': False, 'error': 'Review cannot be edited'}
        if review[1] != user_id:
            conn.close()
            return {'success': False, 'error': 'Unauthorized'}
        new_rating = rating if rating is not None else review[4]
        new_text = text if text is not None else review[5]
        if rating is not None and not _validate_rating(rating):
            conn.close()
            return {'success': False, 'error': 'Rating must be between 1 and 5'}
        new_text = new_text or ''
        new_normalized = compute_review_text_normalized(new_text)
        cursor.execute(
            """
            UPDATE reviews
            SET rating = ?, review_text = ?, review_text_normalized = ?, updated_at = ?
            WHERE id = ?
        """,
            (
                new_rating,
                new_text,
                new_normalized,
                datetime.now(timezone.utc).isoformat(),
                review_id,
            ),
        )
        conn.commit()
        conn.close()

        if new_text.strip():
            schedule_review_embedding_after_write(review_id, new_text)
        else:
            delete_review_embedding(review_id)

        result = get_review(review_id)
        return result
    except Exception as e:
        return {'success': False, 'error': str(e)}


def delete_review(review_id, user_id):
    """Delete a review"""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Check review exists and user owns it
        review = cursor.execute(
            'SELECT id, user_id, review_source, place_id FROM reviews WHERE id = ?', (review_id,)
        ).fetchone()

        if not review:
            return {'success': False, 'error': 'Review not found'}

        if (review[2] if len(review) > 2 else 'cofind') != 'cofind' or review[1] is None:
            return {'success': False, 'error': 'Review cannot be deleted'}
        if review[1] != user_id:
            return {'success': False, 'error': 'Unauthorized'}

        delete_review_embedding(review_id)
        # Delete review
        cursor.execute('DELETE FROM reviews WHERE id = ?', (review_id,))
        conn.commit()
        conn.close()

        # place_id dipakai pemanggil untuk menyegarkan dokumen FTS toko.
        return {'success': True, 'message': 'Review deleted', 'place_id': review[3]}
    except Exception as e:
        return {'success': False, 'error': str(e)}


def normalize_review_star_rating(value):
    """Normalisasi kolom reviews.rating ke bintang bulat 1–5."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    if numeric < 1 or numeric > 5:
        return None
    return max(1, min(5, int(round(numeric))))


def _review_place_id_predicate(alias: str = 'reviews') -> str:
    return f'({alias}.place_id = ? OR TRIM({alias}.place_id) = ?)'


def get_review_star_counts(place_id):
    """
    Distribusi bintang 1–5 dari kolom reviews.rating (Cofind + Google Places pipeline).
    """
    trimmed = (place_id or '').strip()
    if not trimmed:
        return {'success': False, 'error': 'place_id required'}
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        source_filter = _pipeline_review_source_sql('reviews')
        rows = cursor.execute(
            f"""
            SELECT rating
            FROM reviews
            WHERE {_review_place_id_predicate('reviews')}
              AND rating IS NOT NULL
              AND {source_filter}
            """,
            (trimmed, trimmed),
        ).fetchall()
        conn.close()

        star_counts = {str(star): 0 for star in range(1, 6)}
        rating_sum = 0.0
        for row in rows:
            star = normalize_review_star_rating(
                row[0] if not isinstance(row, dict) else row.get('rating')
            )
            if star is None:
                continue
            star_counts[str(star)] += 1
            rating_sum += star

        total = sum(star_counts.values())
        average_rating = round(rating_sum / total, 2) if total else None

        return {
            'success': True,
            'star_counts': star_counts,
            'review_star_total': total,
            'average_rating': average_rating,
        }
    except Exception as e:
        return {'success': False, 'error': str(e)}


def get_average_rating(place_id):
    """Agregat rating untuk halaman shop (Cofind + Google Places, selaras dengan pipeline)."""
    summary = get_review_star_counts(place_id)
    if not summary.get('success'):
        return summary
    total = int(summary.get('review_star_total') or 0)
    avg = summary.get('average_rating')
    return {
        'success': True,
        'average_rating': float(avg) if avg is not None else 0,
        'review_count': total,
    }


def toggle_review_like(user_id, review_id):
    """Toggle like on a review. Returns { success, liked, like_count }."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        row = cursor.execute(
            'SELECT ? = ANY(liked_by) FROM reviews WHERE id = ? FOR UPDATE', (user_id, review_id)
        ).fetchone()
        if not row:
            conn.close()
            return {'success': False, 'error': 'Review not found'}
        liked = not bool(row[0])
        if liked:
            cursor.execute(
                'UPDATE reviews SET liked_by = array_append(liked_by, ?::bigint) WHERE id = ?',
                (user_id, review_id),
            )
        else:
            cursor.execute(
                'UPDATE reviews SET liked_by = array_remove(liked_by, ?::bigint) WHERE id = ?',
                (user_id, review_id),
            )
        count = cursor.execute(
            'SELECT COALESCE(cardinality(liked_by), 0) FROM reviews WHERE id = ?', (review_id,)
        ).fetchone()[0]
        conn.commit()
        conn.close()
        return {'success': True, 'liked': liked, 'like_count': count}
    except Exception as e:
        return {'success': False, 'error': str(e)}


# Cuplikan ulasan di laporan, supaya riwayat moderasi tetap terbaca setelah ulasannya
# dihapus (FK review_id ON DELETE SET NULL, migrasi 007_review_reports_keep_history.sql).
REVIEW_REPORT_SNAPSHOT_COLUMNS = (
    ('review_text_snapshot', 'TEXT'),
    ('review_rating_snapshot', 'DOUBLE PRECISION'),
    ('review_place_id_snapshot', 'TEXT'),
)
_REPORT_SNAPSHOT_COLUMNS_READY = False


def ensure_review_report_snapshot_columns():
    """Tambah kolom cuplikan ulasan di review_reports bila belum ada (idempoten).

    Sama dengan langkah pertama migrasi 007, supaya kode tetap jalan bila migrasi belum
    dijalankan. Perubahan FK tetap lewat migrasi: sebelum itu, laporan masih ikut terhapus
    bersama ulasannya (perilaku lama), tetapi tidak ada yang gagal.
    """
    global _REPORT_SNAPSHOT_COLUMNS_READY
    if _REPORT_SNAPSHOT_COLUMNS_READY:
        return True
    conn = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        for name, sql_type in REVIEW_REPORT_SNAPSHOT_COLUMNS:
            cursor.execute(f'ALTER TABLE review_reports ADD COLUMN IF NOT EXISTS {name} {sql_type}')
        conn.commit()
        _REPORT_SNAPSHOT_COLUMNS_READY = True
        return True
    except Exception as err:
        logger.warning(f'ensure_review_report_snapshot_columns: {err}')
        try:
            if conn:
                conn.rollback()
        except Exception:
            pass
        return False
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def create_review_report(review_id, reported_by_user_id, report_reason=None, report_text=None):
    """
    Simpan laporan review ke tabel review_reports, beserta cuplikan ulasan yang dilaporkan.
    Returns { success, report_id } atau { success: False, error, code }.
    """
    try:
        has_snapshot_columns = ensure_review_report_snapshot_columns()
        conn = get_db_connection()
        cursor = conn.cursor()

        cursor.execute(
            'SELECT id, user_id, review_text, rating, place_id FROM reviews WHERE id = ?',
            (review_id,),
        )
        review_row = cursor.fetchone()
        if not review_row:
            conn.close()
            return {'success': False, 'error': 'Review tidak ditemukan', 'code': 'NOT_FOUND'}

        owner_id = review_row[1]
        if owner_id is not None and int(owner_id) == int(reported_by_user_id):
            conn.close()
            return {
                'success': False,
                'error': 'Anda tidak dapat melaporkan ulasan sendiri',
                'code': 'OWN_REVIEW',
            }

        cursor.execute(
            """
            SELECT id FROM review_reports
            WHERE review_id = ? AND reported_by_user_id = ?
              AND LOWER(COALESCE(status, 'pending')) IN ('pending', 'reviewed')
            LIMIT 1
            """,
            (review_id, reported_by_user_id),
        )
        if cursor.fetchone():
            conn.close()
            return {
                'success': False,
                'error': 'Anda sudah melaporkan ulasan ini sebelumnya',
                'code': 'ALREADY_REPORTED',
            }

        reason = (report_reason or '').strip() or 'Ulasan tidak pantas'
        detail = (report_text or '').strip() or None

        if has_snapshot_columns:
            cursor.execute(
                """
                INSERT INTO review_reports (
                    review_id, reported_by_user_id, report_reason, report_text, status, created_at,
                    review_text_snapshot, review_rating_snapshot, review_place_id_snapshot
                ) VALUES (?, ?, ?, ?, 'pending', CURRENT_TIMESTAMP, ?, ?, ?)
                """,
                (
                    review_id,
                    reported_by_user_id,
                    reason,
                    detail,
                    review_row[2],
                    review_row[3],
                    review_row[4],
                ),
            )
        else:
            cursor.execute(
                """
                INSERT INTO review_reports (
                    review_id, reported_by_user_id, report_reason, report_text, status, created_at
                ) VALUES (?, ?, ?, ?, 'pending', CURRENT_TIMESTAMP)
                """,
                (review_id, reported_by_user_id, reason, detail),
            )
        report_id = cursor.lastrowid
        if report_id is None:
            row = cursor.execute(
                """
                SELECT id FROM review_reports
                WHERE review_id = ? AND reported_by_user_id = ?
                ORDER BY id DESC LIMIT 1
                """,
                (review_id, reported_by_user_id),
            ).fetchone()
            report_id = row[0] if row else None

        conn.commit()
        conn.close()
        return {'success': True, 'report_id': report_id}
    except Exception as e:
        return {'success': False, 'error': str(e), 'code': 'ERROR'}
