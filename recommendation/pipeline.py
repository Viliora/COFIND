"""Generator event pipeline rekomendasi pill / free-text."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from core.telemetry import (
    begin_llm_usage_collection,
    build_degradation_snapshot,
    full_pipeline_config,
    log_recommendation_run_json,
    new_pipeline_run_id,
    record_pipeline_run,
    reset_llm_usage_collection,
    summarize_llm_usage,
)
from features.facilities import load_facilities_index
from features.feedback import preferences_key_from_pills
from generation.evidence_verifier import verifier_config as evidence_verifier_config
from generation.llm import (
    begin_llm_run_route,
    finish_llm_probe,
    llm_is_available,
    reset_llm_run_route,
    start_llm_probe,
)
from query.edge_cases import (
    QUERY_CLASS_FALSE_PRESUP,
    apply_false_presupposition_retrieval,
    merge_query_classification,
    query_handling_for_api,
)
from query.guardrails import evaluate_input_guardrails, policy_handling_from_guardrail
from query.intent import extract_search_intent
from query.pills import FACILITY_ATTRIBUTE_PILLS, PILL_LABELS, PILL_MAPPING
from recommendation.config import (
    _MANUAL_UNCLEAR_MESSAGE,
    COFIND_DEV_LLM_STRICT,
    LOG_METRIC,
    LOG_RECOMMEND,
)
from recommendation.evidence import (
    _attach_pill_coverage,
    _build_retrieval_evidence,
    _build_review_based_evidence,
    _enrich_evidence_with_profile_context,
    _run_evidence_verification,
)
from recommendation.llm_io import (
    _llm_chat_for_pipeline,
    _llm_ready_for_recommend_run,
    _parse_llm_json_with_repair,
)
from recommendation.profiles import (
    _build_profiles_for_recommendation,
    _load_all_place_ids,
)
from recommendation.quotes import (
    _build_user_intent_opening,
    _merge_quote_rows,
    _reset_evidence_verdicts,
    _set_evidence_verdicts,
)
from recommendation.response import (
    _RECOMMENDATION_PROGRESS_BY_STAGE,
    _build_other_options_from_phase2,
    _generate_llm_review_summary,
    _prepare_curation_candidate,
)
from recommendation.stats import build_evidence_keyword_detail
from recommendation.text import (
    _split_preference_pills,
)
from retrieval.dense import begin_encode_budget as begin_semantic_encode_budget
from retrieval.dense import encode_budget_state as semantic_encode_budget_state
from retrieval.dense import flush_cache as flush_semantic_cache
from retrieval.dense import gate_config as semantic_gate_config
from retrieval.dense import model_available as semantic_model_available
from retrieval.dense import reset_encode_budget as reset_semantic_encode_budget
from retrieval.hybrid import (
    compile_activity_matcher,
    retrieval_top_k,
    retrieve_top_k,
    retrieve_top_k_by_text,
)


def _recommendation_progress(stage, **extra):
    payload = dict(
        _RECOMMENDATION_PROGRESS_BY_STAGE.get(stage)
        or {'stage': stage, 'percent': 0, 'next_percent': 100, 'label': ''}
    )
    payload.update(extra)
    return ('progress', payload)


def _result(body, status):
    """Event akhir generator: ('result', (body, status_code))."""
    return ('result', (body, status))


@dataclass
class ParsedQuery:
    """Hasil memahami input pengguna (jalur pill atau teks bebas), dipakai Fase 1-3."""

    valid_pills: list
    user_needs: list
    user_intent_line: str = ''
    keywords: list = field(default_factory=list)
    expansion: list = field(default_factory=list)
    dense_query: str = ''
    telemetry: dict = field(default_factory=dict)
    orchestrated: object = None
    orchestration: dict | None = None
    query_handling: dict = field(default_factory=dict)
    response_message: str | None = None
    summary_framing: str | None = None


def _validate_input(has_pills_input, has_query_text):
    """Pill dan teks bebas saling eksklusif; salah satunya wajib ada."""
    if not has_pills_input and not has_query_text:
        return _result(
            {
                'status': 'error',
                'message': 'Pilih pill preferensi atau isi kata kunci pencarian.',
            },
            400,
        )
    if has_pills_input and has_query_text:
        # Frontend menjaga eksklusivitas pill vs free text; ini jaring kedua
        # defensif di backend bila klien lama/custom mengirim keduanya.
        return _result(
            {
                'status': 'error',
                'message': 'Kirim salah satu: pill preferensi atau kata kunci pencarian, tidak keduanya.',
            },
            400,
        )
    return None


def _parse_pill_query(prefs):
    """Jalur pill: normalisasi kunci pill, lalu turunkan kebutuhan pengguna per pill."""
    from query.pill_aliases import normalize_pill_keys

    prefs = normalize_pill_keys(prefs)
    valid_pills = [p for p in prefs if p in PILL_MAPPING]
    if not valid_pills:
        return None, _result(
            {
                'status': 'error',
                'message': f'Preferensi tidak dikenali: {", ".join(prefs)}',
            },
            400,
        )
    from generation.need_evidence import needs_from_pills

    user_needs = needs_from_pills(
        valid_pills,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
    )
    return ParsedQuery(valid_pills=valid_pills, user_needs=user_needs), None


def _parse_free_text_query(query_text, stage_ms):
    """Jalur teks bebas: guardrail, intent LLM + kelas kueri, lalu kata kunci retrieval.

    Mengembalikan (query, early_exit, outcome). Saat berhenti lebih awal, outcome berisi
    (status, alasan) untuk telemetri run; selain itu None.
    """
    guard_decision = evaluate_input_guardrails(query_text)
    if guard_decision.blocked:
        handling = policy_handling_from_guardrail(guard_decision)
        reason = f'guardrail:{guard_decision.risk or guard_decision.query_class or "unknown"}'
        return (
            None,
            _result(
                {
                    'status': 'success',
                    'message': guard_decision.response_message,
                    'recommendations': [],
                    'query_handling': query_handling_for_api(handling),
                },
                200,
            ),
            ('blocked', reason),
        )

    intent_result, telemetry, handling = _classify_free_text(query_text, stage_ms)
    if handling.get('early_exit'):
        return (
            None,
            _result(
                {
                    'status': 'success',
                    'message': handling.get('response_message'),
                    'recommendations': [],
                    'query_handling': query_handling_for_api(handling),
                },
                200,
            ),
            ('blocked', str(handling.get('query_class') or 'early_exit')),
        )

    query = _free_text_search_terms(query_text, intent_result, telemetry, handling)
    if not query.keywords:
        return (
            None,
            _result(
                {
                    'status': 'success',
                    'message': 'Kata kunci terlalu umum, coba kata kunci lain atau pilih pill preferensi.',
                    'recommendations': [],
                },
                200,
            ),
            ('empty', 'keywords_too_general'),
        )
    return query, None, None


def _classify_free_text(query_text, stage_ms):
    """Intent LLM (kata kunci, kebutuhan, petunjuk pill) + kelas kueri (normal/negatif/PVQR)."""
    intent_t0 = time.perf_counter()
    intent_result = extract_search_intent(
        query_text,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
        chat_fn=_llm_chat_for_pipeline,
        parse_json_fn=_parse_llm_json_with_repair,
        max_tokens=700,
    )
    stage_ms['intent_ms'] = round((time.perf_counter() - intent_t0) * 1000, 1)
    telemetry = intent_result.get('telemetry') or {}
    telemetry['intent_hint_pill'] = intent_result.get('matched_pill')
    telemetry['intent_hint_attributes'] = intent_result.get('matched_attribute_pills') or []
    intent_backend = (intent_result.get('telemetry') or {}).get('backend')
    llm_class_trusted = intent_backend == 'llm'
    handling = merge_query_classification(
        query_text,
        llm_query_class=intent_result.get('query_class'),
        llm_classification_trusted=llm_class_trusted,
        impossible_detail=intent_result.get('impossible_detail'),
        alternative_keywords=intent_result.get('alternative_keywords'),
    )
    telemetry['query_class'] = handling.get('query_class')
    telemetry['query_class_source'] = handling.get('query_class_source')
    LOG_RECOMMEND.info(
        f'Free text intent: query={query_text!r} backend={telemetry.get("backend")} '
        f'hint_pill={intent_result.get("matched_pill")} '
        f'keywords={intent_result.get("keywords")} '
        f'query_class={telemetry.get("query_class")}'
    )
    return intent_result, telemetry, handling


_FALSE_PRESUP_MAX_NEEDS = 3


def _free_text_search_terms(query_text, intent_result, telemetry, handling):
    """Orkestrasi kueri -> kata kunci BM25, teks dense, ekspansi, dan kebutuhan pengguna."""
    from generation.need_evidence import needs_from_intent
    from query.expansion import free_text_expansion_tokens
    from query.orchestrator import orchestrate_free_text_search

    intent_needs_raw = list(intent_result.get('needs') or [])
    orchestrated = orchestrate_free_text_search(query_text, intent_result)
    intent_result = orchestrated.intent or intent_result
    telemetry.update(orchestrated.telemetry or {})

    keywords = list(orchestrated.keywords or [])
    dense_query = str(orchestrated.dense_query or '').strip() or query_text
    orchestration = {
        'patterns': list(orchestrated.patterns or ()),
        'attribute_pill_hints': list(orchestrated.attribute_pill_hints or ()),
        'activity_pill_hints': list(orchestrated.activity_pill_hints or ()),
        'min_google_rating': orchestrated.min_google_rating,
    }
    telemetry['query_orchestration'] = orchestration

    if handling.get('query_class') == QUERY_CLASS_FALSE_PRESUP:
        adjusted = apply_false_presupposition_retrieval(
            raw_query=query_text,
            keywords=keywords,
            dense_query=dense_query,
            alternative_keywords=handling.get('alternative_keywords') or [],
        )
        keywords = adjusted['keywords']
        dense_query = adjusted['dense_query']
        if handling.get('alternative_keywords'):
            # Kebutuhan yang mustahil ("kopi yang bisa terbang") tidak dicari buktinya;
            # need diganti kata kunci relaksasi yang benar-benar dipakai retrieval, supaya
            # ringkasan dan label cakupan tidak menyatakan hal mustahil itu "didukung".
            intent_needs_raw = keywords[:_FALSE_PRESUP_MAX_NEEDS]

    expansion = free_text_expansion_tokens(intent_result, original_tokens=keywords)
    orch_exp = [
        str(t).strip() for t in (orchestrated.keyword_expansions or []) if str(t or '').strip()
    ]
    if orch_exp:
        seen_exp = {t.lower() for t in expansion}
        for token in orch_exp:
            low = token.lower()
            if low in seen_exp:
                continue
            seen_exp.add(low)
            expansion.append(token)
    telemetry['keyword_expansions'] = expansion
    # Kebutuhan bermakna user (bukan token retrieval) untuk bukti per need + ringkasan.
    user_needs = needs_from_intent(intent_needs_raw, fallback_keywords=keywords)
    telemetry['needs'] = [{'label': n['label'], 'query': n['query']} for n in user_needs]
    return ParsedQuery(
        valid_pills=[],
        user_needs=user_needs,
        user_intent_line=query_text,
        keywords=keywords,
        expansion=expansion,
        dense_query=dense_query,
        telemetry=telemetry,
        orchestrated=orchestrated,
        orchestration=orchestration,
        query_handling=handling,
        response_message=handling.get('response_message'),
        summary_framing=handling.get('summary_framing'),
    )


MAX_REC = 3


@dataclass
class RetrievalResult:
    """Keluaran Fase 2 (hybrid retrieval) yang dipakai pembangunan bukti dan Fase 3."""

    candidates: list
    telemetry: dict
    query_tokens: list
    query_text: str
    activity_tokens: list
    attribute_tokens: list
    activity_query_text: str
    activity_matcher: object


def _load_profiles(stage_ms, stage_t0):
    """Fase 1: profil seluruh korpus (toko + ulasan pipeline); None bila korpus kosong.

    Profil di-cache di memori selama data sumber (ulasan, vote, toko) tidak berubah;
    lihat retrieval/profile_cache.py.
    """
    from retrieval.profile_cache import cached_profiles

    profile_fetch_t0 = time.perf_counter()
    loaded = cached_profiles(
        load_place_ids=_load_all_place_ids,
        load_facilities=load_facilities_index,
        build_profiles=_build_profiles_for_recommendation,
    )
    if not loaded['place_ids']:
        return None
    stage_ms['profile_cache'] = loaded['cache']
    stage_ms['profile_fetch_ms'] = round((time.perf_counter() - profile_fetch_t0) * 1000, 1)
    stage_ms['profile_load_ms'] = round((time.perf_counter() - stage_t0) * 1000, 1)
    return loaded['profiles']


def _retrieve_candidates(profiles, query, has_pills_input, activity_pills, attribute_pills):
    """Fase 2: BM25 + dense -> RRF, lewat jalur pill atau jalur teks bebas."""
    if has_pills_input:
        retrieval = retrieve_top_k(
            profiles,
            query.valid_pills,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            top_k=retrieval_top_k(),
            activity_pills=activity_pills,
            attribute_pills=attribute_pills,
        )
    else:
        from query.orchestrator import quality_by_place_for_orchestration
        from retrieval.hybrid import attribute_pills_in_text

        orch_quality = {}
        if query.orchestrated is not None:
            orch_quality = quality_by_place_for_orchestration(profiles, query.orchestrated)
        # Pill fasilitas untuk lajur atribut: petunjuk orkestrator + intent LLM + frasa
        # fasilitas yang muncul di kueri / kata kunci (deteksi leksikal, sadar negasi).
        free_text_attribute_pills = list(
            dict.fromkeys(
                p
                for p in (
                    *((query.orchestration or {}).get('attribute_pill_hints') or ()),
                    *(query.telemetry.get('intent_hint_attributes') or ()),
                    *attribute_pills_in_text(
                        [query.user_intent_line, *(query.keywords or [])],
                        PILL_MAPPING,
                        sorted(FACILITY_ATTRIBUTE_PILLS),
                    ),
                )
                if p in PILL_MAPPING and p in FACILITY_ATTRIBUTE_PILLS
            )
        )
        query.telemetry['attribute_pills'] = free_text_attribute_pills
        retrieval = retrieve_top_k_by_text(
            profiles,
            query_tokens=query.keywords,
            dense_query_text=query.dense_query,
            top_k=retrieval_top_k(),
            expansion_tokens=query.expansion,
            quality_by_place=orch_quality or None,
            attribute_pills=free_text_attribute_pills,
            pill_mapping=PILL_MAPPING,
        )
    # query_text di sini = teks dense query hasil retrieval (bukan teks bebas mentah).
    query_text = retrieval.get('query_text') or ''
    return RetrievalResult(
        candidates=retrieval.get('candidates') or [],
        telemetry=dict(retrieval.get('telemetry') or {}, free_text=query.telemetry),
        query_tokens=retrieval.get('query_tokens') or [],
        query_text=query_text,
        activity_tokens=retrieval.get('activity_tokens') or [],
        attribute_tokens=retrieval.get('attribute_tokens') or [],
        activity_query_text=retrieval.get('activity_query_text') or query_text,
        activity_matcher=retrieval.get('activity_matcher')
        or compile_activity_matcher(
            activity_pills,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
        ),
    )


def _build_candidate_evidence(retrieved, valid_pills, activity_pills, attribute_pills, stage_ms):
    """Per kandidat: kutipan pendukung (keyword, semantik, fasilitas) + coverage pill."""
    # Satu query pgvector + satu mget Redis untuk semua kandidat (bukan per toko).
    from retrieval.dense import prefetch_review_vectors

    prefetch_t0 = time.perf_counter()
    try:
        retrieved.telemetry['embedding_prefetch'] = prefetch_review_vectors(
            [(item.get('profile') or {}).get('reviews') or [] for item in retrieved.candidates]
        )
    except Exception as err:  # prefetch hanya optimasi; jangan gagalkan request
        retrieved.telemetry['embedding_prefetch'] = {'error': str(err)[:160]}
    stage_ms['embedding_prefetch_ms'] = round((time.perf_counter() - prefetch_t0) * 1000, 1)
    scored_candidates = []
    for item in retrieved.candidates:
        profile = item.get('profile') or {}
        score_detail = dict(item.get('score_detail') or {})
        keyword_detail = build_evidence_keyword_detail(
            profile,
            valid_pills,
            search_keywords=retrieved.query_tokens,
        )
        score_detail.update(
            {
                k: keyword_detail.get(k)
                for k in (
                    'per_pill_stats',
                    'expanded_keyword_matches',
                    'search_keywords',
                    'category_detail',
                    'semantic_matches',
                    'semantic_telemetry',
                    'covered_pills',
                    'uncovered_pills',
                )
                if keyword_detail.get(k) is not None
            }
        )
        retrieval_ev = _build_retrieval_evidence(
            profile,
            valid_pills,
            query_text=retrieved.query_text,
            query_tokens=retrieved.query_tokens,
            activity_tokens=retrieved.activity_tokens,
            activity_query_text=retrieved.activity_query_text,
            attribute_tokens=retrieved.attribute_tokens,
            activity_matcher=retrieved.activity_matcher,
            activity_pills=activity_pills,
            attribute_pills=attribute_pills,
        )
        review_ev = _build_review_based_evidence(
            profile,
            score_detail,
            valid_pills,
            search_keywords=retrieved.query_tokens,
        )
        retrieval_ev['pill_stats'] = review_ev.get('pill_stats') or []
        if review_ev.get('positive_review_quotes'):
            retrieval_ev['positive_review_quotes'] = _merge_quote_rows(
                retrieval_ev.get('positive_review_quotes'),
                review_ev.get('positive_review_quotes'),
            )
        shop = {
            'place_id': item.get('place_id'),
            'name': item.get('name') or profile.get('name') or '',
            'score': item.get('score', 0),
            'profile': profile,
            'score_detail': score_detail,
            'evidence': _enrich_evidence_with_profile_context(retrieval_ev, profile),
        }
        _attach_pill_coverage(shop, valid_pills)
        scored_candidates.append(shop)
    return scored_candidates


def _verify_candidate_evidence(scored_candidates, query, has_pills_input, stage_ms):
    """Evidence Verifier: tandai kutipan mendukung / caveat / tidak relevan."""
    sentiment_t0 = time.perf_counter()
    verdicts, telemetry = _run_evidence_verification(
        scored_candidates,
        query.valid_pills,
        free_text=query.user_intent_line if not has_pills_input else '',
        keywords=query.keywords if not has_pills_input else (),
    )
    stage_ms['evidence_verification_ms'] = round((time.perf_counter() - sentiment_t0) * 1000, 1)
    return verdicts, telemetry


def _no_match_message(query, has_pills_input):
    """Pesan saat tidak ada toko yang lolos: teks bebas menyebut kebutuhan yang tak ada datanya."""
    labels = [n.get('label') for n in (query.user_needs or []) if n.get('label')]
    if has_pills_input or not labels:
        return _MANUAL_UNCLEAR_MESSAGE
    from generation.need_evidence import join_labels

    return (
        f'Belum ada ulasan kedai yang membahas {join_labels(labels)}, jadi kami belum bisa '
        'merekomendasikan tempat untuk kebutuhan ini.'
    )


def _log_phase2(scored_candidates, retrieval_telemetry, evidence_verification_telemetry):
    LOG_RECOMMEND.info(
        f'Fase 2 selesai: {len(scored_candidates)}/{retrieval_telemetry.get("kept_with_signal", 0)} '
        f'kandidat (activity_lex={retrieval_telemetry.get("activity_lex_matched", 0)}, '
        f'bm25_shops={retrieval_telemetry.get("bm25_shops")}, '
        f'dense={retrieval_telemetry.get("dense")})'
    )
    if evidence_verification_telemetry.get('skipped'):
        LOG_RECOMMEND.info(
            f'Evidence verifier dilewati: {evidence_verification_telemetry.get("skipped")}'
        )
    else:
        LOG_RECOMMEND.info(
            f'Evidence verifier: quotes={evidence_verification_telemetry.get("quotes", 0)} '
            f'supporting={evidence_verification_telemetry.get("supporting", 0)} '
            f'caveat={evidence_verification_telemetry.get("caveat", 0)} '
            f'irrelevant={evidence_verification_telemetry.get("irrelevant", 0)} '
            f'relevance={evidence_verification_telemetry.get("relevance_source")}'
        )


def _await_llm_route(llm_probe_future, stage_ms):
    """Ambil hasil probe LLM (paralel sejak awal request) untuk memilih jalur ringkasan."""
    probe_t0 = time.perf_counter()
    llm_run_route = finish_llm_probe(llm_probe_future)
    stage_ms['llm_probe_wait_ms'] = round((time.perf_counter() - probe_t0) * 1000, 1)
    stage_ms['llm_run_route'] = llm_run_route.mode
    stage_ms['llm_probe_reason'] = llm_run_route.reason
    if llm_run_route.error_snippet:
        stage_ms['llm_probe_error'] = llm_run_route.error_snippet[:120]
    route_log = f'LLM route run: {llm_run_route.mode} (reason={llm_run_route.reason})'
    if llm_run_route.error_snippet:
        route_log += f' err={llm_run_route.error_snippet[:100]}'
    LOG_RECOMMEND.info(route_log)
    if llm_run_route.mode == 'off':
        LOG_RECOMMEND.info(
            'LLM probe: fase LLM (intent/summary) memakai fallback '
            'hybrid/deterministik untuk run ini.'
        )
    return llm_run_route


def _start_curation(scored_candidates, query, retrieved, activity_pills, attribute_pills):
    """Fase 3: kurasi bertahap; tiap batch kandidat diringkas LLM lalu diverifikasi.

    Mengembalikan generator dari run_batched_curation: yield (event, ukuran batch),
    nilai akhir (StopIteration.value) berisi rekomendasi, statistik ringkasan, telemetri.
    """
    from generation.curation import run_batched_curation

    valid_pills = query.valid_pills
    return run_batched_curation(
        scored_candidates,
        max_rec=MAX_REC,
        prepare=lambda shop: _prepare_curation_candidate(
            shop,
            valid_pills,
            activity_pills,
            attribute_pills,
            activity_tokens=retrieved.activity_tokens,
            activity_matcher=retrieved.activity_matcher,
        ),
        summarize=lambda batch: _generate_llm_review_summary(
            batch,
            valid_pills,
            search_keywords=retrieved.query_tokens,
            user_intent_line=query.user_intent_line or None,
            summary_framing=query.summary_framing,
            needs=query.user_needs,
        ),
        activity_pills=activity_pills,
        attribute_pills=attribute_pills,
        activity_matcher=retrieved.activity_matcher,
        pill_mapping=PILL_MAPPING,
    )


def _log_curation(curation_telemetry, recommendations, stage_ms, rerank_backend):
    """Catat hasil kurasi ke log dan stage_ms; kembalikan waktu persiapan kandidat (ms)."""
    for item in curation_telemetry['dropped']:
        LOG_RECOMMEND.info(f'Curation: drop {item.get("name")} ({item.get("reason")})')
    prepare_ms = curation_telemetry['prepare_ms']
    stage_ms['rerank_ms'] = prepare_ms
    stage_ms['rerank_backend'] = rerank_backend
    stage_ms['curation_batches'] = curation_telemetry['batches']
    LOG_RECOMMEND.info(
        f'Fase 3: {len(recommendations)}/{MAX_REC} toko lolos curation '
        f'(pool={curation_telemetry["pool"]}, batch={curation_telemetry["batches"]}, '
        f'dibuang={len(curation_telemetry["dropped"])})'
    )
    return prepare_ms


def _record_run_metrics(
    *,
    run_id,
    user_id,
    valid_pills,
    recommendations,
    summary_stats,
    stage_ms,
    request_t0,
    retrieval_telemetry,
    evidence_verification_telemetry,
    rerank_backend,
    rerank_telemetry,
    input_mode,
    query_text,
):
    """Lengkapi stage_ms, hitung degradasi, lalu tulis log JSON + baris telemetri DB."""
    stage_ms['summary_llm_count'] = summary_stats.get('summary_llm_count')
    stage_ms['summary_fallback_count'] = summary_stats.get('summary_fallback_count')
    claim_verification = summary_stats.get('claim_verification') or {}
    stage_ms['claim_verify_ms'] = claim_verification.get('ms')
    stage_ms['total_ms'] = round((time.perf_counter() - request_t0) * 1000, 1)
    token_usage = summarize_llm_usage()
    stage_ms['llm_prompt_tokens'] = token_usage.get('prompt_tokens')
    stage_ms['llm_completion_tokens'] = token_usage.get('completion_tokens')
    stage_ms['llm_total_tokens'] = token_usage.get('total_tokens')
    degradation = build_degradation_snapshot(
        llm_available=_llm_ready_for_recommend_run(),
        evidence_verification_telemetry=evidence_verification_telemetry,
        rerank_backend=rerank_backend,
        rerank_telemetry=rerank_telemetry,
        delivered_count=len(recommendations),
        summary_fallback_count=int(summary_stats.get('summary_fallback_count') or 0),
    )
    dense_tel = retrieval_telemetry.get('dense') or {}
    pipeline_snapshot = dict(degradation)
    pipeline_snapshot['hybrid_retrieval_ms'] = stage_ms.get('hybrid_retrieval_ms')
    pipeline_snapshot['dense_pool'] = dense_tel.get('pool')
    pipeline_snapshot['dense_store'] = dense_tel.get('store')
    pipeline_snapshot['ann_reviews'] = dense_tel.get('ann_reviews')
    prefs_key = preferences_key_from_pills(valid_pills)
    metric_payload = {
        'run_id': run_id,
        'user_id': user_id,
        'preferences_key': prefs_key,
        'status': 'success',
        'delivered_count': len(recommendations),
        'stage_ms': stage_ms,
        'token_usage': token_usage,
        'degradation': degradation,
        'retrieval': {},
    }
    log_recommendation_run_json(metric_payload)
    record_pipeline_run(
        run_id=run_id or new_pipeline_run_id(),
        user_id=user_id,
        preferences_key=prefs_key,
        status='success',
        delivered_count=len(recommendations),
        stage_ms=stage_ms,
        retrieval_telemetry=retrieval_telemetry,
        snapshot=pipeline_snapshot,
        token_usage=token_usage,
        input_mode=input_mode,
        query_text=query_text if input_mode == 'free_text' else None,
        delivered_place_ids=[r.get('place_id') for r in recommendations],
    )
    LOG_METRIC.info(f'recommend_by_preferences {stage_ms}')
    LOG_RECOMMEND.info(
        f'Selesai: {len(recommendations)} rekomendasi dikirim ke client '
        f'(run_id={run_id}, llm_tokens={token_usage.get("total_tokens")})'
    )
    return token_usage, degradation, claim_verification


def _record_unfinished_run(
    *,
    run_id,
    user_id,
    status,
    reason,
    input_mode,
    query_text,
    valid_pills,
    stage_ms,
    request_t0,
):
    """Catat run yang berhenti tanpa rekomendasi (blocked / empty / error).

    Tanpa baris ini, permintaan yang gagal dilayani tidak terlihat di dashboard admin.
    Tidak pernah melempar: telemetri tidak boleh mengubah respons ke pengguna.
    """
    try:
        token_usage = summarize_llm_usage()
        total_ms = round((time.perf_counter() - request_t0) * 1000, 1)
        timings = dict(stage_ms, total_ms=total_ms)
        prefs_key = preferences_key_from_pills(valid_pills)
        log_recommendation_run_json(
            {
                'run_id': run_id,
                'user_id': user_id,
                'preferences_key': prefs_key,
                'status': status,
                'outcome_reason': reason,
                'delivered_count': 0,
                'stage_ms': timings,
                'token_usage': token_usage,
            }
        )
        record_pipeline_run(
            run_id=run_id or new_pipeline_run_id(),
            user_id=user_id,
            preferences_key=prefs_key,
            status=status,
            delivered_count=0,
            stage_ms=timings,
            retrieval_telemetry={},
            snapshot={},
            token_usage=token_usage,
            input_mode=input_mode,
            query_text=query_text if input_mode == 'free_text' else None,
            outcome_reason=reason,
        )
    except Exception as err:
        LOG_METRIC.debug(f'Gagal mencatat run tidak selesai: {err}')


def _intent_opening(valid_pills, user_intent_line, search_keywords):
    """Kalimat pembuka yang merangkum maksud pengguna; string kosong bila gagal."""
    try:
        return _build_user_intent_opening(
            [PILL_LABELS.get(p, p) for p in valid_pills],
            user_intent_line,
            search_keywords,
        )
    except Exception:
        LOG_RECOMMEND.exception('Gagal membuat kalimat pembuka intent')
        return ''


def _build_result_body(
    *,
    query,
    search_keywords,
    intent_opening,
    recommendations,
    other_options,
    run_id,
    degradation,
    token_usage,
    stage_ms,
    retrieval_telemetry,
    rerank_telemetry,
    rerank_backend,
    curation_telemetry,
    evidence_verification_telemetry,
    claim_verification,
    summary_stats,
):
    """Body JSON respons sukses: rekomendasi + telemetri pipeline untuk UI dan admin."""
    valid_pills = query.valid_pills
    result_body = {
        'intent_opening': intent_opening,
        'status': 'success',
        'preferences': valid_pills,
        'preference_activities': [p for p in valid_pills if p not in FACILITY_ATTRIBUTE_PILLS],
        'preference_attributes': [p for p in valid_pills if p in FACILITY_ATTRIBUTE_PILLS],
        'search_keywords': search_keywords,
        'llm_pipeline': {
            'run_id': run_id,
            'config': full_pipeline_config(),
            'degradation': degradation,
            'token_usage': token_usage,
            'stage_ms': dict(stage_ms),
            'retrieval': dict(retrieval_telemetry),
            'rerank': dict(rerank_telemetry, backend=rerank_backend),
            'curation': curation_telemetry,
            'evidence_verification': dict(
                evidence_verifier_config(),
                **evidence_verification_telemetry,
            ),
            'claim_verification': claim_verification,
            'need_coverage': summary_stats.get('need_coverage') or {},
            'citation_check': summary_stats.get('citation_check') or {},
            'semantic': dict(
                semantic_gate_config(),
                model_ready=semantic_model_available(),
                budget=semantic_encode_budget_state(),
            ),
        },
        'recommendations': recommendations,
        'other_options': other_options,
    }
    if query.response_message:
        result_body['message'] = query.response_message
    if query.query_handling.get('query_class'):
        result_body['query_handling'] = query_handling_for_api(query.query_handling)
    return result_body


def _release_request_state(
    evidence_verdicts_token,
    semantic_budget_token,
    llm_route_token,
    llm_usage_token,
    stage_ms,
    request_t0,
):
    """Selalu dijalankan di akhir request: reset context var, flush cache, metrik akhir."""
    _reset_evidence_verdicts(evidence_verdicts_token)
    reset_semantic_encode_budget(semantic_budget_token)
    if llm_route_token is not None:
        reset_llm_run_route(llm_route_token)
    if llm_usage_token is not None:
        reset_llm_usage_collection(llm_usage_token)
    # Vektor & verdict baru ditulis ke lapis file sekali per request, bukan
    # per kalimat, supaya request berikutnya tidak menghitung ulang.
    for flush_fn in (flush_semantic_cache,):
        try:
            flush_fn()
        except Exception as flush_err:
            LOG_RECOMMEND.warning(f'Gagal flush cache: {str(flush_err)[:120]}')
    try:
        if 'total_ms' not in stage_ms:
            stage_ms['total_ms'] = round((time.perf_counter() - request_t0) * 1000, 1)
        stage_ms.setdefault('rerank_backend', 'none')
        LOG_METRIC.info(f'recommend_by_preferences_final {stage_ms}')
    except Exception as metric_err:
        # Telemetry tidak boleh menggagalkan request yang sudah selesai.
        LOG_METRIC.debug(f'Gagal menulis metrik akhir: {metric_err}')


def _stream_curation(scored_candidates, query, retrieved, activity_pills, attribute_pills):
    """
    Jalankan curation bertahap sambil meneruskan event progress ('rerank', 'summary').
    Mengembalikan (lewat `yield from`) dict hasil curation.
    """
    curation_gen = _start_curation(
        scored_candidates, query, retrieved, activity_pills, attribute_pills
    )
    progress_sent = False
    while True:
        try:
            _event, batch_size = next(curation_gen)
        except StopIteration as done:
            outcome = done.value
            break
        if not progress_sent:
            yield _recommendation_progress('rerank', shortlisted=batch_size)
            progress_sent = True
        LOG_RECOMMEND.info(f'Step 5: generate summary untuk {batch_size} shop...')
        yield _recommendation_progress('summary', shortlisted=batch_size)
    if not progress_sent:
        yield _recommendation_progress('rerank', shortlisted=0)
    return outcome


def recommendation_pipeline_events(prefs, _auth_user, query_text=''):
    """
    Pipeline RAG 3 fase. Dua jalur input SALING EKSKLUSIF per request:

      A. Jalur pill (seperti sebelumnya): `prefs` berisi pill aktivitas +
         atribut fasilitas dari PILL_MAPPING.
      B. Jalur free text: `query_text` (maks FREE_TEXT_MAX_CHARS) → LLM intent
         (keywords + dense_query); output langsung ke hybrid retrieval yang
         sama (BM25 + dense/ANN → RRF). Tidak ada upgrade otomatis ke pill.

      Fase 1 — Hard filter: wajib minimal 1 ulasan pipeline (Cofind + Google Places,
               get_reviews_for_recommendation_batch / REVIEW_BASED_MIN_REVIEWS=1).
      Fase 2 — Retrieval hybrid (BM25 + dense/ANN → RRF pada place_id; router
               strategi per kueri sudah dihapus, lihat retrieval/modes.py) + evidence keyword/semantic + Evidence Verifier kutipan
               (relevansi embedding + polaritas leksikal).
               Ranking kandidat = skor RRF; bukan total_score legacy.
               Top COFIND_RETRIEVAL_TOP_K toko; aktivitas+fasilitas query unified (daftar leksikal aktivitas ikut RRF).
      Fase 3 — Urutan RRF + Response Curation (generation/curation.py): kandidat teratas diringkas
               LLM bertahap, Claim Verifier membuang klaim tanpa bukti, lalu hanya toko yang
               terbukti mendukung kebutuhan pengguna yang lolos (1 sampai MAX_REC toko).

      Feedback thumbs (helpful / not_helpful) disimpan via API feedback ke DB untuk
      analitik, evaluasi admin, dan UI modal — tidak mem-filter toko di Fase 1/2/3.

    Generator: yield ('progress', payload) di tiap batas tahap, lalu tepat satu
    ('result', (body_dict, status_code)) di akhir. Autentikasi dan parsing body
    dilakukan pemanggil supaya generator ini bebas dari request context Flask.
    """
    request_t0 = time.perf_counter()
    stage_t0 = request_t0
    stage_ms = {}
    evidence_verdicts_token = None
    evidence_verification_telemetry = {}
    semantic_budget_token = begin_semantic_encode_budget()
    llm_usage_token = None
    llm_route_token = None
    pipeline_run_id = None
    input_mode = None
    valid_pills = []
    run_recorded = False
    user_id = (_auth_user or {}).get('id')

    def unfinished(status, reason):
        _record_unfinished_run(
            run_id=pipeline_run_id,
            user_id=user_id,
            status=status,
            reason=reason,
            input_mode=input_mode,
            query_text=query_text,
            valid_pills=valid_pills,
            stage_ms=stage_ms,
            request_t0=request_t0,
        )

    try:
        pipeline_run_id = new_pipeline_run_id()
        llm_usage_token = begin_llm_usage_collection()
        llm_route_token = begin_llm_run_route()

        from query.intent import normalize_free_text_query

        query_text = normalize_free_text_query(query_text)
        has_pills_input = bool(prefs)
        input_mode = 'pill' if has_pills_input else 'free_text'
        invalid = _validate_input(has_pills_input, bool(query_text))
        if invalid:
            yield invalid
            return

        exit_outcome = None
        if has_pills_input:
            # Pill tidak dikenali (400) adalah input rusak, bukan hasil run: tidak dicatat.
            query, early_exit = _parse_pill_query(prefs)
        else:
            # --- Jalur free text: deteksi intent via LLM sebelum Fase 2 ---
            yield _recommendation_progress('intent')
            query, early_exit, exit_outcome = _parse_free_text_query(query_text, stage_ms)
        if early_exit:
            if exit_outcome:
                unfinished(*exit_outcome)
            yield early_exit
            return

        valid_pills = query.valid_pills
        if COFIND_DEV_LLM_STRICT and not llm_is_available():
            unfinished('error', 'llm_strict_unavailable')
            yield _result(
                {
                    'status': 'error',
                    'message': 'LLM strict mode aktif tetapi LLM tidak tersedia.',
                    'recommendations': [],
                },
                503,
            )
            return

        # Probe LLM berjalan paralel dengan pemuatan data; hasilnya dipakai sebelum ringkasan.
        llm_probe_future = start_llm_probe()

        activity_pills, attribute_pills = _split_preference_pills(valid_pills)
        LOG_RECOMMEND.info(f'Pills: {valid_pills}')
        yield _recommendation_progress('start')

        # Umpan balik not_helpful (thumbs-down) dicatat ke DB lewat
        # /api/recommend-by-preferences/feedback (upsert_recommendation_feedback) untuk
        # analitik, ringkasan admin, dan state UI modal — BUKAN filter hard retrieval.
        # Toko yang pernah not_helpful tetap diload di Fase 1 (_build_profiles_for_recommendation
        # tanpa excluded_place_ids dari feedback). Jika toko itu tetap lolos Response Curation,
        # rekomendasi tetap dikirim ke client.

        # --- Fase 1: hard filter (min review pipeline; bukan exclude not_helpful) ---
        profiles = _load_profiles(stage_ms, stage_t0)
        if profiles is None:
            unfinished('error', 'empty_corpus')
            yield _result({'status': 'error', 'message': 'Data coffee shop kosong.'}, 500)
            return
        stage_t0 = time.perf_counter()
        yield _recommendation_progress('profiles', shops_with_reviews=len(profiles))

        # --- Fase 2: Hybrid retrieval (BM25 + dense/ANN → RRF murni; quality opsional via env) ---
        retrieved = _retrieve_candidates(
            profiles, query, has_pills_input, activity_pills, attribute_pills
        )
        scored_candidates = _build_candidate_evidence(
            retrieved, valid_pills, activity_pills, attribute_pills, stage_ms
        )
        verdicts, evidence_verification_telemetry = _verify_candidate_evidence(
            scored_candidates, query, has_pills_input, stage_ms
        )
        if verdicts:
            evidence_verdicts_token = _set_evidence_verdicts(verdicts)
        stage_ms['hybrid_retrieval_ms'] = round((time.perf_counter() - stage_t0) * 1000, 1)
        stage_t0 = time.perf_counter()
        _log_phase2(scored_candidates, retrieved.telemetry, evidence_verification_telemetry)
        yield _recommendation_progress('scoring', candidates=len(scored_candidates))

        if not scored_candidates:
            unfinished('empty', 'no_candidates')
            yield _recommendation_progress('done', shortlisted=0)
            yield _result(
                {
                    'status': 'success',
                    'message': _no_match_message(query, has_pills_input),
                    'recommendations': [],
                },
                200,
            )
            return

        # --- Fase 3: urutan RRF + Response Curation + ringkasan terverifikasi ---
        # Tanpa reranker: urutan = skor RRF. Kandidat diproses bertahap dari pool teratas;
        # hanya toko yang lolos curation (1 sampai MAX_REC) yang sampai ke pengguna.
        _await_llm_route(llm_probe_future, stage_ms)

        rerank_backend = 'rrf'
        rerank_telemetry = {}
        curation_t0 = time.perf_counter()
        outcome = yield from _stream_curation(
            scored_candidates, query, retrieved, activity_pills, attribute_pills
        )
        recommendations = outcome['recommendations']
        summary_stats = outcome['summary_stats']
        curation_telemetry = outcome['telemetry']
        prepare_ms = _log_curation(curation_telemetry, recommendations, stage_ms, rerank_backend)

        if not recommendations:
            unfinished('empty', 'curation_dropped_all')
            yield _recommendation_progress('done', shortlisted=0)
            yield _result(
                {
                    'status': 'success',
                    'message': _no_match_message(query, has_pills_input),
                    'recommendations': [],
                    'llm_pipeline': {'curation': curation_telemetry},
                },
                200,
            )
            return

        stage_ms['llm_summary_ms'] = round(
            (time.perf_counter() - curation_t0) * 1000 - prepare_ms, 1
        )
        token_usage, degradation, claim_verification = _record_run_metrics(
            run_id=pipeline_run_id,
            user_id=user_id,
            valid_pills=valid_pills,
            recommendations=recommendations,
            summary_stats=summary_stats,
            stage_ms=stage_ms,
            request_t0=request_t0,
            retrieval_telemetry=retrieved.telemetry,
            evidence_verification_telemetry=evidence_verification_telemetry,
            rerank_backend=rerank_backend,
            rerank_telemetry=rerank_telemetry,
            input_mode=input_mode,
            query_text=query_text,
        )
        run_recorded = True

        other_options = _build_other_options_from_phase2(
            scored_candidates,
            [r.get('place_id') for r in recommendations],
        )
        intent_opening = _intent_opening(
            valid_pills, query.user_intent_line, retrieved.query_tokens
        )

        yield _recommendation_progress('done', delivered=len(recommendations))
        result_body = _build_result_body(
            query=query,
            search_keywords=retrieved.query_tokens,
            intent_opening=intent_opening,
            recommendations=recommendations,
            other_options=other_options,
            run_id=pipeline_run_id,
            degradation=degradation,
            token_usage=token_usage,
            stage_ms=stage_ms,
            retrieval_telemetry=retrieved.telemetry,
            rerank_telemetry=rerank_telemetry,
            rerank_backend=rerank_backend,
            curation_telemetry=curation_telemetry,
            evidence_verification_telemetry=evidence_verification_telemetry,
            claim_verification=claim_verification,
            summary_stats=summary_stats,
        )
        yield ('result', (result_body, 200))

    except Exception as e:
        LOG_RECOMMEND.exception('Pipeline rekomendasi gagal')
        if not run_recorded:
            unfinished('error', type(e).__name__)
        yield ('result', ({'status': 'error', 'message': str(e), 'recommendations': []}, 500))
    finally:
        _release_request_state(
            evidence_verdicts_token,
            semantic_budget_token,
            llm_route_token,
            llm_usage_token,
            stage_ms,
            request_t0,
        )
