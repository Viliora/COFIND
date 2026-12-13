"""
Encoder embedding Gemini (gemini-embedding-001) dengan antarmuka mirip SentenceTransformer.

Dipakai retrieval.dense.load_model() bila COFIND_EMBEDDING_PROVIDER=gemini.
Vektor dipotong ke COFIND_PGVECTOR_DIM (Matryoshka, mis. 768) lalu di-L2-normalize,
karena keluaran gemini-embedding-001 di bawah 3072 dimensi tidak ter-normalisasi.

Env:
  GEMINI_API_KEY | GOOGLE_AI_STUDIO_API_KEY | GOOGLE_API_KEY   kunci API
  COFIND_EMBEDDING_MODEL        default: gemini-embedding-001
  COFIND_PGVECTOR_DIM           dimensi keluaran (default 768 untuk provider ini)
  COFIND_GEMINI_EMBED_BATCH     teks per request API (default 100, maks 100)
  COFIND_GEMINI_EMBED_RETRIES   percobaan ulang saat 429/5xx (default 5)
  COFIND_GEMINI_EMBED_TIMEOUT_SECONDS   batas tunggu satu request embedding (default 20)
"""

from __future__ import annotations

import os
import time
from typing import List, Sequence

import numpy as np

DEFAULT_GEMINI_EMBEDDING_MODEL = 'gemini-embedding-001'
_TASK_BY_ROLE = {'query': 'RETRIEVAL_QUERY', 'passage': 'RETRIEVAL_DOCUMENT'}


def gemini_api_key() -> str:
    return (
        os.getenv('GEMINI_API_KEY')
        or os.getenv('GOOGLE_AI_STUDIO_API_KEY')
        or os.getenv('GOOGLE_API_KEY')
        or ''
    ).strip()


def _env_int(name: str, default: int, lo: int, hi: int) -> int:
    try:
        value = int((os.getenv(name) or '').strip() or default)
    except ValueError:
        return default
    return max(lo, min(hi, value))


class GeminiEmbedder:
    """Subset antarmuka SentenceTransformer yang dipakai retrieval.dense (encode)."""

    is_remote = True

    def __init__(self, model: str, dim: int) -> None:
        key = gemini_api_key()
        if not key:
            raise RuntimeError('GEMINI_API_KEY wajib untuk COFIND_EMBEDDING_PROVIDER=gemini')
        from google import genai
        from google.genai import types

        # Satuan timeout di google-genai adalah milidetik.
        timeout_ms = _env_int('COFIND_GEMINI_EMBED_TIMEOUT_SECONDS', 20, 3, 300) * 1000
        self._client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_ms))
        self.model = model
        self.dim = int(dim)

    def get_embedding_dimension(self) -> int:
        return self.dim

    def _embed_batch(self, texts: Sequence[str], task_type: str) -> List[List[float]]:
        from google.genai import types

        retries = _env_int('COFIND_GEMINI_EMBED_RETRIES', 5, 0, 12)
        delay = 2.0
        for attempt in range(retries + 1):
            try:
                resp = self._client.models.embed_content(
                    model=self.model,
                    contents=list(texts),
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=self.dim,
                    ),
                )
                return [list(e.values) for e in resp.embeddings]
            except Exception as err:  # 429 / 5xx / jaringan
                if attempt >= retries:
                    raise
                time.sleep(delay)
                delay = min(delay * 2, 60.0)
                _ = err
        return []

    def encode(
        self,
        texts: Sequence[str],
        *,
        role: str = 'passage',
        batch_size: int = 32,
        normalize_embeddings: bool = True,
        convert_to_numpy: bool = True,
        show_progress_bar: bool = False,
    ):
        task_type = _TASK_BY_ROLE.get(role, 'RETRIEVAL_DOCUMENT')
        step = max(
            1,
            min(
                _env_int('COFIND_GEMINI_EMBED_BATCH', 100, 1, 100),
                int(batch_size) if batch_size else 100,
            ),
        )
        step = max(step, 1)
        out: List[List[float]] = []
        items = list(texts)
        for i in range(0, len(items), step):
            out.extend(self._embed_batch(items[i : i + step], task_type))
        arr = np.asarray(out, dtype=np.float32)
        if arr.ndim == 2 and arr.shape[0] and normalize_embeddings:
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            arr = arr / np.where(norms == 0, 1.0, norms)
        return arr
