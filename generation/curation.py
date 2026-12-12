"""
Response Curation: menyaring, mencocokkan, dan menyusun data valid menjadi jawaban utuh.

Urutan akhir rekomendasi = jumlah need yang didukung ulasan (menurun), lalu ranking RRF.
Tahap ini menentukan toko mana (1 sampai 3) yang layak sampai ke pengguna, berdasarkan
bukti ulasan, tanpa model tambahan:

  1. precheck (sebelum ringkasan LLM, murni leksikal): toko yang kutipannya menolak aktivitas
     yang diminta dibuang supaya tidak membuang panggilan LLM.
  2. curate (setelah ringkasan + cek sitasi / Claim Verifier opsional): toko lolos bila ringkasan akhirnya masih ada
     dan kutipan/konteks yang selamat mendukung kebutuhan pengguna:
       - pill aktivitas  -> ada kutipan dengan sinyal aktivitas;
       - pill fasilitas  -> ada ulasan yang menyebut fasilitas (sadar negasi; "buka 24 jam"
                            juga dari jam buka profil);
       - aktivitas + fasilitas -> cukup salah satu didukung;
       - verdict need didukung/campuran (semantik, tervalidasi data) -> lolos di jalur mana pun;
       - tanpa pill tetapi ada need -> minimal satu need didukung, bila tidak toko dibuang;
       - tanpa pill dan tanpa need (teks bebas umum) -> cukup ada kutipan bukti.

Pemanggil (recommendation/pipeline.py) memproses kandidat bertahap dari pool teratas RRF sampai
terkumpul MAX_REC toko, sehingga toko urutan 4-5 bisa menggantikan yang gugur.

Env:
  COFIND_CURATION_POOL   jumlah kandidat RRF teratas yang boleh dipertimbangkan (default 5)
"""

from __future__ import annotations

import os
import time
from typing import Any, Callable, Dict, Generator, List, Optional, Sequence, Tuple

REASON_CONTRADICTION = 'contradiction'
REASON_NO_SUMMARY = 'no_summary'
REASON_NO_QUOTES = 'no_quotes'
REASON_NO_NEED_EVIDENCE = 'no_need_evidence'


_SUPPORTED_NEED_VERDICTS = ('didukung', 'campuran')


def _entry_needs(entry: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list((entry.get('need_coverage') or {}).get('needs') or [])


def supported_need_labels(entry: Dict[str, Any]) -> List[str]:
    """Label need yang verdict akhirnya (LLM, divalidasi data) didukung ulasan."""
    return [
        n.get('label') for n in _entry_needs(entry) if n.get('verdict') in _SUPPORTED_NEED_VERDICTS
    ]


def curation_pool_size(default: int = 5) -> int:
    raw = (os.getenv('COFIND_CURATION_POOL') or '').strip()
    try:
        value = int(raw) if raw else default
    except ValueError:
        value = default
    return max(1, min(20, value))


def _quote_text(row: Any) -> str:
    if isinstance(row, dict):
        return str(row.get('quote') or row.get('text') or '').strip()
    return str(row or '').strip()


def entry_evidence_texts(entry: Dict[str, Any]) -> List[str]:
    """Teks bukti satu rekomendasi: kutipan tampil + konteks yang dipakai Claim Verifier."""
    from generation.claim_verifier import faithfulness_context_quotes

    evidence = entry.get('supporting_evidence') or {}
    texts: List[str] = []
    seen = set()
    for row in evidence.get('modal_display_quotes') or []:
        text = _quote_text(row)
        if text and text not in seen:
            seen.add(text)
            texts.append(text)
    for text in faithfulness_context_quotes(evidence):
        if text not in seen:
            seen.add(text)
            texts.append(text)
    return texts


def activity_supported(texts: Sequence[str], activity_matcher: Optional[dict]) -> bool:
    from retrieval.hybrid import text_has_activity_signal

    if not activity_matcher:
        return False
    return any(text_has_activity_signal(text, activity_matcher) for text in texts)


def attribute_supported(
    texts: Sequence[str],
    attribute_pills: Sequence[str],
    pill_mapping: Dict[str, dict],
    *,
    opening_hours: str = '',
) -> List[str]:
    """Pill fasilitas yang punya bukti di `texts` (atau jam buka untuk 24 jam)."""
    from generation.coverage import hours_indicate_24_7
    from retrieval.hybrid import _phrase_regex, attribute_phrases, review_supports_attribute

    supported: List[str] = []
    for pill in attribute_pills or []:
        if pill == 'buka_24_jam' and hours_indicate_24_7(opening_hours):
            supported.append(pill)
            continue
        pattern = _phrase_regex(attribute_phrases(pill, pill_mapping))
        if pattern is not None and any(review_supports_attribute(t, pattern) for t in texts):
            supported.append(pill)
    return supported


def curate_entry(
    entry: Dict[str, Any],
    *,
    activity_pills: Sequence[str],
    attribute_pills: Sequence[str],
    activity_matcher: Optional[dict],
    pill_mapping: Dict[str, dict],
    opening_hours: str = '',
) -> Tuple[bool, Optional[str], Dict[str, Any]]:
    """Putuskan satu rekomendasi: (lolos, alasan_dibuang, rincian)."""
    detail: Dict[str, Any] = {}
    if not str(entry.get('explanation') or '').strip():
        return False, REASON_NO_SUMMARY, detail
    evidence = entry.get('supporting_evidence') or {}
    if not (evidence.get('modal_display_quotes') or []):
        return False, REASON_NO_QUOTES, detail

    texts = entry_evidence_texts(entry)
    needs_activity = bool(activity_pills)
    needs_attribute = bool(attribute_pills)

    # Verdict need (bukti semantik yang sudah divalidasi) setara bukti leksikal pill:
    # kutipan modal kini berupa klausa need yang belum tentu memuat kata kunci pill.
    supported_needs = supported_need_labels(entry)
    if supported_needs:
        detail['need_supported'] = supported_needs
        return True, None, detail

    if not needs_activity and not needs_attribute:
        # Teks bebas tanpa pill: bila user menyebut kebutuhan (need) dan tidak satu pun
        # didukung ulasan, toko tidak direkomendasikan (jujur: tidak ada datanya).
        if _entry_needs(entry):
            return False, REASON_NO_NEED_EVIDENCE, detail
        return True, None, detail  # tanpa need: bukti kutipan sudah cukup

    ok_activity = needs_activity and activity_supported(texts, activity_matcher)
    attr_hits = (
        attribute_supported(texts, attribute_pills, pill_mapping, opening_hours=opening_hours)
        if needs_attribute
        else []
    )
    detail['activity_supported'] = bool(ok_activity)
    detail['attribute_supported'] = attr_hits
    if ok_activity or attr_hits:
        return True, None, detail
    return False, REASON_NO_NEED_EVIDENCE, detail


def curate_entries(
    entries: Sequence[Dict[str, Any]],
    *,
    activity_pills: Sequence[str],
    attribute_pills: Sequence[str],
    activity_matcher: Optional[dict],
    pill_mapping: Dict[str, dict],
    hours_by_place: Optional[Dict[str, str]] = None,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Kembalikan (entri lolos berurutan, daftar dibuang beserta alasan)."""
    kept: List[Dict[str, Any]] = []
    dropped: List[Dict[str, Any]] = []
    for entry in entries or []:
        pid = str(entry.get('place_id') or '')
        ok, reason, detail = curate_entry(
            entry,
            activity_pills=activity_pills,
            attribute_pills=attribute_pills,
            activity_matcher=activity_matcher,
            pill_mapping=pill_mapping,
            opening_hours=(hours_by_place or {}).get(pid, ''),
        )
        if ok:
            kept.append(entry)
        else:
            dropped.append({'place_id': pid, 'name': entry.get('name'), 'reason': reason, **detail})
    return kept, dropped


def merge_summary_stats(parts: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Gabungkan statistik ringkasan dari beberapa batch."""
    merged: Dict[str, Any] = {'summary_llm_count': 0, 'summary_fallback_count': 0}
    cv: Dict[str, Any] = {
        'enabled': False,
        'shops': 0,
        'checked': 0,
        'dropped': 0,
        'trimmed': 0,
        'fallback_lexical': 0,
        'fallback_quote_only': 0,
        'ms': 0.0,
        'per_shop': [],
    }
    for stats in parts:
        for key in ('summary_llm_count', 'summary_fallback_count'):
            merged[key] += int((stats or {}).get(key) or 0)
        part = (stats or {}).get('claim_verification') or {}
        cv['enabled'] = cv['enabled'] or bool(part.get('enabled'))
        for key in (
            'shops',
            'checked',
            'dropped',
            'trimmed',
            'fallback_lexical',
            'fallback_quote_only',
        ):
            cv[key] += int(part.get(key) or 0)
        cv['ms'] = round(cv['ms'] + float(part.get('ms') or 0.0), 1)
        cv['per_shop'].extend(part.get('per_shop') or [])
    merged['claim_verification'] = cv
    need: Dict[str, Any] = {}
    for stats in parts:
        part = (stats or {}).get('need_coverage') or {}
        if not part.get('enabled'):
            continue
        if not need:
            need = {
                k: v
                for k, v in part.items()
                if k not in ('ms', 'guard_sentences', 'verdict_overrides')
            }
            need.update(ms=0.0, guard_sentences=0, verdict_overrides=0)
        need['ms'] = round(need['ms'] + float(part.get('ms') or 0.0), 1)
        need['guard_sentences'] += int(part.get('guard_sentences') or 0)
        need['verdict_overrides'] += int(part.get('verdict_overrides') or 0)
    merged['need_coverage'] = need or {'enabled': False}
    cc: Dict[str, Any] = {
        'enabled': False,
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
    for stats in parts:
        part = (stats or {}).get('citation_check') or {}
        cc['enabled'] = cc['enabled'] or bool(part.get('enabled'))
        for key in (
            'shops',
            'sentences',
            'kept',
            'dropped',
            'absence_sentences',
            'embedding_checks',
            'legacy_shops',
        ):
            cc[key] += int(part.get(key) or 0)
        for reason, count in (part.get('reasons') or {}).items():
            cc['reasons'][reason] = cc['reasons'].get(reason, 0) + int(count or 0)
        cc['per_shop'].extend(part.get('per_shop') or [])
    merged['citation_check'] = cc
    return merged


def run_batched_curation(
    candidates: Sequence[Dict[str, Any]],
    *,
    max_rec: int,
    prepare: Callable[[Dict[str, Any]], Optional[str]],
    summarize: Callable[[List[Dict[str, Any]]], Tuple[List[Dict[str, Any]], Dict[str, Any]]],
    activity_pills: Sequence[str],
    attribute_pills: Sequence[str],
    activity_matcher: Optional[dict],
    pill_mapping: Dict[str, dict],
    pool_size: Optional[int] = None,
) -> Generator[Tuple[str, int], None, Dict[str, Any]]:
    """
    Proses kandidat RRF bertahap sampai terkumpul `max_rec` toko yang lolos curation.

    `prepare(shop)` -> alasan dibuang (precheck leksikal) atau None. `summarize(batch)` ->
    (entri rekomendasi, statistik ringkasan). Generator menghasilkan ('batch', n_toko) sebelum
    tiap panggilan `summarize` dan mengembalikan dict hasil lewat StopIteration.value:
    {recommendations, summary_stats, telemetry}.
    """
    pool_size = pool_size or curation_pool_size()
    remaining = sorted(candidates, key=lambda c: -float(c.get('score') or 0.0))[:pool_size]
    dropped: List[Dict[str, Any]] = []
    summary_parts: List[Dict[str, Any]] = []
    recommendations: List[Dict[str, Any]] = []
    prepare_ms = 0.0
    batches = 0
    while remaining and len(recommendations) < max_rec:
        need = max_rec - len(recommendations)
        batch: List[Dict[str, Any]] = []
        started = time.perf_counter()
        while remaining and len(batch) < need:
            shop = remaining.pop(0)
            reason = prepare(shop)
            if reason:
                dropped.append(
                    {'place_id': shop.get('place_id'), 'name': shop.get('name'), 'reason': reason}
                )
                continue
            batch.append(shop)
        prepare_ms += (time.perf_counter() - started) * 1000
        if not batch:
            break
        batches += 1
        yield ('batch', len(batch))
        entries, stats = summarize(batch)
        summary_parts.append(stats)
        hours_by_place = {
            str(shop.get('place_id')): str(
                (shop.get('profile') or {}).get('opening_hours_display') or ''
            )
            for shop in batch
        }
        kept, batch_dropped = curate_entries(
            entries,
            activity_pills=activity_pills,
            attribute_pills=attribute_pills,
            activity_matcher=activity_matcher,
            pill_mapping=pill_mapping,
            hours_by_place=hours_by_place,
        )
        returned = {str(entry.get('place_id')) for entry in entries}
        for shop in batch:
            if str(shop.get('place_id')) not in returned:
                batch_dropped.append(
                    {
                        'place_id': shop.get('place_id'),
                        'name': shop.get('name'),
                        'reason': REASON_NO_QUOTES,
                    }
                )
        dropped.extend(batch_dropped)
        recommendations.extend(kept)
    # Toko yang mendukung lebih banyak need didahulukan; setara -> urutan RRF (sort stabil).
    rrf_order = [str(e.get('place_id')) for e in recommendations]
    recommendations.sort(key=lambda e: -len(supported_need_labels(e)))
    reordered = [str(e.get('place_id')) for e in recommendations] != rrf_order
    recommendations = recommendations[:max_rec]
    return {
        'recommendations': recommendations,
        'summary_stats': merge_summary_stats(summary_parts),
        'telemetry': {
            'pool': pool_size,
            'batches': batches,
            'reordered_by_need': reordered,
            'kept': len(recommendations),
            'dropped': dropped,
            'prepare_ms': round(prepare_ms, 1),
        },
    }
