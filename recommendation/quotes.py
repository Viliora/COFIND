"""Kutipan ulasan: penanda, verdict Evidence Verifier, pengelompokan untuk modal."""

from __future__ import annotations

import contextvars
import re
import time

from generation.evidence_verifier import lookup_verdict as lookup_evidence_verdict
from generation.evidence_verifier import quote_key as clause_quote_key
from generation.llm import (
    get_last_llm_finish_reason,
    llm_chat_completions_create,
    llm_is_available,
)
from query.activity_lexicon import rejection_phrases
from query.pills import PILL_LABELS
from recommendation.config import (
    COFIND_MODAL_QUOTE_LLM,
    LOG_RECOMMEND,
)
from recommendation.profiles import (
    _shop_profile_lines_for_prompt,
)
from recommendation.text import (
    _MIN_QUOTE_CHARS,
    _compact_prompt_block,
    _light_keyword_phrase_list,
    _matches_keyword_phrase,
    _normalize_keyword_phrase,
    _normalize_whitespace,
    _preference_keywords_for_evidence,
    _quote_too_short,
    _safe_float,
    _split_preference_pills,
    _truncate_evidence_text,
)

_evidence_verdicts_var: contextvars.ContextVar = contextvars.ContextVar(
    'cofind_clause_verdicts',
    default=None,
)


def _review_quote_detail_fields(review):
    """Metadata rating + foto per review untuk tampilan modal (tanpa blob foto)."""
    if not isinstance(review, dict):
        return {}
    author_name = str(
        review.get('author_display_name') or review.get('username') or review.get('full_name') or ''
    ).strip()
    return {
        'review_id': review.get('id'),
        'author_name': author_name or None,
        'rating_makanan': review.get('rating_makanan'),
        'rating_layanan': review.get('rating_layanan'),
        'rating_suasana': review.get('rating_suasana'),
        'has_photos': False,
    }


def _sort_quotes_for_modal_display(quotes):
    """Urut: rating keseluruhan tertinggi dulu, lalu kutipan paling lengkap."""

    def key(item):
        try:
            r = float(item.get('rating'))
        except (TypeError, ValueError):
            r = -1.0
        return (r, _quote_completeness_score(item))

    return sorted(quotes, key=key, reverse=True)


def _set_evidence_verdicts(verdicts):
    """Pasang verdict LLM untuk request ini; return token untuk reset."""
    return _evidence_verdicts_var.set(dict(verdicts or {}))


def _reset_evidence_verdicts(token):
    if token is not None:
        try:
            _evidence_verdicts_var.reset(token)
        except ValueError:
            _evidence_verdicts_var.set(None)


def _merge_caveat_quote_rows(*groups, limit=2):
    """Gabung kutipan caveat; kontradiksi metadata didahulukan."""
    seen = set()
    out = []
    for group in groups:
        for row in group or []:
            if not isinstance(row, dict):
                continue
            quote = str(row.get('quote') or '').strip()
            if _quote_too_short(quote):
                continue
            marker = _quote_marker_key(quote)
            if not marker or marker in seen:
                continue
            seen.add(marker)
            item = dict(row)
            item['quote'] = quote
            item['sentiment'] = item.get('sentiment') or 'caveat'
            out.append(item)
            if len(out) >= limit:
                return out
    return out


def _iter_shop_quote_texts(shop):
    evidence = shop.get('evidence') or {}
    for group in (
        'review_quotes',
        'modal_display_quotes',
        'modal_caveat_quotes',
        'positive_review_quotes',
        'negative_review_quotes',
    ):
        for row in evidence.get(group) or []:
            if isinstance(row, dict):
                text = str(row.get('quote') or '').strip()
            else:
                text = str(row or '').strip()
            if text:
                yield text


def _merge_quote_rows(*groups):
    """Gabung baris kutipan; teks sama boleh beda pill fasilitas."""
    seen = set()
    out = []
    for group in groups:
        for row in group or []:
            if not isinstance(row, dict):
                continue
            quote = str(row.get('quote') or '').strip()
            marker = clause_quote_key(quote)
            pill = str(row.get('pill') or '').strip().lower()
            dedupe = (marker, pill)
            if not marker or dedupe in seen:
                continue
            seen.add(dedupe)
            out.append(dict(row))
    return out


def _facilities_item_matches_intent(item_label, intent_blob_lower):
    if not item_label or not intent_blob_lower:
        return False
    blob = intent_blob_lower
    label = str(item_label).strip().lower()
    label_norm = re.sub(r'[^\w\s]', ' ', label)
    for token in label_norm.split():
        tok = token.strip()
        if len(tok) >= 3 and tok in blob:
            return True
        if len(tok) <= 2 and tok and re.search(r'\b' + re.escape(tok) + r'\b', blob):
            return True
    compact = re.sub(r'\s+', ' ', label_norm).strip()
    if len(compact) >= 5 and compact in blob:
        return True
    return False


def _facilities_tab_display_for_intent(facilities_tab, intent_blob_lower):
    """
    Jika ada label fasilitas yang overlap dengan intent user, kembalikan subset itu;
    jika tidak, kembalikan penuh (tetap sebagai konteks profil tempat).
    """
    full = facilities_tab or {}

    def _filt(items):
        if not isinstance(items, list):
            return []
        return [x for x in items if _facilities_item_matches_intent(x, intent_blob_lower)]

    if not (intent_blob_lower or '').strip():
        return full, False

    rel = {
        'popular_for': _filt(full.get('popular_for')),
        'highlights': _filt(full.get('highlights')),
        'atmosphere': _filt(full.get('atmosphere')),
    }
    if any(rel.get(k) for k in ('popular_for', 'highlights', 'atmosphere')):
        return rel, True
    return full, False


def _build_facilities_evidence_summary(display_tab, intent_aligned):
    """Kalimat bukti berbasis tab fasilitas (popular_for, atmosphere, highlights)."""
    pop = list(display_tab.get('popular_for') or [])
    atm = list(display_tab.get('atmosphere') or [])
    hi = list(display_tab.get('highlights') or [])
    if not (pop or atm or hi):
        return ''
    parts = []
    if pop:
        parts.append(f'terkenal dengan {", ".join(pop[:6])}')
    if atm:
        parts.append(f'memiliki suasana {", ".join(atm[:6])}')
    if hi:
        parts.append(f'memiliki keunggulan {", ".join(hi[:6])}')
    if len(parts) == 1:
        body = parts[0]
    elif len(parts) == 2:
        body = f'{parts[0]} dan {parts[1]}'
    else:
        body = f'{parts[0]}, {parts[1]}, dan {parts[2]}'
    text = f'Berdasarkan tab fasilitas, coffee shop ini {body}.'
    if intent_aligned:
        text += ' Ini selaras dengan preferensi yang Anda masukkan.'
    return text


def _quote_ui_extras(src):
    """Field opsional yang diwariskan ke JSON kutipan untuk UI."""
    if not isinstance(src, dict):
        return {}
    out = {}
    for k in ('review_id', 'author_name', 'rating_makanan', 'rating_layanan', 'rating_suasana'):
        if src.get(k) is not None:
            out[k] = src[k]
    if 'has_photos' in src:
        out['has_photos'] = bool(src['has_photos'])
    return out


def _quote_completeness_score(q):
    """Jumlah sinyal rating/foto yang terisi pada satu kutipan (untuk urutan sekunder)."""
    n = 0
    if q.get('rating') is not None and q.get('rating') != '':
        n += 1
    for k in ('rating_layanan', 'rating_suasana', 'rating_makanan'):
        if q.get(k) is not None and q.get(k) != '':
            n += 1
    if q.get('has_photos'):
        n += 1
    return n


def _quote_llm_verdict(quote_text):
    """
    Verdict Evidence Verifier untuk satu kutipan bila sudah dinilai pada request ini
    (termasuk potongan kutipan yang dipotong ulang). None berarti belum dinilai,
    sehingga pemanggil memakai heuristik lama.
    """
    verdicts = _evidence_verdicts_var.get()
    if not verdicts:
        return None
    return lookup_evidence_verdict(verdicts, quote_text)


def _quote_has_unsuitability_phrase(quote_text):
    """True jika kutipan secara eksplisit menolak kecocokan (kurang/tidak disarankan)."""
    normalized = _normalize_keyword_phrase(quote_text)
    if not normalized:
        return False
    return any(phrase in normalized for phrase in rejection_phrases())


def _quote_llm_label(quote_text):
    """Label sentimen LLM: supporting | caveat | irrelevant, atau None bila belum dinilai."""
    verdict = _quote_llm_verdict(quote_text)
    if not isinstance(verdict, dict):
        return None
    label = str(verdict.get('label') or '').strip().lower()
    if label in ('supporting', 'caveat', 'irrelevant'):
        return label
    return None


def _quote_destination(quote_text, default):
    """
    Bucket kutipan: supporting | caveat | None (buang).
    Frasa ekstrem (kurang/tidak disarankan) selalu caveat, termasuk jika LLM
    sempat menandai supporting. Tanpa itu, verdict LLM menang.
    """
    if _quote_has_unsuitability_phrase(quote_text):
        return 'caveat'
    label = _quote_llm_label(quote_text)
    if label is None:
        return default
    if label == 'irrelevant':
        return None
    return label


def _quote_marker_key(quote_text):
    return clause_quote_key(str(quote_text or '').strip())


def _quote_is_caveat(quote_text, preference_keywords):
    """
    True bila kutipan tidak layak dipakai sebagai bukti kecocokan.

    Urutan:
      1. frasa ekstrem ("kurang/tidak disarankan") — selalu caveat
      2. verdict Evidence Verifier per kutipan (supporting / caveat / irrelevant)
    """
    _ = preference_keywords
    text = str(quote_text or '')
    if len(text.strip()) < _MIN_QUOTE_CHARS:
        return False
    if _quote_has_unsuitability_phrase(text):
        return True
    verifier_label = _quote_llm_label(text)
    if verifier_label is not None:
        return verifier_label in ('caveat', 'irrelevant')
    return False


def _apply_llm_verdicts_to_quote_groups(supporting, caveats):
    """
    Re-bucket kutipan modal menurut verdict Evidence Verifier.
    Tanpa verdict, bucket asal dipertahankan.
    """
    out_supporting = []
    out_caveats = []
    seen = set()

    def push(row, default_bucket):
        if not isinstance(row, dict):
            return
        quote = str(row.get('quote') or '').strip()
        if _quote_too_short(quote):
            return
        marker = clause_quote_key(quote)
        if not marker or marker in seen:
            return
        dest = _quote_destination(quote, default_bucket)
        if dest is None:
            return
        seen.add(marker)
        item = dict(row)
        item['quote'] = quote
        item['sentiment'] = dest
        verdict = _quote_llm_verdict(quote)
        if verdict is not None:
            item['sentiment_source'] = 'llm'
            item['sentiment_clause'] = verdict.get('clause') or ''
        if dest == 'caveat':
            out_caveats.append(item)
        else:
            out_supporting.append(item)

    for row in supporting or []:
        push(row, 'supporting')
    for row in caveats or []:
        push(row, 'caveat')
    return out_supporting, out_caveats


def _llm_extracted_quote_groups(evidence):
    """Grup kutipan dari hasil ekstraksi LLM (sudah dipilah), plus verdict Evidence Verifier."""
    supporting = [
        dict(row)
        for row in (evidence.get('modal_display_quotes') or [])
        if isinstance(row, dict) and str(row.get('quote') or '').strip()
    ]
    caveats = [
        dict(row)
        for row in (evidence.get('modal_caveat_quotes') or [])
        if isinstance(row, dict) and str(row.get('quote') or '').strip()
    ]
    return _apply_llm_verdicts_to_quote_groups(supporting, caveats)


def _has_reason(reason):
    return bool(reason and str(reason).strip())


def _matched_terms_reason(item, limit):
    terms = item.get('matched_terms') or []
    return ', '.join(str(t).strip() for t in terms[:limit] if str(t).strip())


def _modal_candidate_rows(evidence, pill_set):
    """Baris kutipan kandidat per sumber bukti, berurutan (belum didedup)."""
    for item in evidence.get('review_quotes') or []:
        pill = str(item.get('pill') or '').lower()
        if pill_set:
            if not (pill in pill_set or pill == 'search_keywords' or pill == 'semantic_match'):
                continue
        if _has_reason(item.get('reason')):
            yield item

    for item in evidence.get('positive_review_quotes') or []:
        reason = _matched_terms_reason(item, 4)
        if _has_reason(reason):
            yield {
                **item,
                'reason': reason,
                'pill_label': item.get('pill_label') or 'Ulasan pengguna',
            }

    for item in evidence.get('search_keyword_matches') or []:
        reason = _matched_terms_reason(item, 4)
        if _has_reason(reason):
            yield {**item, 'reason': reason, 'pill_label': 'Kecocokan kata kunci'}

    for item in evidence.get('semantic_matches') or []:
        reason = _matched_terms_reason(item, 3)
        if _has_reason(reason):
            yield {
                **item,
                'reason': f'mirip makna: {reason}',
                'pill_label': 'Makna serupa',
                'match_source': 'semantic',
            }

    # Bucket negatif hanya masuk sebagai catatan, dan hanya bila kutipannya memang
    # menyentuh keyword preferensi (bukan sekadar review berating rendah).
    for item in evidence.get('negative_review_quotes') or []:
        reason = _matched_terms_reason(item, 4)
        if _has_reason(reason):
            yield {
                **item,
                'reason': reason,
                'pill_label': item.get('pill_label') or 'Catatan pengguna',
            }


def _modal_quote_candidates(evidence, pills):
    """Kutipan kandidat modal tanpa duplikat klausa dan tanpa kutipan terlalu pendek."""
    pill_set = {str(p).strip().lower() for p in (pills or []) if str(p).strip()}
    seen = set()
    candidates = []
    for item in _modal_candidate_rows(evidence, pill_set):
        q = str(item.get('quote') or '').strip()
        if _quote_too_short(q):
            continue
        k = clause_quote_key(q)
        if not k or k in seen:
            continue
        seen.add(k)
        candidates.append(dict(item))
    return candidates


def _split_supporting_and_caveats(candidates, preference_keywords):
    """Pisahkan kutipan: bukti kecocokan vs catatan (memuat keluhan pada aspek preferensi)."""
    supporting = []
    caveats = []
    for item in _sort_quotes_for_modal_display(candidates):
        row = dict(item)
        verdict = _quote_llm_verdict(row.get('quote'))
        if verdict is not None:
            # Kutipan yang menurut LLM tidak membahas preferensi user sama sekali
            # dibuang: bukan bukti kecocokan, dan tidak layak jadi catatan.
            if str(verdict.get('label')) == 'irrelevant':
                continue
            row['sentiment_source'] = 'llm'
            row['sentiment_clause'] = verdict.get('clause') or ''
        if _quote_is_caveat(row.get('quote'), preference_keywords):
            row['sentiment'] = 'caveat'
            caveats.append(row)
        else:
            row['sentiment'] = 'supporting'
            supporting.append(row)
    return supporting, caveats


def _merge_metadata_caveats(evidence, supporting, caveats):
    """Tambahkan kutipan yang bertentangan dengan metadata sebagai catatan."""
    meta_caveats = []
    for item in evidence.get('metadata_contradiction_quotes') or []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        row['sentiment'] = 'caveat'
        row['source'] = row.get('source') or 'metadata_contradiction'
        meta_caveats.append(row)
    if meta_caveats:
        caveats = _merge_caveat_quote_rows(meta_caveats, caveats, limit=max(2, len(caveats) + 2))
        support_keys = {_quote_marker_key(row.get('quote')) for row in caveats}
        supporting = [
            row for row in supporting if _quote_marker_key(row.get('quote')) not in support_keys
        ]
    return supporting, caveats


def _collect_modal_quote_groups(evidence, pills, search_keywords=None):
    """
    Kumpulkan kutipan modal lalu pisahkan berdasarkan sentimen terhadap preferensi.

    Return: (supporting, caveats)
      - supporting: kutipan yang cocok preferensi TANPA keluhan pada aspek itu,
        dipakai sebagai "bukti kecocokan".
      - caveats: kutipan yang cocok preferensi tetapi memuat keluhan pada aspek itu,
        dipakai sebagai "catatan dari ulasan" (bukan bukti kecocokan).
    """
    if not evidence:
        return [], []
    if evidence.get('llm_extracted') and (evidence.get('modal_display_quotes') or []):
        return _llm_extracted_quote_groups(evidence)
    search_keywords = _light_keyword_phrase_list(
        search_keywords or evidence.get('search_keywords') or [],
    )
    preference_keywords = _preference_keywords_for_evidence(pills, search_keywords)
    candidates = _modal_quote_candidates(evidence, pills)
    supporting, caveats = _split_supporting_and_caveats(candidates, preference_keywords)
    return _merge_metadata_caveats(evidence, supporting, caveats)


def _build_modal_quote_summary_deterministic(shop_name, quotes, intent_phrase, evidence=None):
    """Fallback ringkasan modal (tanpa LLM)."""
    name = str(shop_name or 'Coffee shop ini').strip() or 'Coffee shop ini'
    if not quotes:
        # Jangan tampilkan pesan kosong-bukti; shop tanpa kutipan harus difilter dari output.
        return ''

    ev = evidence or {}
    reasons = []
    for q in quotes:
        r = str(q.get('reason') or '').strip()
        if r and r not in reasons:
            reasons.append(r)
        if len(reasons) >= 3:
            break
    themes = ', '.join(reasons[:2]) if reasons else 'pengalaman pengunjung'

    nums = []
    for q in quotes:
        try:
            if q.get('rating') is not None and q.get('rating') != '':
                nums.append(float(q['rating']))
        except (TypeError, ValueError):
            continue
    detail_parts = []
    avg_user_rating = ev.get('avg_user_rating')
    review_count = _safe_float(ev.get('review_count'))
    if avg_user_rating is not None:
        line = f'Rata-rata rating pengguna {float(avg_user_rating):.1f}/5'
        if review_count:
            line += f' dari {int(review_count)} ulasan'
        detail_parts.append(line)
    elif nums:
        detail_parts.append(f'Rata-rata rating pada kutipan di atas {sum(nums) / len(nums):.1f}/5')

    category_bits = []
    for key, label in (('suasana', 'suasana'), ('layanan', 'layanan'), ('makanan', 'makanan')):
        value = (ev.get('category_ratings') or {}).get(key)
        if value is not None:
            category_bits.append(f'{label} {float(value):.1f}')
    if category_bits:
        detail_parts.append('penilaian ' + ', '.join(category_bits))

    detail_line = (' ' + '; '.join(detail_parts) + '.') if detail_parts else ''

    ctx = str(intent_phrase or '').strip()
    if ctx:
        body = (
            f'{name} menurut ulasan pengunjung relevan untuk {ctx}, terkait {themes}.{detail_line}'
        )
        return _normalize_whitespace(body)
    body = f'Pengunjung menyoroti {themes} tentang {name}.{detail_line}'
    return _normalize_whitespace(body)


def _relevant_quote_lines_for_prompt(evidence, *, limit=6, char_limit=260):
    """
    Baris kutipan review yang paling relevan dengan konteks preferensi user.
    Urutan sumber mengikuti kekuatan bukti: kutipan modal (sudah tersaring),
    lalu match keyword pencarian, lalu kutipan positif umum.
    """
    ev = evidence or {}
    lines = []
    seen = set()
    for key in (
        'modal_display_quotes',
        'search_keyword_matches',
        'review_quotes',
        'positive_review_quotes',
    ):
        for row in ev.get(key) or []:
            if len(lines) >= limit:
                return lines
            if not isinstance(row, dict):
                continue
            text = _normalize_whitespace(str(row.get('quote') or row.get('text') or ''))
            if _quote_too_short(text):
                continue
            dedupe = clause_quote_key(text)
            if not dedupe or dedupe in seen:
                continue
            seen.add(dedupe)
            rating = row.get('rating')
            rating_text = str(rating) if rating not in (None, '') else '?'
            reason = _normalize_whitespace(str(row.get('reason') or ''))
            if not reason:
                terms = [
                    str(t).strip()
                    for t in (row.get('matched_terms') or row.get('keywords') or [])
                    if str(t).strip()
                ]
                reason = ', '.join(terms[:4])
            suffix = f' | relevan karena: {reason}' if reason else ''
            lines.append(
                f'  - (rating {rating_text}) "{_truncate_evidence_text(text, char_limit)}"{suffix}'
            )
    return lines


def _modal_stats_lines(pill_stats):
    """Baris prompt: seberapa sering tiap pill dibahas ulasan (+ rata-rata kategori)."""
    stats_lines = []
    for item in pill_stats[:6]:
        if not isinstance(item, dict):
            continue
        label = str(item.get('pill_label') or item.get('pill') or '').strip() or 'konteks'
        hits = item.get('keyword_review_hits')
        cat_field = item.get('category_field')
        cat_avg = item.get('category_avg')
        line = f'  - {label}: {hits} ulasan menyebut kata terkait'
        if cat_field and cat_avg is not None:
            line += f', rata-rata {cat_field} {cat_avg}/5'
        stats_lines.append(line)
    return stats_lines or ['  - (tidak ada statistik pill)']


def _modal_facility_lines(ev):
    """Baris prompt: sinyal tab fasilitas Google dan jam operasional."""
    facilities_tab = ev.get('facilities_tab_intent') or ev.get('facilities_tab') or {}
    facility_lines = []
    for key, label in (
        ('popular_for', 'Populer untuk'),
        ('highlights', 'Keunggulan'),
        ('atmosphere', 'Suasana'),
    ):
        values = facilities_tab.get(key) or []
        if values:
            facility_lines.append(f'  - {label}: {", ".join(str(v) for v in values[:6])}')
    if facility_lines and bool(ev.get('facilities_intent_aligned')):
        facility_lines.append('  - (sinyal fasilitas di atas selaras dengan preferensi user)')
    if not facility_lines:
        facility_lines = ['  - (tidak ada sinyal fasilitas tab)']
    hours = str(ev.get('opening_hours_display') or '').strip()
    if hours:
        facility_lines.append(f'  - Jam operasional toko (database): {hours}')
    return facility_lines


def _modal_summary_prompt(name, intent_phrase, ev, pills, search_keywords):
    """Prompt ringkasan modal satu toko: profil, statistik pill, fasilitas, kutipan."""
    ctx = str(intent_phrase or '').strip() or 'preferensi umum'
    keyword_line = ', '.join(_light_keyword_phrase_list(search_keywords or [])) or 'tidak ada'
    profile_lines = _shop_profile_lines_for_prompt({}, ev, pills=pills) or [
        '  - (tidak ada data rating)'
    ]
    stats_lines = _modal_stats_lines(ev.get('pill_stats') or [])
    facility_lines = _modal_facility_lines(ev)

    # Bukti kecocokan dan keluhan dipisah: kutipan yang memuat keluhan pada aspek
    # preferensi tidak boleh jadi alasan merekomendasikan.
    supporting_source = (
        {'modal_display_quotes': ev.get('modal_display_quotes') or []}
        if ev.get('modal_display_quotes')
        else ev
    )
    quote_lines = _relevant_quote_lines_for_prompt(supporting_source, limit=6, char_limit=300)
    if not quote_lines:
        quote_lines = ['  - (tidak ada kutipan review yang bisa diringkas)']

    prompt = f"""Anda meringkas ulasan SATU coffee shop secara objektif (orang ketiga).
Tulis 1 paragraf 3-4 kalimat padat berdasarkan kutipan di bawah. Jangan menyalin kata saya/aku/kami.

Syarat:
- Kalimat pertama: nama {name} + kebutuhan "{ctx}" hanya jika kutipan mendukung
- 1-2 detail konkret dari kutipan (bukan hanya nyaman/cozy)
- Satu paragraf, tanpa markdown, tanpa mengarang fakta

Nama coffee shop: {name}
Kebutuhan user: {ctx}
Keyword intent: {keyword_line}
Pill preferensi: {', '.join(pills or []) if pills else 'tidak ada'}

Profil dari database:
{chr(10).join(profile_lines)}

Seberapa sering konteks ini dibahas:
{chr(10).join(stats_lines)}

Sinyal fasilitas:
{chr(10).join(facility_lines)}

Kutipan ulasan paling relevan dengan konteks:
{chr(10).join(quote_lines)}"""
    return _compact_prompt_block(prompt, 5600)


def _clean_modal_summary(raw):
    """Paragraf natural dari keluaran LLM (maks 4 kalimat); None bila tidak layak pakai."""
    summary = _normalize_whitespace(str(raw or ''))
    if summary.startswith('```'):
        summary = re.sub(r'^```[a-zA-Z]*\s*', '', summary).strip()
        summary = re.sub(r'\s*```$', '', summary).strip()
    # Prompt modal tidak lagi mewajibkan format label; cukup validasi teks natural.
    if not summary:
        return None
    lowered = summary.lower()
    if lowered.startswith('{') or lowered.startswith('[') or '```' in summary or 'json' in lowered:
        return None
    sentence_parts = [part.strip() for part in re.split(r'(?<=[.!?])\s+', summary) if part.strip()]
    if not sentence_parts:
        return None
    if len(sentence_parts) > 4:
        summary = ' '.join(sentence_parts[:4]).strip()
        if summary and summary[-1] not in '.!?':
            summary += '.'
    return summary


def _build_modal_quote_summary(
    shop_name, quotes, intent_phrase, evidence=None, pills=None, search_keywords=None
):
    """
    Ringkasan modal berbasis chat completion dari evidence review yang tersedia.
    Fallback ke ringkasan deterministik saat LLM tidak tersedia / gagal.
    """
    name = str(shop_name or 'Coffee shop ini').strip() or 'Coffee shop ini'
    ev = evidence or {}
    fallback_summary = _build_modal_quote_summary_deterministic(
        name, quotes, intent_phrase, evidence=ev
    )

    if not llm_is_available():
        LOG_RECOMMEND.warning(f'Modal quote summary: LLM off, fallback ({name})')
        return fallback_summary

    LOG_RECOMMEND.info(f"Modal quote summary: panggil LLM untuk '{name}'...")
    modal_t0 = time.perf_counter()
    prompt = _modal_summary_prompt(name, intent_phrase, ev, pills, search_keywords)

    try:
        raw = llm_chat_completions_create(
            messages=[
                {
                    'role': 'system',
                    'content': (
                        'Anda merangkum SATU coffee shop dari ulasan. '
                        'Orang ketiga, 3-4 kalimat padat, hanya fakta dari data kutipan.'
                    ),
                },
                {'role': 'user', 'content': prompt},
            ],
            max_tokens=400,
            temperature=0.4,
        )
        summary = _clean_modal_summary(raw)
        if summary is None:
            return fallback_summary
        LOG_RECOMMEND.info(
            f"Modal quote summary: OK '{name}' "
            f'({round((time.perf_counter() - modal_t0) * 1000, 1)} ms)'
        )
        return summary
    except Exception as err:
        LOG_RECOMMEND.warning(f'Modal quote summary LLM fallback triggered ({name}): {err}')
        return fallback_summary


_INTENT_OPENING_MAX_TOKENS = 512
# Prompt mewajibkan awalan ini; keluaran lain (bahasa Inggris, serpihan) dianggap gagal.
_INTENT_OPENING_PREFIX_RE = re.compile(r'^Anda\s+(?:sedang\s+)?mencari\b')


def _build_user_intent_opening_deterministic(pill_labels, raw_query, search_keywords):
    """Kalimat pembuka tanpa LLM dari pill/kueri/keyword yang sudah terdeteksi."""
    labels = [str(x).strip() for x in (pill_labels or []) if str(x).strip()]
    query = _normalize_whitespace(str(raw_query or '').strip())
    if labels:
        needs = ' dan '.join(labels[:3])
        return f'Anda sedang mencari coffee shop yang cocok untuk {needs}.'
    if query:
        return f'Anda sedang mencari coffee shop dengan kebutuhan: "{query[:160]}".'
    kws = _light_keyword_phrase_list(search_keywords or [])[:3]
    if kws:
        return f'Anda sedang mencari coffee shop terkait {", ".join(kws)}.'
    return ''


def _build_user_intent_opening(pill_labels, raw_query, search_keywords):
    """
    Satu kalimat pembuka modal: apa yang diinginkan user menurut pemahaman LLM.
    Fallback deterministik bila LLM mati/gagal atau keluaran tidak valid.
    """
    fallback = _build_user_intent_opening_deterministic(pill_labels, raw_query, search_keywords)
    if not fallback or not llm_is_available():
        return fallback

    labels = [str(x).strip() for x in (pill_labels or []) if str(x).strip()]
    keyword_line = ', '.join(_light_keyword_phrase_list(search_keywords or [])) or 'tidak ada'
    prompt = f"""Tulis TEPAT 1 kalimat bahasa Indonesia yang menjelaskan apa yang sedang dicari pengguna coffee shop, sebagaimana Anda pahami.

Syarat:
- Diawali "Anda mencari" atau "Anda sedang mencari"
- Rangkum kebutuhan inti secara natural, maksimal 25 kata
- Hanya gunakan informasi di bawah; jangan menambah kebutuhan baru, jangan sebut nama toko
- Tanpa markdown, tanpa tanda kutip pembuka/penutup

Pill preferensi: {', '.join(labels) if labels else 'tidak ada'}
Kueri bebas pengguna: {_normalize_whitespace(str(raw_query or ''))[:300] or 'tidak ada'}
Kata kunci terdeteksi: {keyword_line}"""
    try:
        raw = llm_chat_completions_create(
            messages=[
                {
                    'role': 'system',
                    'content': 'Anda merumuskan maksud pencarian pengguna dalam 1 kalimat singkat.',
                },
                {'role': 'user', 'content': prompt},
            ],
            # Model Gemini "thinking" menghitung token penalaran ke max_tokens; 80 token
            # membuat jawaban terpotong jadi serpihan ("natural summary of.").
            max_tokens=_INTENT_OPENING_MAX_TOKENS,
            temperature=0.2,
            usage_stage='intent_opening',
        )
        if get_last_llm_finish_reason() == 'length':
            return fallback
        line = _normalize_whitespace(str(raw or '')).strip().strip('"').strip()
        if line.startswith('```') or '```' in line or line[:1] in '{[':
            return fallback
        parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', line) if p.strip()]
        if not parts:
            return fallback
        line = parts[0]
        if len(line) < 12 or len(line) > 260:
            return fallback
        if not _INTENT_OPENING_PREFIX_RE.match(line):
            return fallback
        if line[-1] not in '.!?':
            line += '.'
        return line
    except Exception as err:
        LOG_RECOMMEND.warning(f'User intent opening LLM fallback: {err}')
        return fallback


def _attach_modal_evidence_to_supporting(
    evidence,
    shop_name,
    pills,
    search_keywords=None,
    activity_matcher=None,
    activity_tokens=None,
):
    """Salin evidence dan tambah modal_display_quotes, modal_caveat_quotes, modal_quote_summary."""
    from recommendation.quote_snippet import normalize_evidence_quotes_for_modal

    ev = normalize_evidence_quotes_for_modal(
        evidence,
        pills=pills,
        search_keywords=search_keywords,
        activity_matcher=activity_matcher,
        activity_tokens=activity_tokens,
    )
    if ev.get('llm_extracted') and (ev.get('modal_display_quotes') or []):
        if COFIND_MODAL_QUOTE_LLM and not ev.get('modal_quote_summary'):
            pill_labels = [PILL_LABELS.get(p, p) for p in (pills or [])]
            intent_phrase = ' dan '.join(pill_labels[:3]) if pill_labels else ''
            ev['modal_quote_summary'] = _build_modal_quote_summary(
                shop_name,
                ev.get('modal_display_quotes') or [],
                intent_phrase,
                evidence=ev,
                pills=pills,
                search_keywords=search_keywords,
            )
        else:
            ev.setdefault('modal_quote_summary', '')
        return ev

    quotes = list(ev.get('modal_display_quotes') or [])[:3]
    if not quotes:
        quotes = list(ev.get('review_quotes') or [])[:3]
    ev['modal_display_quotes'] = quotes
    ev['modal_caveat_quotes'] = list(ev.get('modal_caveat_quotes') or [])[:2]
    pill_labels = [PILL_LABELS.get(p, p) for p in (pills or [])]
    intent_phrase = ' dan '.join(pill_labels[:3]) if pill_labels else ''
    # Opsional via COFIND_MODAL_QUOTE_LLM=true. Saat mati, biarkan kosong supaya modal
    # memakai `explanation` (ringkasan LLM berbasis seluruh korpus review) yang jauh
    # lebih informatif ketimbang kalimat template deterministik.
    if COFIND_MODAL_QUOTE_LLM:
        ev['modal_quote_summary'] = _build_modal_quote_summary(
            shop_name,
            quotes,
            intent_phrase,
            evidence=ev,
            pills=pills,
            search_keywords=search_keywords,
        )
    else:
        ev['modal_quote_summary'] = ''
    return normalize_evidence_quotes_for_modal(
        ev,
        pills=pills,
        search_keywords=search_keywords,
        activity_matcher=activity_matcher,
        activity_tokens=activity_tokens,
    )


def _quote_has_activity_or_semantic_link(row, pills, search_keywords=None):
    """True jika kutipan terhubung ke aktivitas atau gerbang makna."""
    if not isinstance(row, dict):
        return False
    pill = str(row.get('pill') or '').strip().lower()
    if row.get('match_source') == 'semantic' or pill == 'semantic_match':
        return True
    if row.get('llm_extracted') or row.get('supporting_index'):
        return True
    activity_pills, _ = _split_preference_pills(pills)
    activity_set = {str(p).strip().lower() for p in activity_pills if p}
    if pill and pill in activity_set:
        return True
    if row.get('matched_terms'):
        return True
    text = str(row.get('quote') or '')
    keywords = _preference_keywords_for_evidence(activity_pills or pills, search_keywords)
    return any(_matches_keyword_phrase(text, keyword) for keyword in keywords)


def _quote_texts_for_coverage(shop):
    """Korpus teks untuk coverage: semua kutipan evidence + teks review profil."""
    seen = set()
    texts = []

    def _add(raw):
        text = str(raw or '').strip()
        if len(text) < 6:
            return
        key = text[:180].lower()
        if key in seen:
            return
        seen.add(key)
        texts.append(text)

    for chunk in _iter_shop_quote_texts(shop):
        _add(chunk)
    profile = shop.get('profile') if isinstance(shop.get('profile'), dict) else {}
    for review in profile.get('reviews') or []:
        if isinstance(review, dict):
            _add(review.get('text') or review.get('review_text') or review.get('body'))
    return texts
