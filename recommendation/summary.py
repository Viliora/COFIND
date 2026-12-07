"""Ringkasan per toko: panggilan LLM, Claim Verifier, dan fallback deterministik."""

from __future__ import annotations

import contextvars
import re
import time

from generation.llm import (
    get_last_llm_finish_reason,
    get_llm_run_route,
    llm_chat_completions_create_with_usage,
)
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS
from recommendation.config import (
    COFIND_DEV_LLM_STRICT,
    COFIND_RECOMMEND_VERBOSE,
    COFIND_SUMMARY_DEBUG_LOG,
    COFIND_SUMMARY_GEMINI_RETRY,
    COFIND_SUMMARY_GEMINI_SINGLE_SHOT,
    LOG_RECOMMEND,
)
from recommendation.evidence import (
    _matched_terms_for_pill,
    _pills_matching_review_text,
)
from recommendation.llm_io import (
    _llm_ready_for_recommend_run,
)
from recommendation.quotes import (
    _collect_modal_quote_groups,
    _quote_has_unsuitability_phrase,
)
from recommendation.summary_parse import (
    _coerce_step5_response,
    _finalize_summary_parts,
    _invalid_llm_summary_reason,
    _join_narrative_summary_parts,
    _summary_sentence_count,
)
from recommendation.summary_prompt import (
    _step5_summary_system_message,
    _summary_llm_call_kwargs,
    _summary_use_gemini,
    _summary_user_prompt_for_shop,
    _user_need_coverage_prompt_lines,
)
from recommendation.text import (
    _join_indonesian_topics,
    _light_keyword_phrase_list,
    _normalize_whitespace,
    _plain_pill_label,
    _split_preference_pills,
)
from retrieval.hybrid import (
    text_has_activity_signal,
    text_matches_tokens,
    text_rejects_requested_activity,
)


def _topic_labels_for_shop_summary(pills, pill_stats, quote_text=None):
    """
    Label topik (huruf kecil) untuk kalimat ringkasan: gabungan statistik per pill
    dan bukti langsung di kutipan — agar satu review yang menyebut musholla + wifi
    tetap menonjolkan ruang ibadah dan wifi bila keduanya dipilih user.
    """
    pill_list = pills or []
    pill_set = set(pill_list)
    from_stats = {
        s['pill']
        for s in (pill_stats or [])
        if s.get('keyword_review_hits', 0) > 0 and s.get('pill') in pill_set
    }
    from_quote = _pills_matching_review_text(quote_text or '', pill_list)
    combined = (from_stats | from_quote) & pill_set
    ordered_pills = [p for p in pill_list if p in combined]
    # Awalan label UI dibuang ("Ada musholla" → "musholla") supaya frasa tetap wajar
    # saat disisipkan ke kalimat "cocok untuk ...".
    return [_plain_pill_label(PILL_LABELS.get(p, p)) for p in ordered_pills]


def _third_person_review_snippet(quote, *, limit=140):
    """Parafrase ringan: buang kata orang pertama, potong agar tidak menyalin ulasan utuh."""
    snippet = _normalize_whitespace(quote or '')
    if not snippet:
        return ''
    snippet = re.sub(
        r'\b(saya|aku|kami|gue|gw)\b',
        'pengunjung',
        snippet,
        flags=re.I,
    )
    if len(snippet) > limit:
        snippet = snippet[: limit - 1].rstrip() + '…'
    return snippet


def _build_review_summary_deterministic(shop, pills, search_keywords=None, user_intent_line=None):
    """Fallback summary (tanpa LLM) — paragraf naratif berbasis review."""
    need_evidence = (shop.get('evidence') or {}).get('need_evidence') or []
    if need_evidence:
        # Dengan need: paragraf dari verdict data per need, tanpa token retrieval.
        from generation.need_evidence import deterministic_need_paragraph

        return deterministic_need_paragraph(
            shop.get('name') or '',
            need_evidence,
            avg_rating=(shop.get('evidence') or {}).get('avg_user_rating'),
        )
    # Kalimat pembuka hanya menyebut pill yang punya bukti di kutipan.
    detail = shop.get('score_detail') or {}
    covered_pills = detail.get('covered_pills')
    topic_pills = (
        [p for p in pills if p in covered_pills] if covered_pills is not None else list(pills or [])
    )
    pill_labels = [_plain_pill_label(PILL_LABELS.get(p, p)) for p in topic_pills]
    evidence = shop.get('evidence') or {}
    review_count = evidence.get('review_count') or shop.get('profile', {}).get('review_count', 0)
    pill_stats = evidence.get('pill_stats') or []
    review_quotes = evidence.get('review_quotes') or []
    positive_quotes = evidence.get('positive_review_quotes') or []
    avg = evidence.get('avg_user_rating')
    supporting_quotes, _caveat_quotes = _collect_modal_quote_groups(
        evidence,
        pills,
        search_keywords=evidence.get('search_keywords'),
    )

    top_signal = None
    if any(s.get('keyword_review_hits') for s in pill_stats):
        top_signal = max(pill_stats, key=lambda s: s.get('keyword_review_hits', 0))

    first_quote = (
        (supporting_quotes[0] if supporting_quotes else None)
        or (positive_quotes[0] if positive_quotes else None)
        or (review_quotes[0] if review_quotes else None)
    )
    quote_blob_for_topics = ' '.join(
        (q.get('quote') or '').strip()
        for q in (review_quotes or [])[:3]
        if (q.get('quote') or '').strip()
    )
    topics_phrase = _join_indonesian_topics(
        _topic_labels_for_shop_summary(topic_pills, pill_stats, quote_blob_for_topics)
    )
    if not topics_phrase and top_signal and top_signal['pill_label'].lower() in pill_labels:
        topics_phrase = top_signal['pill_label'].lower()
    if not topics_phrase and pill_labels:
        topics_phrase = _join_indonesian_topics(pill_labels)

    need_lines = _user_need_coverage_prompt_lines(shop, pills, search_keywords)
    uncovered_fragments = []
    proven_fragments = []
    for line in need_lines:
        fragment = line.split(':', 1)[-1].strip()
        if 'BELUM terbukti' in line:
            uncovered_fragments.append(fragment)
        elif 'TERBUKTI' in line:
            proven_fragments.append(fragment)
    intro_uses_proven = False
    if not topics_phrase and not pills and proven_fragments:
        topics_phrase = ', '.join(proven_fragments)
        intro_uses_proven = True

    shop_name = shop.get('name') or 'Coffee shop ini'
    if topics_phrase:
        intro = f'{shop_name} menurut ulasan pengunjung relevan untuk {topics_phrase}'
    else:
        intro = f'{shop_name} dibahas pengunjung dalam ulasan yang ada'
    if avg is not None:
        intro += f', dengan rata-rata rating {avg:.1f}/5'
    elif review_count:
        intro += f' dari {review_count} ulasan pengguna'
    intro += '.'

    snippet = _third_person_review_snippet(
        (first_quote or {}).get('quote') if first_quote else '',
    )
    if snippet:
        strength = f'Pengunjung menyoroti detail konkret, antara lain {snippet}.'
    elif top_signal:
        strength = f'Ulasan cukup sering menyinggung aspek {top_signal["pill_label"].lower()}.'
    else:
        strength = 'Detail fasilitas atau suasana yang spesifik masih terbatas di ulasan.'

    parts = [intro, strength]
    if proven_fragments and not intro_uses_proven:
        parts.append(f'Beberapa ulasan juga menyinggung soal {", ".join(proven_fragments)}.')
    if uncovered_fragments:
        joined = ', '.join(uncovered_fragments)
        parts.append(
            f'Sayangnya belum ada ulasan yang menyebut soal {joined}, jadi belum bisa '
            'dipastikan ada atau tidak.'
        )

    return _join_narrative_summary_parts(*parts)


def _make_query_support_predicate(pills, search_keywords, activity_matcher, activity_tokens):
    """
    Predikat klausa ulasan yang MENDUKUNG kueri pengguna: menyebut aktivitas, fasilitas
    (pill), atau kata kunci kueri, dan tidak menolaknya. Dipakai untuk memutuskan potongan
    ringkasan mana yang boleh bergaris bawah sebagai bukti.
    """
    facility_pills = [p for p in (pills or []) if p in FACILITY_ATTRIBUTE_PILLS]
    keywords = [str(k) for k in (search_keywords or []) if str(k).strip()]
    activity_matcher = activity_matcher if isinstance(activity_matcher, dict) else {}

    def _predicate(clause):
        clause = str(clause or '').strip()
        if not clause:
            return False
        if text_rejects_requested_activity(clause, activity_matcher, activity_tokens):
            return False
        if _quote_has_unsuitability_phrase(clause):
            return False
        if activity_matcher.get('pills') and text_has_activity_signal(clause, activity_matcher):
            return True
        if activity_tokens and text_matches_tokens(clause, activity_tokens):
            return True
        if any(_matched_terms_for_pill(clause, pill) for pill in facility_pills):
            return True
        return bool(keywords) and text_matches_tokens(clause, keywords)

    return _predicate


def _merge_citation_stats(total, shop, part):
    """Akumulasi statistik cek sitasi per toko ke telemetri request."""
    method = (part or {}).get('method')
    if not method or method == 'off':
        return
    total['shops'] += 1
    if method == 'legacy':
        total['legacy_shops'] += 1
        return
    for key in ('sentences', 'kept', 'dropped', 'absence_sentences', 'embedding_checks'):
        total[key] += int(part.get(key) or 0)
    for reason, count in (part.get('reasons') or {}).items():
        total['reasons'][reason] = total['reasons'].get(reason, 0) + int(count or 0)
    total['per_shop'].append(
        {
            'place_id': shop.get('place_id'),
            'name': shop.get('name'),
            'sentences': part.get('sentences'),
            'dropped': part.get('dropped'),
            'dropped_texts': part.get('dropped_texts') or [],
        }
    )


def _verify_summary_claims(top_shops, summaries_by_pid):
    """
    Claim Verifier: buang kalimat yang tidak didukung kutipan ulasan yang di-retrieve.

    Berjalan paralel per toko setelah ringkasan jadi; prompt dan temperatur ringkasan
    tidak disentuh, kalimat yang lolos tidak ditulis ulang.
    """
    from generation.claim_verifier import (
        claim_verifier_enabled,
        quote_only_summary,
        verifier_context_quotes,
        verify_summary,
    )

    agg = {
        'enabled': claim_verifier_enabled(),
        'shops': 0,
        'checked': 0,
        'dropped': 0,
        'trimmed': 0,
        'fallback_lexical': 0,
        'fallback_quote_only': 0,
        'ms': 0.0,
        'per_shop': [],
    }
    if not agg['enabled'] or not top_shops:
        return summaries_by_pid, agg

    t0 = time.perf_counter()

    def _one(shop):
        evidence = shop.get('evidence')
        quotes = verifier_context_quotes(evidence or {})
        if isinstance(evidence, dict):
            # Bekukan konteks: export RAGAS menilai daftar kutipan yang persis sama.
            evidence['faithfulness_contexts'] = list(quotes)
        summary = summaries_by_pid.get(shop['place_id']) or ''
        kept, stats = verify_summary(summary, quotes, shop.get('name') or '')
        used_fallback = False
        if not kept and summary:
            kept = quote_only_summary(quotes, shop.get('name') or '')
            used_fallback = bool(kept)
        return shop, kept, stats, used_fallback

    out = dict(summaries_by_pid)
    from concurrent.futures import ThreadPoolExecutor

    workers = max(1, min(3, len(top_shops)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(
            pool.map(
                lambda s: contextvars.copy_context().run(_one, s),
                top_shops,
            )
        )
    for shop, kept, stats, used_fallback in results:
        out[shop['place_id']] = kept
        agg['shops'] += 1
        agg['checked'] += stats.get('checked', 0)
        agg['dropped'] += stats.get('dropped', 0)
        agg['trimmed'] += stats.get('trimmed', 0)
        agg['fallback_lexical'] += int(stats.get('method') == 'lexical_fallback')
        agg['fallback_quote_only'] += int(used_fallback)
        agg['per_shop'].append(
            {
                'place_id': shop['place_id'],
                'name': shop.get('name'),
                'method': stats.get('method'),
                'checked': stats.get('checked', 0),
                'dropped': stats.get('dropped', 0),
                'trimmed': stats.get('trimmed', 0),
                'dropped_sentences': stats.get('dropped_sentences', []),
                'trimmed_sentences': stats.get('trimmed_sentences', []),
                'quote_only_fallback': used_fallback,
            }
        )
        if stats.get('dropped') or stats.get('trimmed'):
            LOG_RECOMMEND.info(
                f'ClaimVerifier: {shop.get("name")} buang {stats["dropped"]}, '
                f'pangkas {stats.get("trimmed", 0)} dari {stats["checked"]} kalimat '
                f'({stats.get("method")})'
            )
    agg['ms'] = round((time.perf_counter() - t0) * 1000, 1)
    return out, agg


def _log_summary_llm_response(shop_name, raw, *, usage=None, label=''):
    """Log ringkas respons summary (tanpa dump penuh ke prod verbose)."""
    if not (COFIND_SUMMARY_DEBUG_LOG or COFIND_RECOMMEND_VERBOSE):
        return
    finish = get_last_llm_finish_reason()
    usage_bits = ''
    if usage:
        usage_bits = (
            f' completion_tokens={usage.get("completion_tokens", 0)}'
            f' total_tokens={usage.get("total_tokens", 0)}'
        )
    preview = re.sub(r'\s+', ' ', str(raw or '')).strip()[:220]
    tag = f' {label}' if label else ''
    LOG_RECOMMEND.info(
        f'Summary debug{tag} {shop_name}: finish_reason={finish!r}{usage_bits} '
        f'raw_chars={len(str(raw or ""))} preview={preview!r}'
    )


def _apply_citation_check(shop, summary, llm_needs, sentences):
    """
    Cek sitasi deterministik (pengganti Claim Verifier LLM): buang kalimat yang tidak
    tertelusur ke klausa bukti. Return (paragraf, statistik). Format tanpa `sentences`
    hanya dicatat (method=legacy), tidak dibuang.
    """
    evidence = shop.get('evidence') if isinstance(shop.get('evidence'), dict) else {}
    need_evidence = evidence.get('need_evidence') or []
    if not need_evidence:
        return summary, {'method': 'off'}
    if not sentences:
        return summary, {'method': 'legacy', 'sentences': _summary_sentence_count(summary or '')}
    from generation.need_evidence import check_sentence_citations, validate_need_verdicts

    verdicts, _ = validate_need_verdicts(llm_needs, need_evidence)
    kept, stats = check_sentence_citations(
        sentences,
        need_evidence,
        verdicts,
        shop_name=shop.get('name') or '',
        extra_context=evidence.get('summary_profile_lines') or [],
    )
    if stats.get('dropped'):
        LOG_RECOMMEND.info(
            f'Citation check {shop.get("name")}: buang {stats["dropped"]}/{stats["sentences"]} '
            f'kalimat {stats.get("dropped_texts")}'
        )
    return ' '.join(kept).strip(), stats


def _citation_reject_reason(stats):
    """Retry bila kalimat pembuka dibuang atau >1/3 kalimat tidak bersitasi valid."""
    if not stats or stats.get('method') != 'citation' or not stats.get('dropped'):
        return None
    total = int(stats.get('sentences') or 0)
    if not stats.get('opening_dropped') and int(stats['dropped']) * 3 <= total:
        return None
    dropped = '; '.join(stats.get('dropped_texts') or [])[:400]
    return (
        'ada kalimat yang tidak didukung klausa yang dirujuk dan dibuang sistem '
        f'({dropped}). Setiap kalimat harus berasal dari klausa ber-ID yang dirujuknya'
    )


def _summary_llm_messages(prompt, *, strict_json, for_gemini):
    """Pesan chat (system + user) untuk ringkasan satu toko."""
    return [
        {
            'role': 'system',
            'content': _step5_summary_system_message(
                strict_json=strict_json,
                for_gemini=for_gemini,
            ),
        },
        {'role': 'user', 'content': prompt},
    ]


def _parse_summary_response(shop, raw):
    """Keluaran LLM → (paragraf setelah cek sitasi, verdict need LLM, statistik sitasi)."""
    summary, llm_needs, sentences = _coerce_step5_response(raw, shop)
    summary, citation_stats = _apply_citation_check(shop, summary, llm_needs, sentences)
    return summary, llm_needs, citation_stats


def _summary_retry_budget(prefer_gemini, gemini_single_shot):
    """Jumlah retry Gemini yang diizinkan menurut flag env."""
    if gemini_single_shot:
        return 0
    if prefer_gemini and COFIND_SUMMARY_GEMINI_RETRY:
        return 2
    if COFIND_SUMMARY_GEMINI_RETRY:
        return 1
    return 0


def _retry_summary_with_gemini(
    shop, pills, search_keywords, intent_line, summary_framing, reason, attempt
):
    """Minta ulang ringkasan ke Gemini dengan alasan penolakan sebelumnya di prompt."""
    LOG_RECOMMEND.info(f'Summary retry Gemini #{attempt} untuk {shop.get("name")}: {reason}')
    retry_prompt = _summary_user_prompt_for_shop(
        shop,
        pills,
        search_keywords,
        intent_line,
        prefer_gemini=True,
        reject_reason=reason,
        summary_framing=summary_framing,
    )
    retry_kw = _summary_llm_call_kwargs(
        strict_json=True,
        quality_boost=True,
        prefer_gemini=True,
    )
    raw_retry, usage_retry = llm_chat_completions_create_with_usage(
        messages=_summary_llm_messages(retry_prompt, strict_json=True, for_gemini=True),
        **retry_kw,
    )
    _log_summary_llm_response(
        shop.get('name'),
        raw_retry,
        usage=usage_retry,
        label=f'retry{attempt}',
    )
    summary, llm_needs, citation_stats = _parse_summary_response(shop, raw_retry)
    citation_stats['retries'] = attempt
    return summary, llm_needs, citation_stats


def _llm_summary_for_one_shop(
    shop,
    pills,
    search_keywords,
    intent_line,
    all_shops,
    summary_route_mode=None,
    summary_framing=None,
):
    """Satu panggilan LLM untuk satu toko. Kembalikan teks summary atau None."""
    prefer_gemini = _summary_use_gemini(summary_route_mode)
    gemini_single_shot = prefer_gemini and COFIND_SUMMARY_GEMINI_SINGLE_SHOT
    prompt = _summary_user_prompt_for_shop(
        shop,
        pills,
        search_keywords,
        intent_line,
        prefer_gemini=prefer_gemini,
        summary_framing=summary_framing,
    )
    LOG_RECOMMEND.info(
        f'Summary: kirim {shop.get("name")} '
        f'(prompt_chars={len(prompt)}, gemini_route={prefer_gemini}, '
        f'single_shot={gemini_single_shot}, route_mode={summary_route_mode})...'
    )
    t0 = time.perf_counter()
    try:
        call_kw = _summary_llm_call_kwargs(
            strict_json=prefer_gemini,
            quality_boost=prefer_gemini,
            prefer_gemini=prefer_gemini,
        )
        if prefer_gemini:
            call_kw['usage_stage'] = 'summary'
        raw, usage = llm_chat_completions_create_with_usage(
            messages=_summary_llm_messages(prompt, strict_json=False, for_gemini=prefer_gemini),
            **call_kw,
        )
        LOG_RECOMMEND.info(
            f'Summary: {shop.get("name")} siap '
            f'({round((time.perf_counter() - t0) * 1000, 1)} ms, '
            f'raw_chars={len(str(raw or ""))})'
        )
        _log_summary_llm_response(shop.get('name'), raw, usage=usage, label='initial')
        summary, llm_needs, citation_stats = _parse_summary_response(shop, raw)
        reason = _invalid_llm_summary_reason(summary, shop, all_shops) or _citation_reject_reason(
            citation_stats
        )
        if not summary and raw:
            LOG_RECOMMEND.info(
                f'Summary parse kosong untuk {shop.get("name")} '
                f'(coerce gagal, cek preview di Summary debug)'
            )
        max_gemini_retries = _summary_retry_budget(prefer_gemini, gemini_single_shot)
        attempt = 0
        # Retry (jika budget tersisa) terlepas dari provider awal — sebelumnya
        # kondisi ini mensyaratkan panggilan awal sudah lewat Gemini, sehingga
        # ringkasan HF yang terpotong/invalid tidak pernah di-retry dan selalu
        # jatuh ke fallback deterministik. Retry selalu mengarah ke Gemini
        # (budget token lebih besar) supaya kasus "kehabisan token" di tengah
        # kalimat tidak terulang.
        while reason and attempt < max_gemini_retries:
            attempt += 1
            summary, llm_needs, citation_stats = _retry_summary_with_gemini(
                shop, pills, search_keywords, intent_line, summary_framing, reason, attempt
            )
            # Retry karena sitasi cukup sekali; selanjutnya hanya validasi kualitas biasa.
            reason = _invalid_llm_summary_reason(summary, shop, all_shops)
        # Alasan sitasi hanya memicu retry; paragraf yang sudah dibersihkan tetap dipakai
        # selama lolos validasi kualitas biasa.
        if reason and not _invalid_llm_summary_reason(summary, shop, all_shops):
            reason = None
        if reason:
            LOG_RECOMMEND.warning(f'Summary ditolak untuk {shop.get("name")}: {reason}')
            return None
        return {'summary': summary, 'llm_needs': llm_needs, 'citation_check': citation_stats}
    except Exception as e:
        LOG_RECOMMEND.warning(f'Summary error {shop.get("name")}: {e}')
        return None


def _summary_intent_line(pills, user_intent_line=None):
    """Baris kebutuhan user untuk prompt: aktivitas + fasilitas tambahan, atau teks bebas."""
    activity_pills, attribute_pills = _split_preference_pills(pills)
    activity_labels = [PILL_LABELS.get(p, p) for p in activity_pills]
    attribute_labels = [PILL_LABELS.get(p, p) for p in attribute_pills]
    if activity_labels and attribute_labels:
        intent_line = (
            ', '.join(activity_labels)
            + ' (fasilitas tambahan, hanya jika ada bukti: '
            + ', '.join(attribute_labels)
            + ')'
        )
    else:
        pill_labels = [PILL_LABELS.get(p, p) for p in pills]
        intent_line = ', '.join(pill_labels) if pill_labels else 'preferensi umum'
    if user_intent_line:
        intent_line = str(user_intent_line).strip() or intent_line
    return intent_line


def _deterministic_summary_pack(shop, pills, search_keywords, user_intent_line, rank_index):
    """Ringkasan tanpa LLM (fallback) dari bukti ulasan toko."""
    body = _build_review_summary_deterministic(
        shop,
        pills,
        search_keywords=search_keywords,
        user_intent_line=user_intent_line,
    )
    opening, summary = _finalize_summary_parts(
        '',
        body,
        shop,
        pills,
        search_keywords,
        rank_index=rank_index,
    )
    return {'opening': opening, 'summary': summary}


def _generate_summaries_parallel(
    top_shops, pills, search_keywords, intent_line, summary_route_mode, summary_framing
):
    """Satu panggilan LLM per toko, paralel (maks 3); toko yang gagal bernilai None."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    workers = min(3, len(top_shops))
    LOG_RECOMMEND.info(
        f'Summary: {len(top_shops)} toko, 1 panggilan/toko, '
        f'paralel={workers}, route_mode={summary_route_mode}'
    )
    generated = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(
                contextvars.copy_context().run,
                _llm_summary_for_one_shop,
                shop,
                pills,
                search_keywords,
                intent_line,
                top_shops,
                summary_route_mode,
                summary_framing,
            ): shop
            for shop in top_shops
        }
        for fut in as_completed(futures):
            shop = futures[fut]
            try:
                generated[shop['place_id']] = fut.result()
            except Exception as e:
                LOG_RECOMMEND.warning(f'Summary future error {shop.get("name")}: {e}')
                generated[shop['place_id']] = None
    return generated


def _finalize_summary_pack(pack, shop, pills, search_keywords, user_intent_line, rank_index):
    """Rapikan hasil LLM satu toko jadi {opening, summary}; hasil kosong → fallback.

    Return (pack, dipakai_fallback).
    """
    if not pack:
        prefix = '[STRICT] ' if COFIND_DEV_LLM_STRICT else ''
        LOG_RECOMMEND.warning(
            f'{prefix}Summary fallback deterministik untuk '
            f'{shop.get("name")} ({shop.get("place_id")})'
        )
        pack = _deterministic_summary_pack(
            shop, pills, search_keywords, user_intent_line, rank_index
        )
        return pack, True
    if isinstance(pack, str):
        opening, summary = _finalize_summary_parts(
            '',
            pack,
            shop,
            pills,
            search_keywords,
            rank_index=rank_index,
        )
        return {'opening': opening, 'summary': summary}, False
    if isinstance(pack, dict):
        opening, summary = _finalize_summary_parts(
            pack.get('opening') or '',
            pack.get('summary') or '',
            shop,
            pills,
            search_keywords,
            rank_index=rank_index,
        )
        return {
            'opening': opening,
            'summary': summary,
            'llm_needs': pack.get('llm_needs') or [],
            'citation_check': pack.get('citation_check') or {},
        }, False
    return pack, False


def _llm_summaries_for_shops(
    top_shops,
    pills,
    search_keywords=None,
    user_intent_line=None,
    summary_framing=None,
):
    """
    Ringkasan per toko: SATU panggilan LLM per toko, dijalankan paralel.

    Satu toko per prompt menghapus risiko model mencampur nama/fakta antar
    kandidat. Validasi grounding (_invalid_llm_summary_reason) tetap di pemanggil.
    """
    empty_stats = {'summary_llm_count': 0, 'summary_fallback_count': 0}
    if not top_shops:
        return {}, empty_stats

    intent_line = _summary_intent_line(pills, user_intent_line)
    search_keywords = _light_keyword_phrase_list(search_keywords or [])

    if not _llm_ready_for_recommend_run():
        if COFIND_DEV_LLM_STRICT:
            raise RuntimeError('LLM strict mode aktif: summary butuh LLM tersedia.')
        LOG_RECOMMEND.warning('Summary: LLM tidak tersedia, pakai fallback deterministik')
        fallback_map = {
            s['place_id']: _deterministic_summary_pack(
                s, pills, search_keywords, user_intent_line, rank_index
            )
            for rank_index, s in enumerate(top_shops)
        }
        return fallback_map, {'summary_llm_count': 0, 'summary_fallback_count': len(top_shops)}

    route = get_llm_run_route()
    generated = _generate_summaries_parallel(
        top_shops,
        pills,
        search_keywords,
        intent_line,
        route.mode if route else None,
        summary_framing,
    )

    result_map = {}
    skipped = 0
    for rank_index, shop in enumerate(top_shops):
        pack, used_fallback = _finalize_summary_pack(
            generated.get(shop['place_id']),
            shop,
            pills,
            search_keywords,
            user_intent_line,
            rank_index,
        )
        skipped += int(used_fallback)
        result_map[shop['place_id']] = pack
    llm_count = len(top_shops) - skipped
    LOG_RECOMMEND.info(f'Summary: {llm_count} LLM / {skipped} fallback dari {len(top_shops)} toko')
    return result_map, {
        'summary_llm_count': llm_count,
        'summary_fallback_count': skipped,
    }
