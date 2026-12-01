"""LLM / embedding judge RAGAS via Gemini (kredensial sama dengan llm_backend)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Tuple

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]


def _load_project_env() -> None:
    load_dotenv(ROOT / ".env")


def gemini_api_key() -> str:
    return (
        os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_AI_STUDIO_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip()


def ragas_gemini_model() -> str:
    return (
        os.getenv("COFIND_RAGAS_GEMINI_MODEL")
        or os.getenv("GEMINI_MODEL")
        or "gemini-2.0-flash"
    ).strip()


def ragas_embedding_model() -> str:
    return (
        os.getenv("COFIND_RAGAS_EMBEDDING_MODEL")
        or "gemini-embedding-001"
    ).strip()


def assert_gemini_configured() -> None:
    if not gemini_api_key():
        raise RuntimeError(
            "GEMINI_API_KEY (atau GOOGLE_AI_STUDIO_API_KEY) wajib untuk eval RAGAS. "
            "Isi di .env — lihat .env.example."
        )


def _genai_client():
    from google import genai

    return genai.Client(api_key=gemini_api_key())


def build_ragas_llm(**kwargs: Any):
    """
    Instructor LLM RAGAS (provider google, SDK google-genai) dengan klien ASYNC.

    `llm_factory` membungkus klien lewat `instructor.from_genai(client)` tanpa `use_async=True`,
    sehingga `agenerate()` ditolak ("synchronous client") dan semua metrik `collections` gagal.
    Karena itu InstructorLLM dirakit manual di sini dengan wrapper async.
    """
    assert_gemini_configured()
    import instructor
    from ragas.llms.base import InstructorLLM, InstructorModelArgs

    model_args = InstructorModelArgs(**{"temperature": 0.0, **kwargs})
    async_client = instructor.from_genai(_genai_client(), use_async=True)
    return InstructorLLM(
        client=async_client,
        model=ragas_gemini_model(),
        provider="google",
        model_args=model_args,
    )


def build_ragas_embeddings(**kwargs: Any):
    """Embedding Google gaya baru (aembed_text / aembed_texts) untuk metrik `collections`."""
    assert_gemini_configured()
    from ragas.embeddings import GoogleEmbeddings

    return GoogleEmbeddings(client=_genai_client(), model=ragas_embedding_model(), **kwargs)


def judge_info() -> Tuple[str, str]:
    return ragas_gemini_model(), ragas_embedding_model()
