"""
Konteks kutipan ulasan satu toko: apa yang dilihat LLM ringkasan.

Dipakai Response Curation (bukti aktivitas per rekomendasi) dan export RAGAS
(`contexts` untuk metrik Faithfulness), supaya keduanya menilai ringkasan terhadap
kutipan yang sama.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

# Selaras tampilan modal (recommendation/quote_snippet.py); dipakai juga export RAGAS.
CONTEXT_CHUNK_CHARS = 280
CONTEXT_LIMIT = 12


def _quote_text(item: Any) -> str:
    if isinstance(item, dict):
        return str(item.get('quote') or item.get('text') or '').strip()
    return str(item or '').strip()


def faithfulness_context_quotes(
    evidence: Optional[Dict[str, Any]],
    *,
    limit: int = CONTEXT_LIMIT,
) -> List[str]:
    """
    Daftar kutipan ulasan untuk satu toko, urut dan tanpa duplikat.

    Klausa bukti per need (yang dirujuk LLM ringkasan lewat ID) selalu di depan dan tidak
    dihitung ke `limit`; sesudahnya kutipan prompt, kutipan modal, lalu ulasan relevan.
    """
    ev = evidence or {}
    seen = set()
    out: List[str] = []
    for entry in ev.get('need_evidence') or []:
        for cand in (entry or {}).get('candidates') or []:
            text = str((cand or {}).get('clause') or '').strip()
            if text and text not in seen:
                seen.add(text)
                out.append(text[:CONTEXT_CHUNK_CHARS])
    limit += len(out)
    for key in (
        'summary_context_quotes',
        'modal_display_quotes',
        'review_quotes',
        'positive_review_quotes',
    ):
        for item in ev.get(key) or []:
            text = _quote_text(item)
            if not text or text in seen:
                continue
            seen.add(text)
            out.append(text[:CONTEXT_CHUNK_CHARS])
            if len(out) >= limit:
                return out
    return out
