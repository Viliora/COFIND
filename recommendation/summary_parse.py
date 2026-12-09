"""Parsing dan validasi keluaran LLM ringkasan (JSON, paragraf, kalimat pembuka)."""

from __future__ import annotations

import json
import re

from generation.grounding import grounding_check_enabled as llm_grounding_check_enabled
from generation.grounding import shop_corpus_text, ungrounded_quotes
from generation.llm import get_llm_run_route, llm_is_available
from query.guardrails import output_fails_moderation
from recommendation.config import (
    COFIND_SUMMARY_MIN_CHARS,
    COFIND_SUMMARY_MIN_SENTENCES,
    LOG_RECOMMEND,
)
from recommendation.llm_io import (
    _extract_json_candidate,
    _parse_llm_json_with_repair,
    repair_json,
)
from recommendation.text import (
    _normalize_place_id,
    _normalize_shop_name_key,
    _normalize_whitespace,
)

_GENERIC_SHORT_SUMMARY_RE = re.compile(
    r'^.+\s+(dinilai cocok|menjadi salah|sangat cocok|kurang cocok)\.?\s*$',
    re.I | re.S,
)


def _strip_structured_summary_labels(text):
    """
    Hapus label struktur (Kesimpulan/Kelebihan/Catatan) dari ringkasan rekomendasi
    supaya tampil sebagai satu paragraf naratif.
    """
    cleaned = _normalize_whitespace(text)
    if not cleaned:
        return ''
    label_patterns = (
        r'Kesimpulan\s*:\s*',
        r'Kelebihannya\s*,?\s*',
        r'Kelebihan\s*:\s*',
        r'Catatan kecilnya\s*,?\s*',
        r'Catatan\s*:\s*',
        r'Kekurangannya\s*,?\s*',
        r'Kekurangan\s*:\s*',
    )
    for pattern in label_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
    return _normalize_whitespace(cleaned)


def _join_narrative_summary_parts(*parts):
    """Gabung potongan ringkasan menjadi satu paragraf tanpa label struktur."""
    sentences = []
    for part in parts:
        chunk = _strip_structured_summary_labels(str(part or ''))
        if not chunk:
            continue
        if chunk[-1] not in '.!?':
            chunk += '.'
        sentences.append(chunk)
    return _normalize_whitespace(' '.join(sentences))


def _summary_mentions_other_shop(summary, shop, all_shops):
    """
    Nama kandidat lain yang bocor ke ringkasan toko ini, atau None kalau bersih.

    Semua kandidat dikirim dalam satu prompt, dan model kecil kadang mencampur
    nama antar blok (paragraf untuk toko A dibuka dengan nama toko B). Kutipan
    sudah diverifikasi terpisah, tapi nama tidak — ini penutup celah itu.
    """
    text = str(summary or '').lower()
    if not text:
        return None
    own = str(shop.get('name') or '').strip().lower()
    for other in all_shops or []:
        name = str(other.get('name') or '').strip().lower()
        if not name or name == own:
            continue
        # Nama yang bertumpang dengan nama toko ini sendiri bukan bukti tertukar
        # (mis. "Aming Coffee" di dalam "Aming Coffee Ilham").
        if name in own or own in name:
            continue
        if name in text:
            return other.get('name')
    return None


def _unverified_summary_quotes(summary, shop):
    """
    Kutipan pada summary LLM yang tidak bisa ditemukan di korpus review toko.
    Kosong berarti seluruh kutipan tergrounding (atau grounding check dimatikan).
    """
    if not llm_grounding_check_enabled():
        return []
    corpus = shop_corpus_text((shop.get('profile') or {}).get('reviews') or [])
    if not corpus:
        return []
    return ungrounded_quotes(summary, corpus)


def _llm_item_summary_text(item):
    """Ambil paragraf summary dari satu objek JSON LLM (string, list, atau objek bersarang)."""
    if not isinstance(item, dict):
        return ''

    def _as_text(value):
        if value is None or value == '':
            return ''
        if isinstance(value, dict):
            conclusion = value.get('conclusion') or value.get('kesimpulan') or ''
            strengths = value.get('strengths') or value.get('kelebihan') or ''
            weaknesses = (
                value.get('weaknesses') or value.get('kekurangan') or value.get('catatan') or ''
            )
            if isinstance(strengths, list):
                strengths = '; '.join(
                    _normalize_whitespace(str(v or '')) for v in strengths if str(v or '').strip()
                )
            if isinstance(weaknesses, list):
                weaknesses = '; '.join(
                    _normalize_whitespace(str(v or '')) for v in weaknesses if str(v or '').strip()
                )
            return _join_narrative_summary_parts(conclusion, strengths, weaknesses)
        if isinstance(value, list):
            return _join_narrative_summary_parts(*value)
        return _strip_structured_summary_labels(str(value))

    summary = _as_text(item.get('summary') or item.get('explanation'))
    if summary:
        return summary
    return _join_narrative_summary_parts(
        item.get('conclusion') or item.get('kesimpulan'),
        item.get('strengths') or item.get('kelebihan'),
        item.get('weaknesses') or item.get('kekurangan') or item.get('catatan'),
    )


def _assign_llm_summaries_to_shops(parsed_items, top_shops):
    """
    Pasangkan output JSON LLM ke toko: place_id exact, fuzzy, nama, lalu urutan.
    Toko yang tidak ketemu dibiarkan kosong (pemanggil memakai fallback deterministik).
    """
    assigned = {}
    used_pids = set()
    used_item_idx = set()
    items = list(parsed_items or [])

    def take(shop, summary, item_idx, via):
        if not shop or not summary:
            return False
        pid = shop.get('place_id')
        if not pid or pid in used_pids:
            return False
        assigned[pid] = summary
        used_pids.add(pid)
        if item_idx is not None:
            used_item_idx.add(item_idx)
        if via != 'place_id':
            LOG_RECOMMEND.info(f'Summary: match {via} → {shop.get("name")} ({pid})')
        return True

    pid_index = {_normalize_place_id(s.get('place_id')): s for s in top_shops if s.get('place_id')}

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        summary = _llm_item_summary_text(item)
        shop = pid_index.get(_normalize_place_id(item.get('place_id')))
        if shop:
            take(shop, summary, idx, 'place_id')

    for idx, item in enumerate(items):
        if idx in used_item_idx or not isinstance(item, dict):
            continue
        summary = _llm_item_summary_text(item)
        raw = _normalize_place_id(item.get('place_id'))
        if not raw:
            continue
        hits = [
            s
            for s in top_shops
            if s.get('place_id') not in used_pids
            and (
                raw in _normalize_place_id(s.get('place_id'))
                or _normalize_place_id(s.get('place_id')) in raw
            )
        ]
        if len(hits) == 1:
            take(hits[0], summary, idx, 'place_id_fuzzy')

    name_index = {}
    for shop in top_shops:
        key = _normalize_shop_name_key(shop.get('name'))
        if key:
            name_index.setdefault(key, []).append(shop)

    for idx, item in enumerate(items):
        if idx in used_item_idx or not isinstance(item, dict):
            continue
        summary = _llm_item_summary_text(item)
        key = _normalize_shop_name_key(item.get('name'))
        hits = [s for s in name_index.get(key, []) if s.get('place_id') not in used_pids]
        if len(hits) == 1:
            take(hits[0], summary, idx, 'name')

    leftover_shops = [s for s in top_shops if s.get('place_id') not in used_pids]
    leftover_items = [
        (idx, item)
        for idx, item in enumerate(items)
        if idx not in used_item_idx and isinstance(item, dict) and _llm_item_summary_text(item)
    ]
    for shop, (idx, item) in zip(leftover_shops, leftover_items):
        take(shop, _llm_item_summary_text(item), idx, 'index')

    return assigned


def _summary_sentence_count(text):
    normalized = _normalize_whitespace(str(text or ''))
    if not normalized:
        return 0
    parts = re.split(r'(?<=[.!?])\s+', normalized)
    return len([part for part in parts if part.strip()])


def _plain_summary_from_llm_raw(raw, shop):
    """Gemini kadang mengembalikan prosa tanpa JSON — dipakai jika memenuhi panjang."""
    text = str(raw or '').strip()
    text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.I)
    text = re.sub(r'\s*```\s*$', '', text).strip()
    if text.startswith('{') or text.startswith('['):
        return ''
    text = _strip_structured_summary_labels(text)
    text = _normalize_whitespace(text)
    if len(text) < COFIND_SUMMARY_MIN_CHARS:
        return ''
    if _summary_sentence_count(text) < COFIND_SUMMARY_MIN_SENTENCES:
        return ''
    return text


def _coerce_step5_summary_text(raw, shop):
    """Parse JSON / prosa LLM menjadi paragraf Step 5, atau string kosong."""
    summary = _parse_single_shop_summary(raw, shop)
    if not summary:
        summary = _plain_summary_from_llm_raw(raw, shop)
    return summary or ''


def _llm_item_opening_text(item):
    if not isinstance(item, dict):
        return ''
    for key in ('opening', 'pembuka', 'hook', 'opening_line'):
        val = item.get(key)
        if val is None or val == '':
            continue
        text = _strip_structured_summary_labels(_normalize_whitespace(str(val)))
        if text:
            return text
    return ''


def _extract_opening_field_loose(raw_text):
    text = str(raw_text or '').strip()
    if not text:
        return ''
    for pattern in (
        r'"opening"\s*:\s*"((?:\\.|[^"\\])*)"',
        r'"pembuka"\s*:\s*"((?:\\.|[^"\\])*)"',
    ):
        match = re.search(pattern, text, flags=re.I | re.S)
        if not match:
            continue
        try:
            return json.loads(f'"{match.group(1)}"')
        except Exception:
            return match.group(1).replace('\\"', '"').replace('\\n', ' ').strip()
    return ''


def _parse_single_shop_opening(raw, shop):
    """Ambil kalimat pembuka dari JSON objek LLM."""
    parsed = _parse_summary_json_local(raw, expected='any')
    route = get_llm_run_route()
    skip_llm_repair = route is not None and route.mode == 'gemini'
    if parsed is None and llm_is_available() and not skip_llm_repair:
        try:
            parsed = _parse_llm_json_with_repair(
                raw,
                expected='any',
                model=None,
                max_llm_passes=1,
                usage_stage='summary_json_repair',
            )
        except ValueError:
            parsed = None
    items = []
    if isinstance(parsed, dict):
        nested = parsed.get('recommendations') or parsed.get('items') or parsed.get('shops')
        items = nested if isinstance(nested, list) else [parsed]
    elif isinstance(parsed, list):
        items = parsed
    for item in items:
        opening = _llm_item_opening_text(item)
        if opening:
            return opening
    return _extract_opening_field_loose(raw) or ''


def _strip_opening_prefix(summary, opening):
    summary = _normalize_whitespace(summary or '')
    opening = _normalize_whitespace(opening or '')
    if not summary or not opening:
        return summary
    if summary.lower().startswith(opening.lower()):
        rest = summary[len(opening) :].lstrip(' .,–—-')
        return rest or summary
    return summary


def _split_opening_and_body(text):
    """Pisah kalimat pertama (pembuka) dari sisa paragraf."""
    normalized = _normalize_whitespace(text or '')
    if not normalized:
        return '', ''
    match = re.match(r'^(.+?[.!?])(\s+)(.+)$', normalized, flags=re.S)
    if match and len(match.group(1)) >= 20:
        return match.group(1).strip(), match.group(3).strip()
    return '', normalized


def _coerce_step5_summary_parts(raw, shop):
    """
    Paragraf toko dari respons LLM format lama {"opening","summary"}.

    Opening (kalimat jawaban + alasan utama) DIGABUNG di depan summary. Sebelumnya opening
    dibuang sehingga paragraf dimulai dari tengah ("Suasananya juga ...").
    """
    opening = _parse_single_shop_opening(raw, shop)
    summary = _coerce_step5_summary_text(raw, shop)
    if opening and summary:
        body = _strip_opening_prefix(summary, opening) or summary
        if opening[-1] not in '.!?':
            opening += '.'
        summary = body if body.lower().startswith(opening.lower()) else f'{opening} {body}'
    elif opening and not summary:
        summary = opening
    if summary and summary[-1] not in '.!?':
        summary += '.'
    return '', _normalize_whitespace(summary)


def _finalize_summary_parts(opening, summary, shop, pills, search_keywords, *, rank_index=0):
    _ = opening, shop, pills, search_keywords, rank_index
    summary = _strip_structured_summary_labels(summary or '')
    if summary and summary[-1] not in '.!?':
        summary += '.'
    return '', summary


def _invalid_llm_summary_reason(summary, shop, all_shops):
    """Alasan menolak ringkasan LLM, atau None kalau lolos jaring pengaman."""
    if not summary:
        return 'summary kosong'
    stripped = summary.strip()
    if len(stripped) < COFIND_SUMMARY_MIN_CHARS:
        return f'terlalu pendek ({len(stripped)} chars)'
    if _summary_sentence_count(stripped) < COFIND_SUMMARY_MIN_SENTENCES:
        return 'terlalu sedikit kalimat'
    if stripped[-1] not in '.!?…”"\')':
        # Kalimat terakhir tidak diakhiri tanda baca → kemungkinan terpotong
        # karena kehabisan max_tokens di tengah kalimat. Jangan tampilkan ke
        # user, lebih baik retry atau fallback deterministik yang lengkap.
        return 'ringkasan terpotong (tidak diakhiri tanda baca)'
    if _GENERIC_SHORT_SUMMARY_RE.match(stripped):
        return 'ringkasan generik terlalu pendek'
    shop_name = str((shop or {}).get('name') or '').strip()
    if shop_name and stripped.lower().startswith(shop_name.lower()):
        tail = stripped[len(shop_name) :].lstrip(' ,.-–—')
        if len(tail.split()) < 6:
            return 'terlalu generik setelah nama toko'
    low = summary.lower()
    if any(bad in low for bad in ['place_id', '[fasilitas]', '[review]', 'json']):
        return 'summary mengandung artefak prompt'
    # Dengan bukti per need, kejujuran soal ketiadaan dijaga validator + guard need,
    # jadi dua penolakan berbasis frasa ketiadaan di bawah tidak berlaku.
    has_need_evidence = bool(((shop or {}).get('evidence') or {}).get('need_evidence'))
    if not has_need_evidence and re.search(
        r'cocok.{0,50}(tidak ada (informasi|ulasan|data)|belum ada informasi)',
        summary,
        re.I,
    ):
        return 'mengklaim cocok dari ketiadaan informasi'
    if not has_need_evidence and re.search(
        r'tidak (?:cocok untuk|memiliki fasilitas|mendukung)',
        summary,
        re.I,
    ):
        # Menyimpulkan ketiadaan fasilitas dari ketiadaan ulasan adalah
        # klaim yang tidak tergrounding — lebih baik pakai deterministik.
        return 'menyimpulkan negatif dari absennya ulasan'
    intruder = _summary_mentions_other_shop(summary, shop, all_shops)
    if intruder:
        return f'menyebut kandidat lain ({intruder})'
    unverified = _unverified_summary_quotes(summary, shop)
    if unverified:
        return f'kutipan tidak ada di review: {unverified[0][:60]}'
    if output_fails_moderation(summary):
        return 'output tidak memenuhi moderasi konten'
    return None


def _parse_summary_json_local(raw_text, *, expected='any'):
    """Parse JSON tanpa panggilan LLM repair (json.loads + json_repair library)."""

    def _validate_shape(obj):
        if expected == 'array' and not isinstance(obj, list):
            raise ValueError('expected array')
        if expected == 'object' and not isinstance(obj, dict):
            raise ValueError('expected object')
        return obj

    candidate = _extract_json_candidate(raw_text, expected=expected)
    if not candidate:
        return None
    try:
        return _validate_shape(json.loads(candidate))
    except Exception:
        pass
    if repair_json is not None:
        try:
            fixed = repair_json(candidate, skip_json_loads=True)
            return _validate_shape(json.loads(str(fixed)))
        except Exception:
            pass
    return None


def _extract_summary_field_loose(raw_text):
    """Ambil string summary dari JSON tidak sempurna (Gemini sering hampir-valid)."""
    text = str(raw_text or '').strip()
    if not text:
        return ''
    match = re.search(
        r'"summary"\s*:\s*"((?:\\.|[^"\\])*)"',
        text,
        flags=re.I | re.S,
    )
    if not match:
        return ''
    try:
        return json.loads(f'"{match.group(1)}"')
    except Exception:
        return match.group(1).replace('\\"', '"').replace('\\n', ' ').strip()


def _parse_single_shop_summary(raw, shop):
    """Ambil teks summary dari JSON objek atau array 1 item."""
    parsed = _parse_summary_json_local(raw, expected='any')
    route = get_llm_run_route()
    skip_llm_repair = route is not None and route.mode == 'gemini'
    if parsed is None and llm_is_available() and not skip_llm_repair:
        try:
            parsed = _parse_llm_json_with_repair(
                raw,
                expected='any',
                model=None,
                max_llm_passes=1,
                usage_stage='summary_json_repair',
            )
        except ValueError:
            parsed = None
    # _parse_summary_json_local = json.loads + json_repair; repair LLM hanya sekali di atas.
    if isinstance(parsed, dict):
        nested = parsed.get('recommendations') or parsed.get('items') or parsed.get('shops')
        items = nested if isinstance(nested, list) else [parsed]
    elif isinstance(parsed, list):
        items = parsed
    else:
        return ''
    assigned = _assign_llm_summaries_to_shops(items, [shop])
    text = assigned.get(shop.get('place_id')) or ''
    if text:
        return text
    loose = _extract_summary_field_loose(raw)
    return loose or ''


def _parse_step5_json(raw):
    """Parse JSON Step 5 sekali (json.loads + json_repair, repair LLM hanya di luar Gemini)."""
    # expected='object': dengan 'any', ekstraktor mengambil array pertama (`needs`)
    # alih-alih objek luar {"needs":[...],"paragraph":"..."}.
    parsed = _parse_summary_json_local(raw, expected='object')
    if parsed is None:
        parsed = _parse_summary_json_local(raw, expected='any')
    route = get_llm_run_route()
    skip_llm_repair = route is not None and route.mode == 'gemini'
    if parsed is None and llm_is_available() and not skip_llm_repair:
        try:
            parsed = _parse_llm_json_with_repair(
                raw,
                expected='any',
                model=None,
                max_llm_passes=1,
                usage_stage='summary_json_repair',
            )
        except ValueError:
            parsed = None
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        parsed = parsed[0]
    return parsed if isinstance(parsed, dict) else None


def _extract_paragraph_field_loose(raw_text):
    match = re.search(
        r'"(?:paragraph|paragraf)"\s*:\s*"((?:\\.|[^"\\])*)"',
        str(raw_text or ''),
        flags=re.I | re.S,
    )
    if not match:
        return ''
    try:
        return json.loads(f'"{match.group(1)}"')
    except Exception:
        return match.group(1).replace('\\"', '"').replace('\\n', ' ').strip()


def _coerce_step5_response(raw, shop):
    """
    Respons Step 5 -> (paragraf, verdict per need dari LLM, kalimat bersitasi).

    Format utama: {"needs":[...], "sentences":[{"text","evidence","need"}]}; paragraf =
    gabungan teks kalimat. Format {"paragraph":"..."} dan format lama {"opening","summary"}
    tetap diterima (kalimat bersitasi kosong; opening DIGABUNG, tidak dibuang).
    """
    parsed = _parse_step5_json(raw) or {}
    llm_needs = parsed.get('needs') if isinstance(parsed.get('needs'), list) else []
    sentences = []
    for item in parsed.get('sentences') or parsed.get('kalimat') or []:
        if isinstance(item, str):
            item = {'text': item}
        if not isinstance(item, dict):
            continue
        text = _strip_structured_summary_labels(_normalize_whitespace(str(item.get('text') or '')))
        if not text:
            continue
        if text[-1] not in '.!?"”':
            text += '.'
        sentences.append({**item, 'text': text})
    if sentences:
        return ' '.join(s['text'] for s in sentences).strip(), llm_needs, sentences
    paragraph = parsed.get('paragraph') or parsed.get('paragraf') or ''
    if isinstance(paragraph, list):
        paragraph = ' '.join(str(p) for p in paragraph)
    paragraph = _strip_structured_summary_labels(_normalize_whitespace(str(paragraph or '')))
    if not paragraph:
        paragraph = _normalize_whitespace(_extract_paragraph_field_loose(raw))
    if not paragraph:
        _opening, paragraph = _coerce_step5_summary_parts(raw, shop)
    if paragraph and paragraph[-1] not in '.!?':
        paragraph += '.'
    return paragraph.strip(), llm_needs, []
