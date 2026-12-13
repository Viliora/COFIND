"""Penerima event penggunaan dari frontend (POST /api/events)."""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from features.auth_guards import get_optional_authenticated_user
from features.events import clean_anon_id, clean_events, record_events

bp = Blueprint('events', __name__)

# Batas ukuran body: 20 event dengan props maksimum jauh di bawah angka ini.
_MAX_BODY_BYTES = 16 * 1024


@bp.route('/api/events', methods=['POST'])
def api_record_events():
    """Terima event dari tamu maupun user login; selalu 200 dengan jumlah yang diterima.

    Telemetri tidak boleh mengganggu UI, jadi body rusak atau event tak dikenal hanya
    menghasilkan accepted=0 (atau lebih kecil), bukan error.
    """
    if (request.content_length or 0) > _MAX_BODY_BYTES:
        return jsonify({'status': 'success', 'accepted': 0}), 200
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({'status': 'success', 'accepted': 0}), 200

    events = clean_events(payload.get('events'))
    user = get_optional_authenticated_user() if events else None
    accepted = record_events(
        events,
        user_id=user.get('id') if user else None,
        anon_id=clean_anon_id(payload.get('anon_id')),
    )
    return jsonify({'status': 'success', 'accepted': accepted}), 200
