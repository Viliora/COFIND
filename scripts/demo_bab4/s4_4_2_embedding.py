"""
4.4.2 Representasi embedding ulasan (dense index).

Contoh:
  python scripts/demo_bab4/s4_4_2_embedding.py
  python scripts/demo_bab4/s4_4_2_embedding.py ChIJhx6zl0BZHS4RGNla_oPoIJ0
"""

from __future__ import annotations

import argparse
import sys

from _common import DEFAULT_PLACE_ID, banner, kv, line, load_profiles, section


def main() -> int:
    from retrieval.dense import embed_query_vector, model_name
    from retrieval.embedding_store import (
        PGVECTOR_DIM,
        chunk_embeddings_table,
        dense_chunks_enabled,
        fetch_embedding_coverage_stats,
        fetch_embeddings,
    )
    from retrieval.embedding_store import (
        model_name as store_model,
    )
    from retrieval.hybrid import (
        ann_top_k,
        dense_aggregate_mode,
        dense_max_reviews,
        dense_top_k,
        dense_use_ann_enabled,
    )

    parser = argparse.ArgumentParser(description='Inspeksi sub bab 4.4.2.')
    parser.add_argument('place_id', nargs='?', default=DEFAULT_PLACE_ID)
    args = parser.parse_args()

    banner('4.4.2 Embedding Ulasan (Gemini + pgvector)')
    stats = fetch_embedding_coverage_stats()
    section('A. Model dan penyimpanan')
    kv('COFIND_EMBEDDING_MODEL', model_name())
    kv('dimensi (COFIND_PGVECTOR_DIM)', PGVECTOR_DIM)
    kv('COFIND_EMBEDDING_STORE', stats.get('store_mode'))
    kv('ulasan embeddable', stats.get('embeddable_count'))
    kv('ulasan ter-embed', stats.get('embedded_count'))
    kv('cakupan', f'{stats.get("coverage_percent")}%')

    section('B. Penggunaan pada Fase 2')
    kv('COFIND_DENSE_USE_ANN', dense_use_ann_enabled())
    kv('COFIND_DENSE_AGGREGATE', dense_aggregate_mode())
    kv('COFIND_DENSE_TOP_K (ulasan terdekat / toko)', dense_top_k())
    kv('COFIND_DENSE_CHUNKS (vektor per kalimat)', dense_chunks_enabled())
    kv('tabel vektor per kalimat', chunk_embeddings_table())
    kv('COFIND_ANN_TOP_K (hanya agregasi max)', ann_top_k())
    kv('fallback tanpa ANN: ulasan / toko', dense_max_reviews())

    profiles, _ = load_profiles()
    prof = next((p for p in profiles if p.get('place_id') == args.place_id), None)
    if not prof:
        print(f'place_id {args.place_id} tidak ada.', file=sys.stderr)
        return 1
    ids = [int(r['id']) for r in (prof.get('reviews') or []) if r.get('id') is not None][:3]
    stored = fetch_embeddings(ids)

    section(f'C. Sampel vektor toko {prof.get("name")}')
    import numpy as np

    for rid in ids:
        hit = stored.get(rid)
        if not hit:
            print(f'  review_id={rid}  belum ada di tabel vektor ulasan')
            continue
        vec, thash, mid = hit
        print(
            f'  review_id={rid}  model={mid}  |v|={float(np.linalg.norm(vec)):.4f}  '
            f'hash_ok={mid == store_model()}'
        )

    section('D. Contoh encode kueri (vektor kueri)')
    q_text = 'cocok buat kerja dan wfc, laptopan berjam-jam'
    q_vec, _ = embed_query_vector(q_text)
    if q_vec is not None:
        kv('teks kueri', q_text)
        kv('dimensi vektor', q_vec.shape[0])
        kv('|v| (L2-normalized)', round(float(np.linalg.norm(q_vec)), 4))
    print()
    print(line('='))
    return 0


if __name__ == '__main__':
    sys.exit(main())
