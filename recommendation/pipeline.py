"""Generator event pipeline rekomendasi pill / free-text."""

from __future__ import annotations

import time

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
      Query Intent Classifier — pilih strategi sparse / dense / hybrid per kueri.
      Fase 2 — Retrieval sesuai strategi (BM25 dan/atau dense/ANN → RRF pada
               place_id) + evidence keyword/semantic + Evidence Verifier kutipan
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
    llm_run_route = None
    pipeline_run_id = None
    try:
        pipeline_run_id = new_pipeline_run_id()
        llm_usage_token = begin_llm_usage_collection()
        llm_route_token = begin_llm_run_route()

        from query.expansion import free_text_expansion_tokens
        from query.intent import normalize_free_text_query

        query_text = normalize_free_text_query(query_text)
        has_pills_input = bool(prefs)
        has_query_text = bool(query_text)

        if not has_pills_input and not has_query_text:
            yield (
                'result',
                (
                    {
                        'status': 'error',
                        'message': 'Pilih pill preferensi atau isi kata kunci pencarian.',
                    },
                    400,
                ),
            )
            return
        if has_pills_input and has_query_text:
            # Frontend menjaga eksklusivitas pill vs free text; ini jaring kedua
            # defensif di backend bila klien lama/custom mengirim keduanya.
            yield (
                'result',
                (
                    {
                        'status': 'error',
                        'message': 'Kirim salah satu: pill preferensi atau kata kunci pencarian, tidak keduanya.',
                    },
                    400,
                ),
            )
            return

        free_text_keywords = []
        free_text_expansion = []
        free_text_dense_query = ''
        free_text_telemetry = {}
        orchestrated = None
        user_intent_line = ''
        free_text_query_handling = {}
        free_text_response_message = None
        free_text_summary_framing = None
        user_needs = []
        intent_needs_raw = []

        if has_pills_input:
            from query.pill_aliases import normalize_pill_keys

            prefs = normalize_pill_keys(prefs)
            valid_pills = [p for p in prefs if p in PILL_MAPPING]
            if not valid_pills:
                yield (
                    'result',
                    (
                        {
                            'status': 'error',
                            'message': f'Preferensi tidak dikenali: {", ".join(prefs)}',
                        },
                        400,
                    ),
                )
                return
            from generation.need_evidence import needs_from_pills

            user_needs = needs_from_pills(
                valid_pills,
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
            )
        else:
            # --- Jalur free text: deteksi intent via LLM sebelum Fase 2 ---
            yield _recommendation_progress('intent')
            guard_decision = evaluate_input_guardrails(query_text)
            if guard_decision.blocked:
                free_text_query_handling = policy_handling_from_guardrail(guard_decision)
                free_text_telemetry = {
                    'backend': 'guardrail',
                    'query_class': free_text_query_handling.get('query_class'),
                    'query_class_source': 'guardrail',
                    'guardrail_risk': guard_decision.risk,
                }
                yield (
                    'result',
                    (
                        {
                            'status': 'success',
                            'message': guard_decision.response_message,
                            'recommendations': [],
                            'query_handling': query_handling_for_api(free_text_query_handling),
                        },
                        200,
                    ),
                )
                return

            intent_t0 = time.perf_counter()
            intent_result = extract_search_intent(
                query_text,
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
                chat_fn=_llm_chat_for_pipeline,
                parse_json_fn=_parse_llm_json_with_repair,
                max_tokens=700,
            )
            intent_needs_raw = list(intent_result.get('needs') or [])
            stage_ms['intent_ms'] = round((time.perf_counter() - intent_t0) * 1000, 1)
            free_text_telemetry = intent_result.get('telemetry') or {}
            free_text_telemetry['intent_hint_pill'] = intent_result.get('matched_pill')
            free_text_telemetry['intent_hint_attributes'] = (
                intent_result.get('matched_attribute_pills') or []
            )
            intent_backend = (intent_result.get('telemetry') or {}).get('backend')
            llm_class_trusted = intent_backend == 'llm'
            free_text_query_handling = merge_query_classification(
                query_text,
                llm_query_class=intent_result.get('query_class'),
                llm_classification_trusted=llm_class_trusted,
                impossible_detail=intent_result.get('impossible_detail'),
                alternative_keywords=intent_result.get('alternative_keywords'),
            )
            free_text_telemetry['query_class'] = free_text_query_handling.get('query_class')
            free_text_telemetry['query_class_source'] = free_text_query_handling.get(
                'query_class_source',
            )
            free_text_response_message = free_text_query_handling.get('response_message')
            free_text_summary_framing = free_text_query_handling.get('summary_framing')
            LOG_RECOMMEND.info(
                f'Free text intent: query={query_text!r} backend={free_text_telemetry.get("backend")} '
                f'hint_pill={intent_result.get("matched_pill")} '
                f'keywords={intent_result.get("keywords")} '
                f'query_class={free_text_telemetry.get("query_class")}'
            )

            if free_text_query_handling.get('early_exit'):
                yield (
                    'result',
                    (
                        {
                            'status': 'success',
                            'message': free_text_response_message,
                            'recommendations': [],
                            'query_handling': query_handling_for_api(free_text_query_handling),
                        },
                        200,
                    ),
                )
                return

            from query.orchestrator import orchestrate_free_text_search

            orchestrated = orchestrate_free_text_search(query_text, intent_result)
            intent_result = orchestrated.intent or intent_result
            free_text_telemetry.update(orchestrated.telemetry or {})

            valid_pills = []
            user_intent_line = query_text
            free_text_keywords = list(orchestrated.keywords or [])
            free_text_dense_query = str(orchestrated.dense_query or '').strip() or query_text
            free_text_orchestration = {
                'patterns': list(orchestrated.patterns or ()),
                'attribute_pill_hints': list(orchestrated.attribute_pill_hints or ()),
                'activity_pill_hints': list(orchestrated.activity_pill_hints or ()),
                'min_google_rating': orchestrated.min_google_rating,
            }
            free_text_telemetry['query_orchestration'] = free_text_orchestration

            if free_text_query_handling.get('query_class') == QUERY_CLASS_FALSE_PRESUP:
                adjusted = apply_false_presupposition_retrieval(
                    raw_query=query_text,
                    keywords=free_text_keywords,
                    dense_query=free_text_dense_query,
                    alternative_keywords=free_text_query_handling.get('alternative_keywords') or [],
                )
                free_text_keywords = adjusted['keywords']
                free_text_dense_query = adjusted['dense_query']

            free_text_expansion = free_text_expansion_tokens(
                intent_result,
                original_tokens=free_text_keywords,
            )
            orch_exp = [
                str(t).strip()
                for t in (orchestrated.keyword_expansions or [])
                if str(t or '').strip()
            ]
            if orch_exp:
                seen_exp = {t.lower() for t in free_text_expansion}
                for token in orch_exp:
                    low = token.lower()
                    if low in seen_exp:
                        continue
                    seen_exp.add(low)
                    free_text_expansion.append(token)
            free_text_telemetry['keyword_expansions'] = free_text_expansion
            # Kebutuhan bermakna user (bukan token retrieval) untuk bukti per need + ringkasan.
            from generation.need_evidence import needs_from_intent

            user_needs = needs_from_intent(
                intent_needs_raw,
                fallback_keywords=free_text_keywords,
            )
            free_text_telemetry['needs'] = [
                {'label': n['label'], 'query': n['query']} for n in user_needs
            ]

            if not free_text_keywords:
                yield (
                    'result',
                    (
                        {
                            'status': 'success',
                            'message': 'Kata kunci terlalu umum, coba kata kunci lain atau pilih pill preferensi.',
                            'recommendations': [],
                        },
                        200,
                    ),
                )
                return

        if COFIND_DEV_LLM_STRICT and not llm_is_available():
            yield (
                'result',
                (
                    {
                        'status': 'error',
                        'message': 'LLM strict mode aktif tetapi LLM tidak tersedia.',
                        'recommendations': [],
                    },
                    503,
                ),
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

        MAX_REC = 3

        # --- Fase 1: hard filter (min review pipeline; bukan exclude not_helpful) ---
        # Profil seluruh korpus di-cache di memori selama data sumber (ulasan, vote, toko)
        # tidak berubah; lihat retrieval/profile_cache.py.
        from retrieval.profile_cache import cached_profiles

        profile_fetch_t0 = time.perf_counter()
        loaded = cached_profiles(
            load_place_ids=_load_all_place_ids,
            load_facilities=load_facilities_index,
            build_profiles=_build_profiles_for_recommendation,
        )
        all_place_ids = loaded['place_ids']
        if not all_place_ids:
            yield ('result', ({'status': 'error', 'message': 'Data coffee shop kosong.'}, 500))
            return
        profiles = loaded['profiles']
        stage_ms['profile_cache'] = loaded['cache']
        stage_ms['profile_fetch_ms'] = round((time.perf_counter() - profile_fetch_t0) * 1000, 1)
        stage_ms['profile_load_ms'] = round((time.perf_counter() - stage_t0) * 1000, 1)
        stage_t0 = time.perf_counter()

        yield _recommendation_progress(
            'profiles',
            shops_with_reviews=len(profiles),
        )

        # --- Fase 2: Hybrid retrieval (BM25 + dense/ANN → RRF murni; quality opsional via env) ---
        if has_pills_input:
            retrieval = retrieve_top_k(
                profiles,
                valid_pills,
                pill_labels=PILL_LABELS,
                pill_mapping=PILL_MAPPING,
                top_k=retrieval_top_k(),
                activity_pills=activity_pills,
                attribute_pills=attribute_pills,
            )
        else:
            from query.orchestrator import quality_by_place_for_orchestration

            orch_quality = {}
            if orchestrated is not None:
                orch_quality = quality_by_place_for_orchestration(
                    profiles,
                    orchestrated,
                )
            # Pill fasilitas untuk lajur atribut: petunjuk orkestrator + intent LLM + frasa
            # fasilitas yang muncul di kueri / kata kunci (deteksi leksikal, sadar negasi).
            from retrieval.hybrid import attribute_pills_in_text

            free_text_attribute_pills = list(
                dict.fromkeys(
                    p
                    for p in (
                        *((free_text_orchestration or {}).get('attribute_pill_hints') or ()),
                        *(free_text_telemetry.get('intent_hint_attributes') or ()),
                        *attribute_pills_in_text(
                            [user_intent_line, *(free_text_keywords or [])],
                            PILL_MAPPING,
                            sorted(FACILITY_ATTRIBUTE_PILLS),
                        ),
                    )
                    if p in PILL_MAPPING and p in FACILITY_ATTRIBUTE_PILLS
                )
            )
            free_text_telemetry['attribute_pills'] = free_text_attribute_pills
            retrieval = retrieve_top_k_by_text(
                profiles,
                query_tokens=free_text_keywords,
                dense_query_text=free_text_dense_query,
                top_k=retrieval_top_k(),
                expansion_tokens=free_text_expansion,
                quality_by_place=orch_quality or None,
                attribute_pills=free_text_attribute_pills,
                pill_mapping=PILL_MAPPING,
            )
        retrieval_telemetry = dict(
            retrieval.get('telemetry') or {},
            free_text=free_text_telemetry,
        )
        query_tokens = retrieval.get('query_tokens') or []
        # NB: `query_text` di sini SENGAJA menimpa parameter free-text mentah di
        # atas — dari titik ini sampai akhir fungsi, `query_text` berarti teks
        # dense query hasil retrieval (konsisten dengan jalur pill sebelumnya).
        query_text = retrieval.get('query_text') or ''
        activity_tokens = retrieval.get('activity_tokens') or []
        attribute_tokens = retrieval.get('attribute_tokens') or []
        activity_query_text = retrieval.get('activity_query_text') or query_text
        activity_matcher = retrieval.get('activity_matcher') or compile_activity_matcher(
            activity_pills,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
        )
        search_keywords = query_tokens
        # Satu query pgvector + satu mget Redis untuk semua kandidat (bukan per toko).
        from retrieval.dense import prefetch_review_vectors

        prefetch_t0 = time.perf_counter()
        try:
            retrieval_telemetry['embedding_prefetch'] = prefetch_review_vectors(
                [
                    (item.get('profile') or {}).get('reviews') or []
                    for item in retrieval.get('candidates') or []
                ]
            )
        except Exception as err:  # prefetch hanya optimasi; jangan gagalkan request
            retrieval_telemetry['embedding_prefetch'] = {'error': str(err)[:160]}
        stage_ms['embedding_prefetch_ms'] = round((time.perf_counter() - prefetch_t0) * 1000, 1)
        scored_candidates = []
        for item in retrieval.get('candidates') or []:
            profile = item.get('profile') or {}
            score_detail = dict(item.get('score_detail') or {})
            keyword_detail = build_evidence_keyword_detail(
                profile,
                valid_pills,
                search_keywords=query_tokens,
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
                query_text=query_text,
                query_tokens=query_tokens,
                activity_tokens=activity_tokens,
                activity_query_text=activity_query_text,
                attribute_tokens=attribute_tokens,
                activity_matcher=activity_matcher,
                activity_pills=activity_pills,
                attribute_pills=attribute_pills,
            )
            review_ev = _build_review_based_evidence(
                profile,
                score_detail,
                valid_pills,
                search_keywords=query_tokens,
            )
            retrieval_ev['pill_stats'] = review_ev.get('pill_stats') or []
            if review_ev.get('positive_review_quotes'):
                retrieval_ev['positive_review_quotes'] = _merge_quote_rows(
                    retrieval_ev.get('positive_review_quotes'),
                    review_ev.get('positive_review_quotes'),
                )
            attached_evidence = retrieval_ev
            shop = {
                'place_id': item.get('place_id'),
                'name': item.get('name') or profile.get('name') or '',
                'score': item.get('score', 0),
                'profile': profile,
                'score_detail': score_detail,
                'evidence': _enrich_evidence_with_profile_context(
                    attached_evidence,
                    profile,
                ),
            }
            _attach_pill_coverage(shop, valid_pills)
            scored_candidates.append(shop)
        sentiment_t0 = time.perf_counter()
        verdicts, evidence_verification_telemetry = _run_evidence_verification(
            scored_candidates,
            valid_pills,
            free_text=user_intent_line if not has_pills_input else '',
            keywords=free_text_keywords if not has_pills_input else (),
        )
        if verdicts:
            evidence_verdicts_token = _set_evidence_verdicts(verdicts)
        stage_ms['evidence_verification_ms'] = round((time.perf_counter() - sentiment_t0) * 1000, 1)
        stage_ms['hybrid_retrieval_ms'] = round((time.perf_counter() - stage_t0) * 1000, 1)
        stage_t0 = time.perf_counter()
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
        yield _recommendation_progress('scoring', candidates=len(scored_candidates))

        if not scored_candidates:
            yield _recommendation_progress('done', shortlisted=0)
            yield (
                'result',
                (
                    {
                        'status': 'success',
                        'message': _MANUAL_UNCLEAR_MESSAGE,
                        'recommendations': [],
                    },
                    200,
                ),
            )
            return

        # --- Fase 3: urutan RRF + Response Curation + ringkasan terverifikasi ---
        # Tanpa reranker: urutan = skor RRF. Kandidat diproses bertahap dari pool teratas;
        # hanya toko yang lolos curation (1 sampai MAX_REC) yang sampai ke pengguna.
        probe_t0 = time.perf_counter()
        llm_run_route = finish_llm_probe(llm_probe_future)
        stage_ms['llm_probe_wait_ms'] = round((time.perf_counter() - probe_t0) * 1000, 1)
        stage_ms['llm_run_route'] = llm_run_route.mode
        stage_ms['llm_probe_reason'] = llm_run_route.reason
        if llm_run_route.hf_error_snippet:
            stage_ms['llm_probe_hf_error'] = llm_run_route.hf_error_snippet[:120]
        route_log = f'LLM route run: {llm_run_route.mode} (reason={llm_run_route.reason})'
        if llm_run_route.hf_error_snippet and llm_run_route.mode == 'gemini':
            route_log += f' hf_err={llm_run_route.hf_error_snippet[:100]}'
        LOG_RECOMMEND.info(route_log)
        if llm_run_route.mode == 'off':
            LOG_RECOMMEND.info(
                'LLM probe: fase LLM (intent/summary) memakai fallback '
                'hybrid/deterministik untuk run ini.'
            )

        from generation.curation import run_batched_curation

        rerank_backend = 'rrf'
        rerank_telemetry = {}
        curation_t0 = time.perf_counter()
        curation_gen = run_batched_curation(
            scored_candidates,
            max_rec=MAX_REC,
            prepare=lambda shop: _prepare_curation_candidate(
                shop,
                valid_pills,
                activity_pills,
                attribute_pills,
                activity_tokens=activity_tokens,
                activity_matcher=activity_matcher,
            ),
            summarize=lambda batch: _generate_llm_review_summary(
                batch,
                valid_pills,
                search_keywords=query_tokens,
                user_intent_line=user_intent_line or None,
                summary_framing=free_text_summary_framing,
                needs=user_needs,
            ),
            activity_pills=activity_pills,
            attribute_pills=attribute_pills,
            activity_matcher=activity_matcher,
            pill_mapping=PILL_MAPPING,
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
        recommendations = outcome['recommendations']
        summary_stats = outcome['summary_stats']
        curation_telemetry = outcome['telemetry']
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
        if not progress_sent:
            yield _recommendation_progress('rerank', shortlisted=0)

        if not recommendations:
            yield _recommendation_progress('done', shortlisted=0)
            yield (
                'result',
                (
                    {
                        'status': 'success',
                        'message': _MANUAL_UNCLEAR_MESSAGE,
                        'recommendations': [],
                        'llm_pipeline': {'curation': curation_telemetry},
                    },
                    200,
                ),
            )
            return

        stage_ms['llm_summary_ms'] = round(
            (time.perf_counter() - curation_t0) * 1000 - prepare_ms, 1
        )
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
            'run_id': pipeline_run_id,
            'user_id': _auth_user.get('id'),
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
            run_id=pipeline_run_id or new_pipeline_run_id(),
            user_id=_auth_user.get('id'),
            preferences_key=prefs_key,
            status='success',
            delivered_count=len(recommendations),
            stage_ms=stage_ms,
            retrieval_telemetry=retrieval_telemetry,
            snapshot=pipeline_snapshot,
            token_usage=token_usage,
        )
        LOG_METRIC.info(f'recommend_by_preferences {stage_ms}')
        LOG_RECOMMEND.info(
            f'Selesai: {len(recommendations)} rekomendasi dikirim ke client '
            f'(run_id={pipeline_run_id}, llm_tokens={token_usage.get("total_tokens")})'
        )

        other_options = _build_other_options_from_phase2(
            scored_candidates,
            [r.get('place_id') for r in recommendations],
        )

        try:
            intent_opening = _build_user_intent_opening(
                [PILL_LABELS.get(p, p) for p in valid_pills],
                user_intent_line,
                search_keywords,
            )
        except Exception:
            LOG_RECOMMEND.exception('Gagal membuat kalimat pembuka intent')
            intent_opening = ''

        yield _recommendation_progress('done', delivered=len(recommendations))
        result_body = {
            'intent_opening': intent_opening,
            'status': 'success',
            'preferences': valid_pills,
            'preference_activities': [p for p in valid_pills if p not in FACILITY_ATTRIBUTE_PILLS],
            'preference_attributes': [p for p in valid_pills if p in FACILITY_ATTRIBUTE_PILLS],
            'search_keywords': search_keywords,
            'llm_pipeline': {
                'run_id': pipeline_run_id,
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
        if free_text_response_message:
            result_body['message'] = free_text_response_message
        if free_text_query_handling.get('query_class'):
            result_body['query_handling'] = query_handling_for_api(free_text_query_handling)
        yield ('result', (result_body, 200))

    except Exception as e:
        LOG_RECOMMEND.exception('Pipeline rekomendasi gagal')
        yield ('result', ({'status': 'error', 'message': str(e), 'recommendations': []}, 500))
    finally:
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
