"""
Polarity Judge: tahap kedua cascade polaritas (kamus → LLM yang hanya boleh menurunkan).

Kamus/aturan leksikal (`generation.weakness`, `generation.aspect_sentiment`,
`need_evidence.clause_polarity`) presisinya tinggi saat menemukan keluhan, tetapi cakupannya
terbatas: keluhan yang frasanya tidak terdaftar ("wifinya ngadat terus") dinilai positif.
Modul ini memeriksa ulang HANYA klausa yang dinilai positif oleh kamus, dalam satu panggilan
LLM per batch.

Aturan asimetris (inti keamanan):
  - hasil negatif dari kamus final dan tidak pernah dikirim ke LLM;
  - LLM hanya boleh MENURUNKAN: positif → keluhan, atau positif → tidak membahas (dibuang);
  - jawaban "mendukung", jawaban kosong, ID asing, atau label tidak valid → label kamus tetap;
  - LLM mati / gagal / timeout / JSON rusak → seluruh label kamus dipakai apa adanya.
Jadi kesalahan LLM paling buruk menyembunyikan dukungan yang benar, tidak pernah menciptakan
dukungan baru di luar baseline kamus.

Env:
  COFIND_POLARITY_LLM             aktifkan tahap LLM (default true; butuh GEMINI_API_KEY)
  COFIND_POLARITY_LLM_MAX_ITEMS   maksimal klausa per panggilan (default 40); sisanya tetap
                                  memakai label kamus
"""

from __future__ import annotations

import json
import time
from typing import Dict, Hashable, List, Optional, Sequence, Tuple

from core.config import env_flag as _env_flag
from core.config import env_int as _env_int
from core.log import get_logger

logger = get_logger('polarity_judge')

LLM_SUPPORT = 'mendukung'
LLM_COMPLAINT = 'keluhan'
LLM_OFFTOPIC = 'tidak_membahas'
LLM_LABELS = (LLM_SUPPORT, LLM_COMPLAINT, LLM_OFFTOPIC)

# Aksi turunan yang diizinkan untuk klausa yang menurut kamus positif.
ACTION_NEGATIVE = 'negative'
ACTION_DROP = 'drop'

_CLAUSE_CHARS = 240
_MAX_TOKENS = 900

_SYSTEM_PROMPT = (
    'Kamu pemeriksa bukti ulasan coffee shop. Untuk setiap klausa ulasan, nilai apakah '
    'klausa itu menunjukkan tempat tersebut memenuhi kebutuhan pengguna yang disebut. '
    'Jawab HANYA dengan objek JSON.'
)

_INSTRUCTIONS = (
    'Label yang boleh dipakai:\n'
    '- "mendukung": klausa menunjukkan tempat ini MEMENUHI kebutuhan itu.\n'
    '- "keluhan": klausa menunjukkan tempat ini TIDAK memenuhi kebutuhan itu (keluhan, '
    'kekurangan, ketiadaan, atau hal yang tidak diinginkan pengguna justru ada).\n'
    '- "tidak_membahas": klausa tidak berkaitan dengan kebutuhan itu, atau maknanya tidak jelas.\n'
    'Perhatikan negasi, sarkasme, bahasa gaul/daerah, dan salah ketik. '
    'Jangan memilih "mendukung" bila ragu.\n'
)


def polarity_llm_enabled() -> bool:
    if not _env_flag('COFIND_POLARITY_LLM', True):
        return False
    try:
        from generation.llm import llm_is_available

        return llm_is_available()
    except Exception:
        return False


def max_items() -> int:
    return _env_int('COFIND_POLARITY_LLM_MAX_ITEMS', 40, min_value=1, max_value=200)


def downgrade_action(llm_label: Optional[str]) -> Optional[str]:
    """
    Aksi untuk klausa yang menurut kamus positif. None = label kamus dipertahankan.
    "mendukung" sengaja tidak menghasilkan aksi: LLM tidak pernah menambah dukungan.
    """
    if llm_label == LLM_COMPLAINT:
        return ACTION_NEGATIVE
    if llm_label == LLM_OFFTOPIC:
        return ACTION_DROP
    return None


def _empty_telemetry() -> Dict[str, object]:
    return {
        'enabled': False,
        'judged': 0,
        'answered': 0,
        'over_cap': 0,
        'to_negative': 0,
        'to_irrelevant': 0,
        'kept': 0,
        'ms': 0.0,
        'skipped': None,
    }


def _build_prompt(batch: List[Tuple[str, str, str]]) -> str:
    """batch: (local_id, need, clause). Klausa dikelompokkan per kebutuhan."""
    groups: Dict[str, List[Tuple[str, str]]] = {}
    for local_id, need, clause in batch:
        groups.setdefault(need, []).append((local_id, clause))
    lines = [_INSTRUCTIONS]
    for idx, (need, rows) in enumerate(groups.items(), start=1):
        lines.append(f'Kebutuhan {idx}: {need}')
        for local_id, clause in rows:
            text = clause.replace('"', "'")[:_CLAUSE_CHARS]
            lines.append(f'  {local_id}: "{text}"')
    example = ', '.join(f'"{b[0]}": "..."' for b in batch[:2])
    lines.append(f'\nFormat jawaban: {{{example}}}: satu kunci untuk setiap ID di atas.')
    return '\n'.join(lines)


def _parse_labels(raw: str) -> Optional[Dict[str, str]]:
    text = str(raw or '').strip()
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    out = {}
    for key, value in data.items():
        label = str(value or '').strip().lower().replace(' ', '_')
        if label in LLM_LABELS:
            out[str(key).strip()] = label
    return out


def judge_clauses(
    items: Sequence[Dict[str, object]],
) -> Tuple[Dict[Hashable, str], Dict[str, object]]:
    """
    Nilai klausa yang menurut kamus positif. `items`: {'key', 'need', 'clause'}; `key` bebas
    (hashable) milik pemanggil. Return (label LLM per key, telemetry). Key tanpa jawaban
    valid tidak ada di hasil, sehingga pemanggil mempertahankan label kamus.
    """
    telemetry = _empty_telemetry()
    usable = [
        it
        for it in items or ()
        if str(it.get('clause') or '').strip() and str(it.get('need') or '').strip()
    ]
    if not usable:
        telemetry['skipped'] = 'no_items'
        return {}, telemetry
    if not polarity_llm_enabled():
        telemetry['skipped'] = 'disabled'
        return {}, telemetry
    telemetry['enabled'] = True
    cap = max_items()
    telemetry['over_cap'] = max(0, len(usable) - cap)
    usable = usable[:cap]

    batch = []
    key_by_local: Dict[str, Hashable] = {}
    clause_by_local: Dict[str, str] = {}
    for idx, it in enumerate(usable, start=1):
        local_id = f'k{idx}'
        clause = ' '.join(str(it['clause']).split())
        batch.append((local_id, ' '.join(str(it['need']).split()), clause))
        key_by_local[local_id] = it['key']
        clause_by_local[local_id] = clause
    telemetry['judged'] = len(batch)

    started = time.perf_counter()
    try:
        from generation.llm import llm_chat_completions_create

        raw = llm_chat_completions_create(
            messages=[
                {'role': 'system', 'content': _SYSTEM_PROMPT},
                {'role': 'user', 'content': _build_prompt(batch)},
            ],
            max_tokens=_MAX_TOKENS,
            temperature=0.0,
            response_format={'type': 'json_object'},
            usage_stage='polarity_judge',
        )
    except Exception as err:
        telemetry['ms'] = round((time.perf_counter() - started) * 1000.0, 1)
        telemetry['skipped'] = f'llm_error:{type(err).__name__}'
        logger.warning('Polarity judge gagal, label kamus dipakai: %s', str(err)[:160])
        return {}, telemetry
    telemetry['ms'] = round((time.perf_counter() - started) * 1000.0, 1)

    parsed = _parse_labels(raw)
    if parsed is None:
        telemetry['skipped'] = 'parse_error'
        logger.warning('Polarity judge: JSON tidak terbaca, label kamus dipakai.')
        return {}, telemetry

    results: Dict[Hashable, str] = {}
    for local_id, label in parsed.items():
        if local_id not in key_by_local:
            continue
        results[key_by_local[local_id]] = label
        action = downgrade_action(label)
        if action == ACTION_NEGATIVE:
            telemetry['to_negative'] = int(telemetry['to_negative']) + 1
        elif action == ACTION_DROP:
            telemetry['to_irrelevant'] = int(telemetry['to_irrelevant']) + 1
        if action is not None:
            logger.info(
                'Polarity judge: kamus=positif → LLM=%s: "%s"',
                label,
                clause_by_local[local_id][:160],
            )
    telemetry['answered'] = len(results)
    telemetry['kept'] = len(batch) - int(telemetry['to_negative']) - int(telemetry['to_irrelevant'])
    return results, telemetry
