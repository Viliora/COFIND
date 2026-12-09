"""Panggilan LLM untuk pipeline dan parsing JSON keluaran LLM (dengan perbaikan)."""

from __future__ import annotations

import json
import re

from generation.llm import (
    HF_MODEL,
    get_llm_run_route,
    llm_chat_completions_create,
    llm_is_available,
)

try:
    import importlib

    repair_json = importlib.import_module('json_repair').repair_json
except Exception:
    repair_json = None


def _extract_json_candidate(raw_text, expected='any'):
    """
    Ekstrak kandidat JSON dari output LLM (hapus markdown/fence + ambil blok utama).
    expected: 'array' | 'object' | 'any'
    """
    text = str(raw_text or '').strip()
    if not text:
        return ''
    # Hapus code fence pembungkus jika ada.
    text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s*```$', '', text)
    text = text.strip()

    if expected in ('array', 'any'):
        m = re.search(r'\[[\s\S]*\]', text)
        if m:
            return m.group(0).strip()
    if expected in ('object', 'any'):
        m = re.search(r'\{[\s\S]*\}', text)
        if m:
            return m.group(0).strip()
    return text


def _parse_llm_json_with_repair(
    raw_text,
    *,
    expected='any',
    model=None,
    max_llm_passes=2,
    usage_stage='json_repair',
):
    """
    Parse JSON output LLM, lalu repair pass LLM jika parse gagal.
    expected: 'array' | 'object' | 'any'
    """

    def _validate_shape(obj):
        if expected == 'array' and not isinstance(obj, list):
            raise ValueError('expected array')
        if expected == 'object' and not isinstance(obj, dict):
            raise ValueError('expected object')
        return obj

    candidate = _extract_json_candidate(raw_text, expected=expected)
    if candidate:
        try:
            return _validate_shape(json.loads(candidate))
        except Exception:
            pass
        if repair_json is not None:
            try:
                fixed = repair_json(candidate, skip_json_loads=True)
                return _validate_shape(json.loads(str(fixed)))
            except Exception:
                pass

    if not llm_is_available():
        raise ValueError('LLM unavailable for JSON repair')

    shape_hint = (
        'JSON array'
        if expected == 'array'
        else ('JSON object' if expected == 'object' else 'valid JSON')
    )
    repair_messages = [
        {
            'role': 'system',
            'content': (
                f'You are a precise JSON fixer. Output ONLY {shape_hint} valid, '
                'without markdown, code fences, or any explanation.'
            ),
        },
        {
            'role': 'user',
            'content': f'Fix this into {shape_hint}:\n{str(raw_text or "")[:3200]}',
        },
    ]
    repaired_text = str(raw_text or '')
    passes = max(1, min(int(max_llm_passes or 2), 2))
    for _ in range(passes):
        repaired = llm_chat_completions_create(
            model=model,
            messages=repair_messages[:-1]
            + [{'role': 'user', 'content': f'Fix this into {shape_hint}:\n{repaired_text[:3200]}'}],
            max_tokens=320,
            temperature=0.0,
            top_p=0.9,
            usage_stage=usage_stage,
        )
        repaired_candidate = _extract_json_candidate(repaired, expected=expected)
        try:
            return _validate_shape(json.loads(repaired_candidate))
        except Exception:
            if repair_json is not None:
                try:
                    fixed = repair_json(repaired_candidate, skip_json_loads=True)
                    return _validate_shape(json.loads(str(fixed)))
                except Exception:
                    pass
            repaired_text = repaired
    raise ValueError('JSON repair failed after max iterations')


def _llm_model_id():
    return (HF_MODEL or 'meta-llama/Meta-Llama-3-8B').strip()


def _llm_chat_for_pipeline(*, messages, max_tokens, temperature, usage_stage=None, **kwargs):
    """Adapter chat completion untuk tahap keputusan LLM di generation.grounding."""
    route = get_llm_run_route()
    use_hf_only = route is not None and route.mode == 'hf'
    return llm_chat_completions_create(
        model=_llm_model_id() if use_hf_only else None,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
        usage_stage=usage_stage or 'pipeline',
        prefer_provider='hf' if use_hf_only else 'gemini',
        response_format=kwargs.get('response_format'),
    )


def _llm_ready_for_recommend_run():
    """True jika run rekomendasi boleh memanggil LLM (setelah probe route)."""
    route = get_llm_run_route()
    if route is None:
        return llm_is_available()
    return route.mode != 'off'
