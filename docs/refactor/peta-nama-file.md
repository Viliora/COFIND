# Peta nama file: sebelum → sesudah refactor

Modul backend dipindah dari root ke paket per tahap metode (Fase 5 refactor, branch `refactor/clean-code`).
Isi fungsi tidak berubah; hanya lokasi dan nama file. Kolom **Bab 4** = berapa kali nama lama muncul
di `docs/BAB-4-hasil-dan-implementasi.md` versi tag `skripsi-bab4`, sebagai daftar yang perlu diganti di laporan.

Modul CLI di `ingest/` kini dijalankan dengan `python -m ingest.<nama>` (bukan `python <file>.py`).

## Infrastruktur (`core/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `cache_paths.py` | `core/paths.py` | `from core.paths import ...` |  |
| `config_env.py` | `core/config.py` | `from core.config import ...` |  |
| `logging_config.py` | `core/log.py` | `from core.log import ...` |  |
| `redis_utils.py` | `core/redis_client.py` | `from core.redis_client import ...` |  |
| `db_backend.py` | `core/db.py` | `from core.db import ...` |  |
| `db_helpers.py` | `core/db_helpers.py` | `from core.db_helpers import ...` |  |
| `vector_cache.py` | `core/vector_cache.py` | `from core.vector_cache import ...` |  |
| `pipeline_telemetry.py` | `core/telemetry.py` | `from core.telemetry import ...` |  |

## Prapemrosesan (`preprocessing/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `slang_normalize.py` | `preprocessing/normalize.py` | `from preprocessing.normalize import ...` |  |
| `review_text_normalize.py` | `preprocessing/review_text.py` | `from preprocessing.review_text import ...` |  |
| `id_token_match.py` | `preprocessing/token_match.py` | `from preprocessing.token_match import ...` |  |

## Pemahaman kueri (`query/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `free_text_intent.py` | `query/intent.py` | `from query.intent import ...` |  |
| `free_text_guardrails.py` | `query/guardrails.py` | `from query.guardrails import ...` |  |
| `free_text_query_handling.py` | `query/edge_cases.py` | `from query.edge_cases import ...` |  |
| `query_orchestrator.py` | `query/orchestrator.py` | `from query.orchestrator import ...` |  |
| `query_expansion.py` | `query/expansion.py` | `from query.expansion import ...` |  |
| `activity_lexicon.py` | `query/activity_lexicon.py` | `from query.activity_lexicon import ...` |  |
| `pill_config.py` | `query/pills.py` | `from query.pills import ...` | 1 |
| `pill_lexicon.py` | `query/pill_lexicon.py` | `from query.pill_lexicon import ...` |  |
| `pill_key_aliases.py` | `query/pill_aliases.py` | `from query.pill_aliases import ...` |  |

## Retrieval (`retrieval/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `bm25_utils.py` | `retrieval/bm25.py` | `from retrieval.bm25 import ...` |  |
| `postgres_fts.py` | `retrieval/fts.py` | `from retrieval.fts import ...` |  |
| `shop_search_store.py` | `retrieval/search_store.py` | `from retrieval.search_store import ...` |  |
| `semantic_match.py` | `retrieval/dense.py` | `from retrieval.dense import ...` |  |
| `gemini_embedding.py` | `retrieval/embedding.py` | `from retrieval.embedding import ...` |  |
| `review_embedding_store.py` | `retrieval/embedding_store.py` | `from retrieval.embedding_store import ...` |  |
| `hybrid_retrieval.py` | `retrieval/hybrid.py` | `from retrieval.hybrid import ...` | 1 |
| `metadata_prior.py` | `retrieval/metadata_prior.py` | `from retrieval.metadata_prior import ...` |  |
| `profile_cache.py` | `retrieval/profile_cache.py` | `from retrieval.profile_cache import ...` |  |
| `query_intent_classifier.py` | `retrieval/modes.py` | `from retrieval.modes import ...` |  |

## Generation (`generation/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `llm_backend.py` | `generation/llm.py` | `from generation.llm import ...` |  |
| `llm_recommender.py` | `generation/grounding.py` | `from generation.grounding import ...` |  |
| `need_evidence.py` | `generation/need_evidence.py` | `from generation.need_evidence import ...` | 1 |
| `evidence_verifier.py` | `generation/evidence_verifier.py` | `from generation.evidence_verifier import ...` |  |
| `claim_verifier.py` | `generation/claim_verifier.py` | `from generation.claim_verifier import ...` |  |
| `response_curation.py` | `generation/curation.py` | `from generation.curation import ...` |  |
| `review_weakness.py` | `generation/weakness.py` | `from generation.weakness import ...` |  |
| `pill_aspect_sentiment.py` | `generation/aspect_sentiment.py` | `from generation.aspect_sentiment import ...` |  |
| `recommendation_coverage.py` | `generation/coverage.py` | `from generation.coverage import ...` |  |

## Fitur aplikasi (`features/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `auth_utils.py` | `features/auth.py` | `from features.auth import ...` |  |
| `auth_guards.py` | `features/auth_guards.py` | `from features.auth_guards import ...` |  |
| `favorites_utils.py` | `features/favorites.py` | `from features.favorites import ...` |  |
| `vote_utils.py` | `features/votes.py` | `from features.votes import ...` |  |
| `want_to_visit_utils.py` | `features/want_to_visit.py` | `from features.want_to_visit import ...` |  |
| `rating_aggregate.py` | `features/rating.py` | `from features.rating import ...` |  |
| `recommendation_feedback_utils.py` | `features/feedback.py` | `from features.feedback import ...` |  |
| `review_utils.py` | `features/reviews.py` | `from features.reviews import ...` |  |
| `facilities_store.py` | `features/facilities.py` | `from features.facilities import ...` |  |
| `coffee_shop_serialize.py` | `features/shop_serialize.py` | `from features.shop_serialize import ...` |  |
| `pros_cons_utils.py` | `features/pros_cons.py` | `from features.pros_cons import ...` |  |
| `catalog_cache.py` | `features/catalog_cache.py` | `from features.catalog_cache import ...` |  |

## Pengambilan data (`ingest/`)

| Sebelum | Sesudah | Impor baru | Bab 4 |
|---|---|---|---|
| `places_api_client.py` | `ingest/places_api.py` | `from ingest.places_api import ...` |  |
| `google_places_sync.py` | `ingest/places_sync.py` | `from ingest.places_sync import ...` |  |
| `sync_google_places_to_db.py` | `ingest/sync_places.py` | `from ingest.sync_places import ...` |  |
| `fetch_google_places_reviews.py` | `ingest/places_reviews.py` | `from ingest.places_reviews import ...` |  |
| `google_reviews_snapshot_import.py` | `ingest/snapshot_import.py` | `from ingest.snapshot_import import ...` |  |
| `import_google_reviews_from_snapshot.py` | `ingest/import_snapshot.py` | `from ingest.import_snapshot import ...` |  |
| `gmaps_scraper_bridge.py` | `ingest/gmaps_scraper.py` | `from ingest.gmaps_scraper import ...` |  |
| `searchapi_client.py` | `ingest/searchapi.py` | `from ingest.searchapi import ...` |  |
| `searchapi_reviews_bridge.py` | `ingest/searchapi_reviews.py` | `from ingest.searchapi_reviews import ...` |  |
| `serpapi_client.py` | `ingest/serpapi.py` | `from ingest.serpapi import ...` |  |
| `discover_modern_coffee_shops.py` | `ingest/discover_shops.py` | `from ingest.discover_shops import ...` |  |
| `coffee_shop_discovery_heuristics.py` | `ingest/discovery_heuristics.py` | `from ingest.discovery_heuristics import ...` |  |
| `review_star_sampling.py` | `ingest/star_sampling.py` | `from ingest.star_sampling import ...` |  |
| `review_trim_archive.py` | `ingest/trim_archive.py` | `from ingest.trim_archive import ...` |  |

## Tetap di root

`app.py`, `tasks.py`, `celery_app.py` (titik masuk Flask dan Celery) serta paket `api/` dan `recommendation/` tidak berubah.

Total rujukan nama lama di Bab 4: 3.
