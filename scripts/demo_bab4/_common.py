"""
Utilitas bersama skrip inspeksi BAB 4 (sub bab 4.3 - 4.8).

Semua skrip memanggil fungsi produksi yang sama dengan pipeline rekomendasi,
sehingga keluaran terminal dapat dipertanggungjawabkan sebagai bukti implementasi.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / '.env')

if not os.getenv('BAB4_VERBOSE'):
    # Log INFO pipeline mengotori keluaran terminal; set BAB4_VERBOSE=1 untuk menampilkannya.
    logging.disable(logging.INFO)

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding='utf-8')
    except Exception:  # pragma: no cover - stream tanpa reconfigure
        pass

WIDTH = 78
DEFAULT_PLACE_ID = 'ChIJhx6zl0BZHS4RGNla_oPoIJ0'  # Haruna Cafe


# --------------------------------------------------------------------------
# Format terminal
# --------------------------------------------------------------------------


def line(char: str = '-') -> str:
    return char * WIDTH


def banner(title: str) -> None:
    print()
    print(line('='))
    print(title)
    print(line('='))


def section(title: str) -> None:
    print()
    print(line())
    print(title)
    print(line())


def kv(key: str, value: Any, *, width: int = 26) -> None:
    print(f'  {key:<{width}}: {value}')


def block(text: str, *, indent: int = 6, width: int = WIDTH - 2) -> None:
    body = ' '.join(str(text or '').split())
    if not body:
        print(' ' * indent + '(kosong)')
        return
    print(textwrap.indent(textwrap.fill(body, width=max(20, width - indent)), ' ' * indent))


def clip(text: object, limit: int = 160) -> str:
    body = ' '.join(str(text or '').split())
    return body if len(body) <= limit else body[: limit - 1] + '…'


# --------------------------------------------------------------------------
# Argumen masukan: pill ATAU free text (saling eksklusif, seperti produksi)
# --------------------------------------------------------------------------


def parse_pills(raw: Optional[str]) -> List[str]:
    return [p.strip() for p in (raw or '').split(',') if p.strip()]


def add_route_args(parser: argparse.ArgumentParser) -> None:
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--pills', metavar='LIST', help='Pill dipisah koma, mis. kerja,wifi_kencang')
    group.add_argument('--query', metavar='TEXT', help='Free text (maks 100 karakter)')


# --------------------------------------------------------------------------
# Data Fase 1
# --------------------------------------------------------------------------


def load_profiles(place_ids: Optional[Sequence[str]] = None) -> Tuple[List[dict], List[str]]:
    """Profil toko (keluaran `_build_profiles_for_recommendation`) untuk semua / sebagian toko."""
    from features.facilities import load_facilities_index
    from recommendation.profiles import (
        _build_profiles_for_recommendation,
        _load_all_place_ids,
    )

    ids = list(place_ids) if place_ids else _load_all_place_ids()
    if not ids:
        raise RuntimeError('Tidak ada place_id - periksa DATABASE_URL pada .env.')
    return _build_profiles_for_recommendation(ids, facilities_index=load_facilities_index())


# --------------------------------------------------------------------------
# Bundel kueri: keluaran pre-retrieval persis seperti yang dipakai Fase 2
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class QueryBundle:
    route: str
    pills: Tuple[str, ...]
    activity_pills: Tuple[str, ...]
    attribute_pills: Tuple[str, ...]
    raw_query: str
    keywords: Tuple[str, ...]
    bm25_tokens: Tuple[str, ...]
    expansion_tokens: Tuple[str, ...]
    dense_text: str
    intent: Optional[dict]
    handling: Optional[dict]


class EarlyExit(Exception):
    """Kueri free text dihentikan sebelum retrieval (abstention / off-domain)."""

    def __init__(self, handling: dict):
        super().__init__(str(handling.get('response_message') or 'early exit'))
        self.handling = handling


def extract_intent(query: str) -> Tuple[str, dict, dict]:
    """Ekstraksi intent + klasifikasi kueri, identik dengan pipeline jalur free text."""
    from query.edge_cases import merge_query_classification
    from query.intent import extract_search_intent, normalize_free_text_query
    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.llm_io import (
        _llm_chat_for_pipeline,
        _parse_llm_json_with_repair,
    )

    raw = normalize_free_text_query(query)
    intent = extract_search_intent(
        raw,
        pill_labels=PILL_LABELS,
        pill_mapping=PILL_MAPPING,
        chat_fn=_llm_chat_for_pipeline,
        parse_json_fn=_parse_llm_json_with_repair,
    )
    backend = (intent.get('telemetry') or {}).get('backend')
    handling = merge_query_classification(
        raw,
        llm_query_class=intent.get('query_class'),
        llm_classification_trusted=backend == 'llm',
        impossible_detail=intent.get('impossible_detail'),
        alternative_keywords=intent.get('alternative_keywords'),
    )
    return raw, intent, handling


def build_query_bundle(pills: Sequence[str], query: str) -> QueryBundle:
    """Hasil pre-retrieval (token BM25, token expansion, teks dense) untuk satu kueri."""
    from query.expansion import free_text_expansion_tokens
    from query.pills import PILL_LABELS, PILL_MAPPING
    from recommendation.pipeline import _split_preference_pills
    from retrieval.hybrid import retrieve_top_k, retrieve_top_k_by_text

    if pills:
        valid = [p for p in pills if p in PILL_MAPPING]
        if not valid:
            raise ValueError(f'Tidak ada pill valid dari {list(pills)}')
        activity, attribute = _split_preference_pills(valid)
        shell = retrieve_top_k(
            [],
            valid,
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            activity_pills=activity,
            attribute_pills=attribute,
        )
        tokens = shell['query_tokens'] or shell['attribute_tokens'] or shell['activity_tokens']
        return QueryBundle(
            route='pill',
            pills=tuple(valid),
            activity_pills=tuple(activity),
            attribute_pills=tuple(attribute),
            raw_query='',
            keywords=(),
            bm25_tokens=tuple(tokens),
            expansion_tokens=tuple(shell['telemetry'].get('bm25_query_expansion') or []),
            dense_text=shell['query_text'],
            intent=None,
            handling=None,
        )

    raw, intent, handling = extract_intent(query)
    if handling.get('early_exit'):
        raise EarlyExit(handling)
    keywords = [str(k).strip() for k in (intent.get('keywords') or []) if str(k or '').strip()]
    dense = str(intent.get('dense_query') or '').strip() or raw
    keywords, dense = _relax_false_presupposition(raw, keywords, dense, handling)
    expansion = free_text_expansion_tokens(intent, original_tokens=keywords)
    shell = retrieve_top_k_by_text(
        [],
        query_tokens=keywords,
        dense_query_text=dense,
        expansion_tokens=expansion,
    )
    return QueryBundle(
        route='free_text',
        pills=(),
        activity_pills=(),
        attribute_pills=(),
        raw_query=raw,
        keywords=tuple(keywords),
        bm25_tokens=tuple(shell['query_tokens']),
        expansion_tokens=tuple(shell['telemetry'].get('bm25_query_expansion') or []),
        dense_text=shell['query_text'],
        intent=intent,
        handling=handling,
    )


def _relax_false_presupposition(
    raw: str,
    keywords: List[str],
    dense: str,
    handling: dict,
) -> Tuple[List[str], str]:
    from query.edge_cases import (
        QUERY_CLASS_FALSE_PRESUP,
        apply_false_presupposition_retrieval,
    )

    if handling.get('query_class') != QUERY_CLASS_FALSE_PRESUP:
        return keywords, dense
    adjusted = apply_false_presupposition_retrieval(
        raw_query=raw,
        keywords=keywords,
        dense_query=dense,
        alternative_keywords=handling.get('alternative_keywords') or [],
    )
    return adjusted['keywords'], adjusted['dense_query']


def run_retrieval_for_bundle(
    profiles: Sequence[dict], bundle: QueryBundle, top_k: Optional[int] = None
) -> dict:
    """Fase 2 sungguhan (BM25 + dense -> RRF) untuk bundel kueri."""
    from query.pills import PILL_LABELS, PILL_MAPPING
    from retrieval.hybrid import retrieval_top_k, retrieve_top_k, retrieve_top_k_by_text

    limit = top_k if top_k is not None else retrieval_top_k()
    if bundle.route == 'pill':
        return retrieve_top_k(
            profiles,
            list(bundle.pills),
            pill_labels=PILL_LABELS,
            pill_mapping=PILL_MAPPING,
            top_k=limit,
            activity_pills=list(bundle.activity_pills),
            attribute_pills=list(bundle.attribute_pills),
        )
    return retrieve_top_k_by_text(
        profiles,
        query_tokens=list(bundle.keywords),
        dense_query_text=bundle.dense_text,
        top_k=limit,
        expansion_tokens=list(bundle.expansion_tokens),
    )


# --------------------------------------------------------------------------
# Pipeline penuh (4.7 dan 4.8) dengan opsi simpan / muat agar LLM tidak dipanggil ulang
# --------------------------------------------------------------------------


def add_run_cache_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument('--save', metavar='FILE', help='Simpan keluaran pipeline ke JSON')
    parser.add_argument(
        '--load', metavar='FILE', help='Pakai keluaran JSON tersimpan (tanpa menjalankan pipeline)'
    )


def run_full_pipeline(pills: Sequence[str], query: str) -> Tuple[dict, int]:
    """Jalankan `recommendation_pipeline_events` penuh."""
    from recommendation.pipeline import recommendation_pipeline_events

    user = {'id': 0, 'username': 'bab4_inspect'}
    for kind, payload in recommendation_pipeline_events(list(pills), user, query_text=query or ''):
        if kind == 'result':
            body, status = payload
            return body, int(status)
    raise RuntimeError('Pipeline tidak menghasilkan result.')


def get_pipeline_run(args: argparse.Namespace) -> Tuple[dict, int]:
    if args.load:
        saved = json.loads(Path(args.load).read_text(encoding='utf-8'))
        return saved['body'], int(saved['status'])
    pills = parse_pills(args.pills) if args.pills else []
    body, status = run_full_pipeline(pills, args.query or '')
    if args.save:
        path = Path(args.save)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({'status': status, 'body': body}, ensure_ascii=False, default=str),
            encoding='utf-8',
        )
        print(f'(keluaran pipeline disimpan: {path.resolve()})', file=sys.stderr)
    return body, status


def stat_dict(body: Dict[str, Any], key: str) -> Dict[str, Any]:
    return dict((body.get('llm_pipeline') or {}).get(key) or {})
