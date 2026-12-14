"""Merakit entri respons rekomendasi, kurasi kandidat, dan progress SSE."""

from __future__ import annotations

import contextvars
import json
import time

from generation.evidence_verifier import quote_key as clause_quote_key
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS
from recommendation.config import (
    LOG_RECOMMEND,
)
from recommendation.evidence import (
    _activity_quote_rows,
    _activity_quotes_from_reviews,
    _activity_support_span,
    _attach_pill_coverage,
    _attribute_quote_rows,
    _build_empty_supporting_evidence,
    _matched_facility_from_gate,
    _shop_has_activity_contradiction,
    _shop_reviews_for_facility_badge,
    _supporting_quotes_without_activity_contradiction,
)
from recommendation.quotes import (
    _attach_modal_evidence_to_supporting,
    _merge_caveat_quote_rows,
    _quote_destination,
    _quote_llm_label,
)
from recommendation.summary import (
    _build_review_summary_deterministic,
    _llm_summaries_for_shops,
    _make_query_support_predicate,
    _merge_citation_stats,
)
from recommendation.summary_parse import (
    _finalize_summary_parts,
    _split_opening_and_body,
    _strip_structured_summary_labels,
)
from recommendation.text import (
    _light_keyword_phrase_list,
    _quote_too_short,
    _split_preference_pills,
)
from retrieval.hybrid import retrieval_top_k, text_rejects_requested_activity


def _need_coverage_payload(need_evidence, need_verdicts, guard_sentences):
    if not need_evidence:
        return None
    from generation.need_evidence import need_coverage_for_api

    return need_coverage_for_api(need_evidence, need_verdicts, guard_sentences)


def _apply_need_modal_quotes(evidence_out, need_evidence, need_verdicts):
    """
    Ganti kutipan modal dengan klausa bukti need (pendukung + keluhan). Klausa dipakai apa
    adanya (hanya dipotong panjangnya), tidak dipilih ulang dengan keyword. Bila tidak ada
    klausa pendukung (semua need tidak dibahas), kutipan jalur lama dipertahankan supaya
    toko tidak kehilangan seluruh buktinya.
    """
    from generation.need_evidence import need_modal_quotes
    from recommendation.quote_snippet import truncate_modal_quote

    display, caveats = need_modal_quotes(need_evidence, need_verdicts)
    if not display:
        evidence_out['modal_quote_source'] = 'fallback'
        return evidence_out
    for row in [*display, *caveats]:
        row['quote'] = truncate_modal_quote(row.get('quote') or '')
    evidence_out['modal_display_quotes'] = display
    evidence_out['modal_caveat_quotes'] = caveats
    evidence_out['modal_quote_source'] = 'need'
    return evidence_out


def _build_summary_output_entry(
    shop,
    summary,
    pills,
    search_keywords,
    *,
    opening_line=None,
):
    """Bangun entri output rekomendasi yang seragam untuk semua jalur (cache/LLM/fallback)."""
    _ = opening_line
    summary = _strip_structured_summary_labels(summary or '')
    if summary and summary[-1] not in '.!?':
        summary += '.'
    detail = shop.get('score_detail') if isinstance(shop.get('score_detail'), dict) else {}
    activity_matcher = detail.get('activity_matcher')
    activity_tokens = detail.get('activity_tokens') or []
    need_evidence = (shop.get('evidence') or {}).get('need_evidence') or []
    need_verdicts = (shop.get('evidence') or {}).get('need_verdicts') or []
    # Token retrieval hanya untuk menjaring kandidat; potongan kutipan, kutipan modal, dan
    # penanda bukti mengikuti kebutuhan user (need) bila tersedia.
    snippet_keywords = search_keywords
    if need_evidence:
        from generation.need_evidence import need_snippet_keywords

        snippet_keywords = need_snippet_keywords(need_evidence)
    evidence_out = _attach_modal_evidence_to_supporting(
        shop.get('evidence') or _build_empty_supporting_evidence(),
        shop.get('name') or '',
        pills,
        search_keywords=snippet_keywords,
        activity_matcher=activity_matcher,
        activity_tokens=activity_tokens,
    )
    if need_evidence and need_verdicts:
        _apply_need_modal_quotes(evidence_out, need_evidence, need_verdicts)
    # Shop tanpa kutipan relevan tidak boleh masuk respons.
    if not (evidence_out.get('modal_display_quotes') or []):
        return None
    detail = shop.get('score_detail') or {}
    matched_pills, matched_labels = _matched_facility_from_gate(
        evidence_out.get('metadata_gate'),
        detail,
        reviews=_shop_reviews_for_facility_badge(shop),
    )
    guard_sentences = list((shop.get('evidence') or {}).get('need_guard_sentences') or [])
    modal_summary = str(evidence_out.get('modal_quote_summary') or '').strip()
    if modal_summary and need_evidence and need_verdicts:
        # Ringkasan kutipan modal (opsional) juga wajib membahas semua need.
        from generation.need_evidence import ensure_need_coverage

        modal_summary, modal_guard = ensure_need_coverage(
            modal_summary, need_evidence, need_verdicts
        )
        evidence_out['modal_quote_summary'] = modal_summary
        guard_sentences.extend(modal_guard)
    summary_for_ui = modal_summary or str(summary or '').strip() or summary
    from recommendation.summary_evidence_spans import build_summary_evidence_spans

    if need_evidence and need_verdicts:
        from generation.need_evidence import need_support_predicate

        supports_query = need_support_predicate(need_evidence, need_verdicts)
    else:
        supports_query = _make_query_support_predicate(
            pills,
            search_keywords,
            activity_matcher,
            activity_tokens,
        )
    summary_evidence_spans = build_summary_evidence_spans(
        summary_for_ui,
        evidence_out.get('modal_display_quotes') or [],
        supports_query=supports_query,
    )

    return {
        'place_id': shop['place_id'],
        'name': shop['name'],
        'score': shop.get('score', 0),
        'final_score': shop.get('score', 0),
        'ranking_source': 'rrf',
        'explanation': summary,
        'summary_evidence_spans': summary_evidence_spans,
        'matched_facility_pills': matched_pills,
        'matched_facility_labels': matched_labels,
        # Kelengkapan pemenuhan pill: dipakai untuk jujur menyebut atribut yang
        # belum punya bukti ulasan pada ringkasan tiap toko.
        'pill_coverage': {
            'covered': detail.get('covered_pills') or [],
            'uncovered': detail.get('uncovered_pills') or [],
            'covered_labels': [PILL_LABELS.get(p, p) for p in (detail.get('covered_pills') or [])],
            'uncovered_labels': [
                PILL_LABELS.get(p, p) for p in (detail.get('uncovered_pills') or [])
            ],
            'activity_coverage': detail.get('activity_coverage'),
            'attribute_coverage': detail.get('attribute_coverage'),
            'coverage_ratio': detail.get('coverage_ratio'),
        },
        # Pemenuhan tiap kebutuhan user (bukti semantik + verdict tervalidasi). Kalimat
        # guard ditandai supaya evaluasi Faithfulness dapat mengecualikannya.
        'need_coverage': _need_coverage_payload(need_evidence, need_verdicts, guard_sentences),
        'supporting_evidence': evidence_out,
        'review_count': evidence_out.get('review_count', 0),
        'avg_user_rating': evidence_out.get('avg_user_rating'),
        'is_low_confidence': evidence_out.get('is_low_confidence', False),
    }


def _build_other_options_from_phase2(scored_candidates, recommended_place_ids, *, limit=None):
    """
    Top-K kandidat hybrid retrieval (fase 2) yang tidak masuk rekomendasi utama (0–2).
    Bukan rekomendasi — hanya opsi eksplorasi tambahan untuk UI modal.
    """
    cap = int(limit if limit is not None else retrieval_top_k())
    rec_ids = {str(pid).strip() for pid in (recommended_place_ids or []) if str(pid or '').strip()}
    out = []
    for shop in (scored_candidates or [])[:cap]:
        pid = str(shop.get('place_id') or '').strip()
        if not pid or pid in rec_ids:
            continue
        profile = shop.get('profile') if isinstance(shop.get('profile'), dict) else {}
        name = str(shop.get('name') or profile.get('name') or '').strip()
        if not name:
            continue
        out.append(
            {
                'place_id': pid,
                'name': name,
                'address': str(profile.get('address') or shop.get('address') or '').strip() or None,
            }
        )
    return out


def _attach_need_evidence(top_shops, needs):
    """
    Hitung bukti semantik per need untuk tiap toko (paralel, sekali per toko).
    Hasil disimpan di shop['evidence']['need_evidence'].

    Setelah semua toko terkumpul, polaritas klausa diperiksa ulang dengan cascade
    (`refine_need_polarity`: satu panggilan LLM yang hanya boleh menurunkan positif),
    sebelum ringkasan LLM, verdict, kutipan modal, dan curation membacanya.
    """
    if not needs or not top_shops:
        return {'enabled': False}
    from generation.need_evidence import collect_need_evidence, need_config, refine_need_polarity

    t0 = time.perf_counter()

    def _one(shop):
        if not isinstance(shop.get('evidence'), dict):
            shop['evidence'] = {}
        if shop['evidence'].get('need_evidence'):
            return
        reviews = (shop.get('profile') or {}).get('reviews') or []
        try:
            shop['evidence']['need_evidence'] = collect_need_evidence(reviews, needs)
        except Exception as err:  # bukti need opsional; ringkasan tetap jalan
            LOG_RECOMMEND.warning(f'Need evidence gagal untuk {shop.get("name")}: {err}')
            shop['evidence']['need_evidence'] = []

    from concurrent.futures import ThreadPoolExecutor

    workers = max(1, min(3, len(top_shops)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(lambda s: contextvars.copy_context().run(_one, s), top_shops))
    polarity_stats = refine_need_polarity(
        [(shop.get('evidence') or {}).get('need_evidence') or [] for shop in top_shops]
    )
    for shop in top_shops:
        rows = (shop.get('evidence') or {}).get('need_evidence') or []
        LOG_RECOMMEND.info(
            f'Need evidence {shop.get("name")}: '
            + ', '.join(f'{r["label"]}={r["data_verdict"]}({r["n_reviews"]})' for r in rows)
        )
    return {
        **need_config(),
        'enabled': True,
        'needs': [n.get('label') for n in needs],
        'polarity_judge': polarity_stats,
        'ms': round((time.perf_counter() - t0) * 1000, 1),
    }


def _empty_citation_stats(enabled):
    """Statistik cek sitasi gabungan semua toko (diisi _merge_citation_stats)."""
    return {
        'enabled': enabled,
        'method': 'citation',
        'shops': 0,
        'sentences': 0,
        'kept': 0,
        'dropped': 0,
        'absence_sentences': 0,
        'embedding_checks': 0,
        'legacy_shops': 0,
        'reasons': {},
        'per_shop': [],
    }


def _collect_summary_paragraphs(
    top_shops, generated_summary_map, pills, search_keywords, user_intent_line, citation_stats
):
    """Paragraf final per toko dari hasil LLM (fallback deterministik bila kosong)."""
    summaries_by_pid = {}
    llm_needs_by_pid = {}
    for rank_index, shop in enumerate(top_shops):
        pack = generated_summary_map.get(shop['place_id'])
        if isinstance(pack, dict):
            opening = pack.get('opening') or ''
            summary = pack.get('summary') or ''
            llm_needs_by_pid[shop['place_id']] = pack.get('llm_needs') or []
            _merge_citation_stats(citation_stats, shop, pack.get('citation_check') or {})
        elif isinstance(pack, str):
            opening, summary = _split_opening_and_body(pack)
            if not summary:
                summary = pack
        else:
            opening, summary = '', ''
        if not summary:
            summary = _build_review_summary_deterministic(
                shop,
                pills,
                search_keywords=search_keywords,
                user_intent_line=user_intent_line,
            )
        _opening, summary = _finalize_summary_parts(
            opening,
            summary,
            shop,
            pills,
            search_keywords,
            rank_index=rank_index,
        )
        summaries_by_pid[shop['place_id']] = summary
    return summaries_by_pid, llm_needs_by_pid


def _apply_need_guard(top_shops, summaries_by_pid, llm_needs_by_pid):
    """Verdict per need (LLM, divalidasi data) + kalimat guard untuk need yang belum dibahas.

    Mengubah `summaries_by_pid` dan evidence toko di tempat. Return (jumlah kalimat guard,
    jumlah verdict yang dikoreksi data).
    """
    from generation.need_evidence import ensure_need_coverage, validate_need_verdicts

    guard_total = 0
    override_total = 0
    for shop in top_shops:
        evidence = shop.get('evidence') if isinstance(shop.get('evidence'), dict) else None
        need_evidence = (evidence or {}).get('need_evidence') or []
        if not need_evidence:
            continue
        verdicts, vstats = validate_need_verdicts(
            llm_needs_by_pid.get(shop['place_id']),
            need_evidence,
        )
        override_total += vstats.get('overridden', 0)
        paragraph, guard_sentences = ensure_need_coverage(
            summaries_by_pid.get(shop['place_id']) or '',
            need_evidence,
            verdicts,
        )
        summaries_by_pid[shop['place_id']] = paragraph
        evidence['need_verdicts'] = verdicts
        evidence['need_guard_sentences'] = guard_sentences
        guard_total += len(guard_sentences)
    return guard_total, override_total


def _summary_output_entries(top_shops, summaries_by_pid, pills, search_keywords):
    """Entri output per toko sesuai urutan asli; toko tanpa kutipan modal dibuang."""
    output = []
    for shop in top_shops:
        summary = summaries_by_pid.get(shop['place_id']) or ''
        entry = _build_summary_output_entry(
            shop,
            summary,
            pills,
            search_keywords,
        )
        if entry is None:
            LOG_RECOMMEND.warning(f'Summary: drop {shop.get("name")} — tanpa modal_display_quotes')
            continue
        output.append(entry)
    return output


def _generate_llm_review_summary(
    top_shops,
    pills,
    search_keywords=None,
    user_intent_line=None,
    summary_framing=None,
    needs=None,
):
    """
    NLP summary per shop, **selalu** dibangkitkan ulang setiap request.

    Sengaja tanpa cache: ringkasan harus menyesuaikan kebutuhan user saat itu.
    Bila `needs` diberikan, tiap toko mendapat bukti semantik per need, LLM menilai
    verdict per need dalam panggilan yang sama, verdict divalidasi terhadap data, lalu
    guard memastikan setiap need dibahas jujur di paragraf.
    Jika LLM tidak tersedia / gagal parse, pakai fallback deterministik.
    Shop tanpa kutipan relevan dibuang dari output.
    """
    empty_stats = {'summary_llm_count': 0, 'summary_fallback_count': 0}
    if not top_shops:
        return [], empty_stats

    search_keywords = _light_keyword_phrase_list(search_keywords or [])
    need_stats = _attach_need_evidence(top_shops, needs)

    LOG_RECOMMEND.info(f'Summary: generate={len(top_shops)} (tanpa cache)')
    generated_summary_map, summary_stats = _llm_summaries_for_shops(
        top_shops,
        pills,
        search_keywords,
        user_intent_line=user_intent_line,
        summary_framing=summary_framing,
    )

    citation_stats = _empty_citation_stats(bool(needs))
    summaries_by_pid, llm_needs_by_pid = _collect_summary_paragraphs(
        top_shops, generated_summary_map, pills, search_keywords, user_intent_line, citation_stats
    )

    # Guard berjalan setelah cek sitasi: kalimatnya berasal dari data sistem, ditandai
    # `need_guard_sentences` dan dikecualikan dari penilaian Faithfulness (RAGAS).
    guard_total, override_total = _apply_need_guard(top_shops, summaries_by_pid, llm_needs_by_pid)
    if need_stats.get('enabled'):
        need_stats.update(guard_sentences=guard_total, verdict_overrides=override_total)

    summary_stats = {
        **(summary_stats or {}),
        'need_coverage': need_stats,
        'citation_check': citation_stats,
    }
    output = _summary_output_entries(top_shops, summaries_by_pid, pills, search_keywords)
    return output, summary_stats


def _build_recommendation_progress_map(stages):
    """Peta tahap → payload progress, lengkap dengan target tahap berikutnya."""
    out = {}
    for idx, (stage, percent, label) in enumerate(stages):
        next_percent = stages[idx + 1][1] if idx + 1 < len(stages) else 100
        out[stage] = {
            'stage': stage,
            'percent': percent,
            'next_percent': next_percent,
            'label': label,
        }
    return out


def _apply_llm_extracted_quotes(shop, pills, activity_tokens=None, activity_matcher=None):
    """Isi kutipan tampilan: utamakan ulasan aktivitas; verdict Evidence Verifier menang."""
    evidence = dict(shop.get('evidence') or _build_empty_supporting_evidence())
    reason = 'cocok dengan preferensi'
    pill = pills[0] if pills else ''

    activity_rows = _activity_quote_rows(
        evidence,
        pills,
        activity_tokens,
        limit=3,
        activity_matcher=activity_matcher,
    )
    display = []
    caveats_out = []
    seen = set()

    def _row(quote, row_reason, extra=None):
        item = {
            'pill': pill,
            'pill_label': PILL_LABELS.get(pill, pill) if pill else 'Ulasan pengunjung',
            'quote': quote,
            'reason': row_reason,
        }
        if extra:
            item.update({k: v for k, v in extra.items() if k not in item})
        return item

    def _accept(quote, row_reason, default_dest, extra=None):
        text = str(quote or '').strip()
        attr_pill = str((extra or {}).get('pill') or '').strip().lower()
        is_facility_row = attr_pill in FACILITY_ATTRIBUTE_PILLS
        if default_dest == 'supporting' and not is_facility_row:
            span = _activity_support_span(text, activity_matcher, activity_tokens)
            if span:
                text = span
            elif text_rejects_requested_activity(text, activity_matcher, activity_tokens):
                return
        if _quote_too_short(text):
            return
        marker = clause_quote_key(text)
        if not marker or marker in seen:
            return
        dest = _quote_destination(text, default_dest)
        if dest is None:
            return
        seen.add(marker)
        item = _row(text, row_reason, extra)
        item['sentiment'] = dest
        if _quote_llm_label(text):
            item['sentiment_source'] = 'llm'
        if dest == 'caveat':
            caveats_out.append(item)
        else:
            display.append(item)

    for row in activity_rows:
        if len(display) >= 3:
            break
        _accept(
            row.get('quote'),
            row.get('reason') or reason,
            'supporting',
            extra=row,
        )
    # Jangan fallback ke kutipan fasilitas jika aktivitas diminta.
    if not display:
        for row in _activity_quotes_from_reviews(
            shop,
            activity_matcher,
            activity_tokens,
            limit=3,
        ):
            _accept(
                row.get('quote'),
                row.get('reason') or reason,
                'supporting',
                extra=row,
            )
            if len(display) >= 3:
                break
    _, attribute_pills = _split_preference_pills(pills)
    if attribute_pills:
        for row in _attribute_quote_rows(evidence, attribute_pills, limit=3):
            if len(display) >= 3:
                break
            _accept(
                row.get('quote'),
                row.get('reason') or PILL_LABELS.get(row.get('pill'), 'fasilitas'),
                'supporting',
                extra=row,
            )
    if display:
        evidence['modal_display_quotes'] = display[:3]
        evidence['llm_extracted'] = True
    merged_caveats = _merge_caveat_quote_rows(
        evidence.get('metadata_contradiction_quotes'),
        caveats_out,
        evidence.get('modal_caveat_quotes'),
        limit=2,
    )
    if merged_caveats:
        evidence['modal_caveat_quotes'] = merged_caveats
        if display or caveats_out:
            evidence['llm_extracted'] = True
    shop['evidence'] = evidence
    return shop


def _prepare_curation_candidate(
    shop,
    pills,
    activity_pills,
    attribute_pills,
    activity_tokens=None,
    activity_matcher=None,
):
    """
    Siapkan satu kandidat RRF untuk Response Curation: bangun kutipan tampilan lalu cek
    penolakan aktivitas (leksikal, sebelum ringkasan LLM supaya tidak membuang panggilan).

    Return: alasan dibuang ('contradiction') atau None bila kandidat boleh diringkas.
    """
    _apply_llm_extracted_quotes(
        shop,
        pills,
        activity_tokens=activity_tokens,
        activity_matcher=activity_matcher,
    )
    if activity_pills and _shop_has_activity_contradiction(
        shop,
        activity_pills,
        activity_tokens,
        activity_matcher=activity_matcher,
    ):
        return 'contradiction'
    evidence = shop.get('evidence') or {}
    caveat_keys = {
        clause_quote_key(row.get('quote') if isinstance(row, dict) else row)
        for row in (evidence.get('modal_caveat_quotes') or [])
    }
    display = _supporting_quotes_without_activity_contradiction(
        evidence.get('modal_display_quotes') or [],
        activity_pills,
        activity_tokens,
        activity_matcher=activity_matcher,
    )
    display = [
        row
        for row in display
        if clause_quote_key(row.get('quote') if isinstance(row, dict) else row) not in caveat_keys
    ]
    if not display and attribute_pills:
        display = _attribute_quote_rows(evidence, attribute_pills, limit=3)
    if not display and activity_pills:
        display = _activity_quotes_from_reviews(shop, activity_matcher, activity_tokens, limit=3)
    if attribute_pills and len(display) < 3:
        existing = {
            clause_quote_key(row.get('quote') if isinstance(row, dict) else row) for row in display
        }
        for row in _attribute_quote_rows(evidence, attribute_pills, limit=3):
            if len(display) >= 3:
                break
            key = clause_quote_key(row.get('quote'))
            if not key or key in existing:
                continue
            existing.add(key)
            display.append(row)
    evidence['modal_display_quotes'] = display
    shop['evidence'] = evidence
    _attach_pill_coverage(shop, pills)
    return None


def _sse_pack(event, payload):
    return f'event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n'


_RECOMMENDATION_PROGRESS_STAGES = (
    ('start', 6, 'Memahami konteks Anda'),
    ('profiles', 22, 'Mengumpulkan ulasan pengunjung'),
    ('scoring', 48, 'Mencari tempat yang relevan'),
    ('rerank', 72, 'Memilih yang paling cocok'),
    ('summary', 88, 'Menyusun rekomendasi untuk Anda'),
    ('done', 100, 'Rekomendasi siap'),
)

_RECOMMENDATION_PROGRESS_BY_STAGE = _build_recommendation_progress_map(
    _RECOMMENDATION_PROGRESS_STAGES,
)
