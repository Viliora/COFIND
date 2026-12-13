"""
Claim Verifier: buang klaim ringkasan rekomendasi yang tidak didukung kutipan ulasan.

Dijalankan SETELAH ringkasan LLM jadi, jadi prompt, gaya penyampaian, dan temperatur
ringkasan tidak berubah. Kalimat yang didukung penuh disimpan utuh; kalimat yang hanya
didukung di bagian awal dipangkas ekornya (kata-katanya tidak diubah); sisanya dibuang.

Konteks verifier = `faithfulness_context_quotes(evidence)`: kutipan yang dilihat LLM ringkasan,
lalu kutipan modal dan ulasan relevan (maks. 12). Daftar itu dibekukan di
`evidence['faithfulness_contexts']` dan dipakai `scripts/eval/export_ragas_dataset.py`, sehingga
yang diperiksa di sini identik dengan `retrieved_contexts` yang dinilai RAGAS Faithfulness.

Env:
  COFIND_CLAIM_VERIFIER   aktifkan verifikasi klaim (default: true)
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

LOG = logging.getLogger('cofind.claim_verifier')

# Selaras tampilan modal (recommendation/quote_snippet.py); dipakai juga export RAGAS.
CONTEXT_CHUNK_CHARS = 280
CONTEXT_LIMIT = 12
# Ambang pengaman leksikal (dipakai hanya jika verifier LLM gagal).
LEXICAL_MIN_OVERLAP = 0.6

FULL, PARTIAL, NONE = 'full', 'partial', 'none'
MIN_KEEP_WORDS = 4

_SENTENCE_RE = re.compile(r'[^.!?…]+(?:[.!?…]+["”\')]*|$)')
_WORD_RE = re.compile(r'[0-9a-zÀ-ɏ]+')
_STOPWORDS = frozenset(
    'di ke dari dan yang untuk dengan ini itu ada juga atau karena jadi buat bisa '
    'sangat lebih tapi namun kalau kamu anda nya pun saja sih ya lagi sudah masih punya '
    'akan para banyak cukup agak tempat kafe cafe coffee shop toko ulasan pengunjung'.split()
)
# Kata sambung yang tidak boleh jadi akhir potongan kalimat.
_DANGLING_TAIL = frozenset(
    'dan serta yang untuk buat karena dengan atau tapi namun sehingga jadi di ke dari pada juga '
    'maupun hingga sampai agar supaya bikin'.split()
)


def claim_verifier_enabled() -> bool:
    raw = (os.getenv('COFIND_CLAIM_VERIFIER') or '').strip().lower()
    return raw in ('', '1', 'true', 'yes', 'on')


# --------------------------------------------------------------------------
# Konteks bersama verifier + export RAGAS
# --------------------------------------------------------------------------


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
    Daftar kutipan ulasan yang di-retrieve untuk satu toko, urut dan tanpa duplikat.

    Bila verifier sudah berjalan, daftar yang ia pakai dibekukan di
    `evidence['faithfulness_contexts']` dan dikembalikan apa adanya. Kutipan yang dilihat
    LLM ringkasan selalu di depan supaya tidak pernah terpotong `limit`.
    """
    ev = evidence or {}
    frozen = ev.get('faithfulness_contexts')
    if isinstance(frozen, list) and frozen:
        return [str(q) for q in frozen if str(q or '').strip()][:limit]
    seen = set()
    out: List[str] = []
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


def verifier_context_quotes(evidence: Optional[Dict[str, Any]]) -> List[str]:
    """Konteks verifier = konteks RAGAS (kutipan prompt + kutipan modal + ulasan relevan)."""
    return faithfulness_context_quotes(evidence)


# --------------------------------------------------------------------------
# Pemecah kalimat
# --------------------------------------------------------------------------


def split_sentences(text: str) -> List[str]:
    raw = re.sub(r'\s+', ' ', str(text or '')).strip()
    if not raw:
        return []
    parts = [m.group(0).strip() for m in _SENTENCE_RE.finditer(raw)]
    return [p for p in parts if p and _WORD_RE.search(p.lower())]


def trimmed_prefix(sentence: str, keep: str) -> Optional[str]:
    """
    Potong kalimat menjadi bagian awal yang didukung, tanpa menulis ulang kata.

    `keep` harus awal kalimat yang persis sama (abaikan beda kapital/spasi), berhenti di batas
    kata, tidak diakhiri kata sambung menggantung, dan minimal MIN_KEEP_WORDS kata.
    """
    sent = re.sub(r'\s+', ' ', str(sentence or '')).strip()
    want = re.sub(r'\s+', ' ', str(keep or '')).strip().rstrip(' ,;:-–—.!?')
    if not sent or not want or len(want) >= len(sent.rstrip(' .!?')):
        return None
    if not sent.lower().startswith(want.lower()):
        return None
    nxt = sent[len(want) : len(want) + 1]
    if nxt and (nxt.isalnum() or nxt == '-'):
        return None  # memotong di tengah kata
    words = sent[: len(want)].split(' ')
    while words and words[-1].lower().strip(',;:') in _DANGLING_TAIL:
        words.pop()
    prefix = ' '.join(words).rstrip(' ,;:-–—')
    if len(prefix.split()) < MIN_KEEP_WORDS:
        return None
    return prefix + '.'


# --------------------------------------------------------------------------
# Verifikasi LLM (NLI ala RAGAS Faithfulness)
# --------------------------------------------------------------------------

_SYSTEM = (
    'Anda pemeriksa fakta yang ketat. Untuk setiap kalimat, nilai apakah isinya dapat disimpulkan '
    'LANGSUNG dari kutipan ulasan yang diberikan (natural language inference). '
    'Status "full": seluruh isi kalimat didukung kutipan. '
    'Status "partial": bagian AWAL kalimat didukung tetapi ekornya tidak; isi "keep" dengan salinan '
    'PERSIS bagian awal kalimat yang didukung (tanpa mengubah, menambah, atau mengurutkan ulang kata), '
    'berhenti tepat sebelum bagian yang tidak didukung. '
    'Status "none": isi utama kalimat tidak didukung. '
    'Dianggap TIDAK didukung: inferensi atau dugaan yang tidak tertulis, saran/ajakan kepada pembaca, '
    'klaim bahwa sesuatu belum/tidak disebut ulasan (klaim ketiadaan), fakta yang tidak ada di kutipan '
    '(rating, jam buka, harga, fasilitas), dan klaim yang bertentangan dengan kutipan. Parafrase dan '
    'rangkuman beberapa kutipan boleh dianggap didukung. Nama toko boleh disebut. Jawab HANYA JSON.'
)


def _build_prompt(sentences: Sequence[str], quotes: Sequence[str], shop_name: str) -> str:
    ctx = '\n'.join(f'- [{shop_name}] {q}' if shop_name else f'- {q}' for q in quotes)
    sents = '\n'.join(f'{i}. {s}' for i, s in enumerate(sentences, start=1))
    return (
        f'Kutipan ulasan:\n{ctx}\n\n'
        f'Kalimat yang diperiksa:\n{sents}\n\n'
        'Format jawaban: [{"i":1,"status":"full"},'
        '{"i":2,"status":"partial","keep":"<awal kalimat 2 yang didukung, salinan persis>"},'
        '{"i":3,"status":"none"}, ...] dengan satu objek per kalimat.'
    )


def _parse_verdicts(raw: str, n: int) -> Optional[List[Tuple[str, str]]]:
    """Daftar (status, keep) per kalimat, atau None bila jawaban tidak lengkap/rusak."""
    text = str(raw or '').strip()
    match = re.search(r'\[.*\]', text, flags=re.S)
    if not match:
        return None
    candidate = match.group(0)
    try:
        data = json.loads(candidate)
    except Exception:
        try:
            from json_repair import repair_json

            data = json.loads(str(repair_json(candidate, skip_json_loads=True)))
        except Exception:
            return None
    if not isinstance(data, list):
        return None
    verdicts: Dict[int, Tuple[str, str]] = {}
    for row in data:
        if not isinstance(row, dict):
            continue
        try:
            idx = int(row.get('i'))
        except (TypeError, ValueError):
            continue
        status = str(row.get('status') or '').strip().lower()
        if status not in (FULL, PARTIAL, NONE):
            sup = row.get('supported')  # format lama: boolean
            if isinstance(sup, str):
                sup = sup.strip().lower() in ('true', 'ya', 'yes', '1')
            if sup is None:
                continue
            status = FULL if sup else NONE
        verdicts[idx] = (status, str(row.get('keep') or ''))
    if not all(i in verdicts for i in range(1, n + 1)):
        return None  # jawaban tidak lengkap -> anggap gagal, pakai pengaman leksikal
    return [verdicts[i] for i in range(1, n + 1)]


def _default_llm_call(messages: List[Dict[str, str]]) -> str:
    from generation.llm import llm_chat_completions_create_with_usage

    raw, _usage = llm_chat_completions_create_with_usage(
        messages=messages,
        max_tokens=700,
        temperature=0.0,
        usage_stage='claim_verify',
    )
    return str(raw or '')


# --------------------------------------------------------------------------
# Pengaman leksikal (tanpa LLM)
# --------------------------------------------------------------------------


def _light_stem(token: str) -> str:
    """Samakan variasi ejaan ulasan: 'mushollanya'/'musholla'/'mushola' -> 'mushola'."""
    if token.endswith('nya') and len(token) > 5:
        token = token[:-3]
    return re.sub(r'(.)\1+', r'\1', token)


def _content_tokens(text: str) -> List[str]:
    from generation.grounding import normalize_for_grounding

    return [
        _light_stem(t)
        for t in _WORD_RE.findall(normalize_for_grounding(text))
        if t not in _STOPWORDS and len(t) > 2
    ]


def lexically_supported(sentence: str, quotes: Sequence[str], shop_name: str = '') -> bool:
    """Proporsi token isi kalimat yang muncul di kutipan (nama toko diabaikan)."""
    name_tokens = set(_content_tokens(shop_name))
    tokens = [t for t in _content_tokens(sentence) if t not in name_tokens]
    if not tokens:
        return False
    corpus = set(_content_tokens(' '.join(quotes)))
    hits = sum(1 for t in tokens if t in corpus)
    return hits / len(tokens) >= LEXICAL_MIN_OVERLAP


# --------------------------------------------------------------------------
# API utama
# --------------------------------------------------------------------------


def verify_summary(
    summary: str,
    quotes: Sequence[str],
    shop_name: str = '',
    *,
    llm_call: Optional[Callable[[List[Dict[str, str]]], str]] = None,
) -> Tuple[str, Dict[str, Any]]:
    """
    Kembalikan (teks yang hanya berisi klaim didukung kutipan, statistik).

    "full" disimpan utuh, "partial" dipangkas ke awal yang didukung (kata-katanya tetap),
    "none" dibuang. Teks kosong = tidak ada yang didukung; pemanggil menyiapkan fallback.
    """
    stats: Dict[str, Any] = {
        'enabled': claim_verifier_enabled(),
        'checked': 0,
        'dropped': 0,
        'trimmed': 0,
        'dropped_sentences': [],
        'trimmed_sentences': [],
        'method': 'off',
        'ms': 0.0,
    }
    if not stats['enabled'] or not str(summary or '').strip():
        return summary, stats

    sentences = split_sentences(summary)
    stats['checked'] = len(sentences)
    quotes = [q for q in (quotes or []) if str(q or '').strip()]
    t0 = time.perf_counter()
    if not quotes:
        stats.update(method='no_context', dropped=len(sentences), dropped_sentences=list(sentences))
        return '', stats

    verdicts: Optional[List[Tuple[str, str]]] = None
    try:
        raw = (llm_call or _default_llm_call)(
            [
                {'role': 'system', 'content': _SYSTEM},
                {'role': 'user', 'content': _build_prompt(sentences, quotes, shop_name)},
            ]
        )
        verdicts = _parse_verdicts(raw, len(sentences))
        if verdicts is not None:
            stats['method'] = 'llm'
    except Exception as err:  # jaringan/kuota: jangan gagalkan rekomendasi
        LOG.warning('Claim verifier LLM gagal (%s): %s', shop_name, err)
    if verdicts is None:
        stats['method'] = 'lexical_fallback'
        verdicts = [
            (FULL if lexically_supported(s, quotes, shop_name) else NONE, '') for s in sentences
        ]

    kept: List[str] = []
    first_kept_index: Optional[int] = None
    for index, (sentence, (status, keep)) in enumerate(zip(sentences, verdicts)):
        if status == FULL:
            kept.append(sentence)
        elif status == PARTIAL and (prefix := trimmed_prefix(sentence, keep)):
            kept.append(prefix)
            stats['trimmed'] += 1
            stats['trimmed_sentences'].append({'original': sentence, 'kept': prefix})
        else:
            stats['dropped'] += 1
            stats['dropped_sentences'].append(sentence)
            continue
        if first_kept_index is None:
            first_kept_index = index
    if first_kept_index:
        # Kalimat pembuka dibuang: kata sambung di awal sisa teks kehilangan rujukan
        # ("Meski begitu, ..." tanpa kalimat sebelumnya).
        kept[0] = drop_dangling_connector(kept[0])
    stats['ms'] = round((time.perf_counter() - t0) * 1000, 1)
    return ' '.join(kept).strip(), stats


_LEADING_CONNECTOR_RE = re.compile(
    r'^(?:(?:meski(?:pun)?|walau(?:pun)?|kendati)\s+(?:begitu|demikian)'
    r'|namun(?:\s+demikian)?|(?:akan\s+)?tetapi|selain\s+itu|di\s+sisi\s+lain'
    r'|bahkan|sementara\s+itu|tak\s+hanya\s+itu|ditambah\s+lagi|lalu|juga)\s*,\s*',
    re.IGNORECASE,
)


def drop_dangling_connector(sentence: str) -> str:
    """Buang kata sambung pembuka ("Selain itu, ...") dan kapitalkan huruf pertama sisanya."""
    text = str(sentence or '')
    stripped = _LEADING_CONNECTOR_RE.sub('', text, count=1)
    if stripped == text or not stripped.strip():
        return text
    return stripped[:1].upper() + stripped[1:]


def quote_only_summary(quotes: Iterable[str], shop_name: str = '') -> str:
    """Fallback terakhir yang pasti tergrounding: sebut kutipan ulasan apa adanya."""
    picked = [q.strip().rstrip('.') for q in quotes if str(q or '').strip()][:2]
    if not picked:
        return ''
    subject = f'Ulasan pengunjung {shop_name}' if shop_name else 'Ulasan pengunjung'
    joined = '" dan "'.join(picked)
    return f'{subject} menyebut "{joined}".'
