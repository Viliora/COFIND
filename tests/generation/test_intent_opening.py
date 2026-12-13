"""Kalimat pembuka modal ("Anda sedang mencari ..."): keluaran LLM rusak jatuh ke fallback."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from recommendation import quotes

QUERY = 'ga mau yang ada asap rokok'
FALLBACK = f'Anda sedang mencari coffee shop dengan kebutuhan: "{QUERY}".'


def _opening(llm_text: str, finish_reason: str = 'stop') -> str:
    with (
        patch.object(quotes, 'llm_is_available', return_value=True),
        patch.object(quotes, 'llm_chat_completions_create', return_value=llm_text) as call,
        patch.object(quotes, 'get_last_llm_finish_reason', return_value=finish_reason),
    ):
        line = quotes._build_user_intent_opening([], QUERY, ['bebas asap rokok'])
    kwargs = call.call_args.kwargs
    assert kwargs['usage_stage'] == 'intent_opening'
    assert kwargs['max_tokens'] >= 256  # model thinking butuh ruang token
    return line


def test_valid_llm_sentence_is_used():
    line = _opening('Anda sedang mencari coffee shop yang bebas asap rokok.')
    assert line == 'Anda sedang mencari coffee shop yang bebas asap rokok.'


@pytest.mark.parametrize('llm_text', ['natural summary of', 'the provided information.'])
def test_fragment_or_english_falls_back(llm_text):
    assert _opening(llm_text) == FALLBACK


def test_truncated_answer_falls_back():
    assert _opening('Anda sedang mencari coffee shop yang', finish_reason='length') == FALLBACK
