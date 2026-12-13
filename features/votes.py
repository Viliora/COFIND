"""
Penilaian pengguna terhadap coffee shop, satu kesatuan dengan tabel reviews.

Satu baris reviews (review_source='cofind') per pengguna per toko memuat:
- rating: bintang 1-5, WAJIB (label love/like/ok/dislike/hate diturunkan dari bintang)
- review_text: ulasan teks, OPSIONAL (kosong = pengguna hanya memberi rating)

Tabel shop_votes tidak lagi dipakai.
"""

from core.db import dict_from_row
from core.log import get_logger
from features.auth import get_db_connection

logger = get_logger('votes')

RATING_OPTIONS = ('love', 'like', 'ok', 'dislike', 'hate')


def _star_to_rating_label(star):
    """Konversi rating bintang (1-5) ke label vote (love/like/ok/dislike/hate).
    Konsisten dengan starToRatingMeta() di frontend ReviewCard.jsx: 5=love, 1=hate."""
    try:
        v = max(1, min(5, int(star)))
    except (TypeError, ValueError):
        return None
    index = 5 - v
    if 0 <= index < len(RATING_OPTIONS):
        return RATING_OPTIONS[index]
    return None


def _rating_label_to_star(label):
    """Kebalikan _star_to_rating_label: love=5 ... hate=1."""
    try:
        index = RATING_OPTIONS.index(label)
    except ValueError:
        return None
    return 5 - index


def get_user_vote(user_id, place_id):
    """Ambil entri rating/ulasan user untuk satu coffee shop. Return None jika belum ada."""
    conn = None
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return None
        trimmed_pid = (place_id or '').strip()
        if not trimmed_pid:
            return None

        conn = get_db_connection()
        cursor = conn.cursor()
        row = cursor.execute(
            """
            SELECT id, user_id, place_id, rating, review_text, created_at, updated_at
            FROM reviews
            WHERE user_id = %s AND (place_id = %s OR TRIM(place_id) = %s)
              AND review_source = 'cofind'
            """,
            (user_id, trimmed_pid, trimmed_pid),
        ).fetchone()
        if not row:
            return None
        rd = dict_from_row(cursor, row)
        star = rd.get('rating')
        rd['review_id'] = rd.get('id')
        rd['star'] = star
        rd['rating'] = _star_to_rating_label(star)
        rd['text'] = rd.pop('review_text', None) or ''
        return rd
    except Exception:
        return None
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def upsert_vote(user_id, place_id, rating=None, text=None):
    """
    Simpan rating + (opsional) ulasan user untuk satu coffee shop.

    rating (love/like/ok/dislike/hate) WAJIB. text=None mempertahankan ulasan yang sudah ada;
    text='' berarti hanya memberi rating.
    """
    try:
        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return {'success': False, 'error': 'Invalid user_id'}

        if rating is None:
            return {'success': False, 'error': 'Rating wajib diisi'}
        if rating not in RATING_OPTIONS:
            return {'success': False, 'error': 'Invalid rating value'}

        from features.reviews import upsert_user_review

        return upsert_user_review(
            user_id,
            place_id,
            _rating_label_to_star(rating),
            text=None if text is None else str(text).strip(),
        )
    except Exception as e:
        return {'success': False, 'error': str(e)}


def _empty_review_star_counts():
    return {str(star): 0 for star in range(1, 6)}


def _empty_vote_accumulator():
    return {
        'rating_counts': {k: 0 for k in RATING_OPTIONS},
        'review_star_counts': _empty_review_star_counts(),
        'total_votes': 0,
    }


def _accumulate_vote_row(acc, rd):
    acc['total_votes'] += 1
    rating = rd.get('rating')
    if rating in acc['rating_counts']:
        acc['rating_counts'][rating] += 1


def _accumulate_review_star(acc, star):
    label = _star_to_rating_label(star)
    if label in acc['rating_counts']:
        acc['rating_counts'][label] += 1


def _accumulate_review_star_raw(acc, star):
    """Hitung bintang 1–5 mentah dari tabel reviews (untuk histogram UI)."""
    from features.reviews import normalize_review_star_rating

    value = normalize_review_star_rating(star)
    if value is None:
        return
    key = str(value)
    if key in acc['review_star_counts']:
        acc['review_star_counts'][key] += 1


def _finalize_vote_summary(acc):
    review_total = sum(acc['review_star_counts'].values())
    return {
        'success': True,
        'total_votes': acc['total_votes'],
        'rating_counts': acc['rating_counts'],
        'review_star_counts': dict(acc['review_star_counts']),
        'review_star_total': review_total,
    }


_SUMMARY_COLUMNS = 'place_id, review_source, rating'


def _accumulate_review_row(acc, rd, include_review_stars):
    """
    Satu baris reviews -> akumulator ringkasan.

    Entri Cofind dihitung SEKALI untuk rating_counts. Ulasan sumber lain (Google)
    hanya menyumbang bintang, dan hanya bila include_review_stars=True.
    """
    star = rd.get('rating')
    if (rd.get('review_source') or 'cofind') == 'cofind':
        row = dict(rd)
        row['rating'] = _star_to_rating_label(star)
        _accumulate_vote_row(acc, row)
        if include_review_stars:
            _accumulate_review_star_raw(acc, star)
    elif include_review_stars:
        _accumulate_review_star(acc, star)
        _accumulate_review_star_raw(acc, star)


def get_vote_summary(place_id):
    """
    Agregasi penilaian untuk satu coffee shop:
    - rating_counts & review_star_counts: dari bintang semua ulasan pipeline (Cofind + Google),
      tiap entri Cofind dihitung sekali
    - total_votes: jumlah entri Cofind (pengguna yang memberi rating)
    """
    trimmed_pid = (place_id or '').strip()
    if not trimmed_pid:
        return {'success': False, 'error': 'place_id required'}
    summary = get_vote_summaries_batch([trimmed_pid]).get(trimmed_pid)
    if summary is None:
        return {'success': False, 'error': 'Gagal memuat ringkasan'}
    return summary


def get_vote_summaries_batch(place_ids, include_review_stars=True):
    """Agregasi penilaian untuk banyak coffee shop. Return {place_id: summary_dict}.

    include_review_stars: jika True, bintang ulasan Google ikut dihitung ke rating_counts
    (untuk tampilan UI). Rekomendasi mematikan ini supaya sinyal komunitas hanya berasal
    dari pengguna Cofind dan tidak dobel dengan rata-rata rating ulasan.
    """
    ids = [str(pid).strip() for pid in (place_ids or []) if str(pid).strip()]
    if not ids:
        return {}
    unique_ids = list(dict.fromkeys(ids))
    conn = None
    try:
        from features.reviews import _pipeline_review_source_sql

        conn = get_db_connection()
        cursor = conn.cursor()
        placeholders = ','.join(['%s'] * len(unique_ids))
        rows = cursor.execute(
            f"""
            SELECT {_SUMMARY_COLUMNS}
            FROM reviews
            WHERE place_id IN ({placeholders}) AND rating IS NOT NULL
              AND {_pipeline_review_source_sql('reviews')}
            """,
            unique_ids,
        ).fetchall()

        acc_by_place = {pid: _empty_vote_accumulator() for pid in unique_ids}
        for row in rows:
            rd = dict_from_row(cursor, row)
            pid = str(rd.get('place_id') or '').strip()
            if pid not in acc_by_place:
                acc_by_place[pid] = _empty_vote_accumulator()
            _accumulate_review_row(acc_by_place[pid], rd, include_review_stars)
        return {pid: _finalize_vote_summary(acc) for pid, acc in acc_by_place.items()}
    except Exception as e:
        logger.warning(f'get_vote_summaries_batch gagal: {e}')
        return {pid: _finalize_vote_summary(_empty_vote_accumulator()) for pid in unique_ids}
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass
