"""Cascade polaritas: kamus dulu, LLM hanya boleh menurunkan positif (tidak pernah menaikkan)."""

from __future__ import annotations

import copy
import json
import re

import pytest

import generation.llm as llm
from generation import need_evidence as ne
from generation import polarity_judge as pj
from generation.evidence_verifier import (
    LABEL_CAVEAT,
    LABEL_IRRELEVANT,
    LABEL_SUPPORTING,
    quote_key,
    verify_quotes,
)

_ITEM_RE = re.compile(r'^\s+(k\d+): "(.*)"$', re.MULTILINE)


class FakeLlm:
    """LLM tiruan: label per potongan klausa; mencatat prompt yang dikirim."""

    def __init__(self, answers=None, raw=None, error=None):
        self.answers = answers or {}
        self.raw = raw
        self.error = error
        self.prompts = []

    def __call__(self, *, messages, **_kwargs):
        prompt = messages[-1]['content']
        self.prompts.append(prompt)
        if self.error is not None:
            raise self.error
        if self.raw is not None:
            return self.raw
        out = {}
        for local_id, clause in _ITEM_RE.findall(prompt):
            for fragment, label in self.answers.items():
                if fragment in clause:
                    out[local_id] = label
        return json.dumps(out)


@pytest.fixture
def fake_llm(monkeypatch):
    def install(**kwargs):
        fake = FakeLlm(**kwargs)
        monkeypatch.setenv('COFIND_POLARITY_LLM', 'true')
        monkeypatch.setattr(llm, 'llm_is_available', lambda: True)
        monkeypatch.setattr(llm, 'llm_chat_completions_create', fake)
        return fake

    return install


def _entry():
    entry = {
        'need_id': 'n1',
        'label': 'wifi kencang',
        'query': 'koneksi internet cepat dan stabil',
        'terms': ['wifi'],
        'n_reviews': 3,
        'n_pos': 2,
        'n_neg': 1,
        'best_sim': 0.9,
        'candidates': [
            {'id': 'c1', 'clause': 'wifinya ngadat terus', 'polarity': 'positive', 'sim': 0.9},
            {'id': 'c2', 'clause': 'wifi kencang banget', 'polarity': 'positive', 'sim': 0.88},
            {'id': 'c3', 'clause': 'wifi lemot pas sore', 'polarity': 'negative', 'sim': 0.87},
        ],
    }
    entry['data_verdict'] = ne.data_verdict(entry)
    return entry


def _without_flag(entry):
    out = copy.deepcopy(entry)
    out.pop('polarity_refined', None)
    return out


def test_downgrade_action_is_asymmetric():
    assert pj.downgrade_action(pj.LLM_COMPLAINT) == pj.ACTION_NEGATIVE
    assert pj.downgrade_action(pj.LLM_OFFTOPIC) == pj.ACTION_DROP
    assert pj.downgrade_action(pj.LLM_SUPPORT) is None
    assert pj.downgrade_action(None) is None


def test_llm_complaint_downgrades_positive_need_candidate(fake_llm):
    fake = fake_llm(answers={'ngadat': 'keluhan', 'kencang banget': 'mendukung'})
    entry = _entry()

    stats = ne.refine_need_polarity([[entry]])

    by_id = {c['id']: c for c in entry['candidates']}
    assert by_id['c1']['polarity'] == 'negative'
    assert by_id['c1']['polarity_source'] == 'llm'
    assert by_id['c2']['polarity'] == 'positive'
    assert (entry['n_pos'], entry['n_neg'], entry['n_reviews']) == (1, 2, 3)
    assert entry['data_verdict'] == ne.data_verdict(entry)
    assert stats['to_negative'] == 1 and stats['judged'] == 2
    # Kandidat negatif dari kamus tidak pernah dikirim ke LLM.
    assert 'lemot pas sore' not in fake.prompts[0]


def test_llm_offtopic_drops_candidate(fake_llm):
    fake_llm(answers={'ngadat': 'tidak_membahas'})
    entry = _entry()

    ne.refine_need_polarity([[entry]])

    assert [c['id'] for c in entry['candidates']] == ['c2', 'c3']
    assert (entry['n_pos'], entry['n_neg'], entry['n_reviews']) == (1, 1, 2)


def test_llm_support_never_upgrades_or_changes_anything(fake_llm):
    fake_llm(answers={'wifi': 'mendukung'})
    entry = _entry()
    before = copy.deepcopy(entry)

    ne.refine_need_polarity([[entry]])

    assert _without_flag(entry) == before
    assert entry['candidates'][2]['polarity'] == 'negative'


@pytest.mark.parametrize(
    'kwargs',
    [
        {'error': RuntimeError('quota')},
        {'raw': 'bukan json'},
        {'raw': '{"zz9": "keluhan", "k1": "label_aneh"}'},
    ],
    ids=['llm_error', 'invalid_json', 'unknown_id_and_label'],
)
def test_llm_failure_keeps_lexical_labels(fake_llm, kwargs):
    fake_llm(**kwargs)
    entry = _entry()
    before = copy.deepcopy(entry)

    ne.refine_need_polarity([[entry]])

    assert _without_flag(entry) == before


def test_disabled_flag_skips_llm(monkeypatch):
    fake = FakeLlm(answers={'ngadat': 'keluhan'})
    monkeypatch.setenv('COFIND_POLARITY_LLM', 'false')
    monkeypatch.setattr(llm, 'llm_is_available', lambda: True)
    monkeypatch.setattr(llm, 'llm_chat_completions_create', fake)
    entry = _entry()
    before = copy.deepcopy(entry)

    stats = ne.refine_need_polarity([[entry]])

    assert stats['skipped'] == 'disabled'
    assert fake.prompts == []
    assert _without_flag(entry) == before


def test_refined_entries_are_not_judged_twice(fake_llm):
    fake = fake_llm(answers={'ngadat': 'keluhan'})
    entry = _entry()

    ne.refine_need_polarity([[entry]])
    ne.refine_need_polarity([[entry]])

    assert len(fake.prompts) == 1


def test_item_cap_leaves_rest_lexical(fake_llm, monkeypatch):
    monkeypatch.setenv('COFIND_POLARITY_LLM_MAX_ITEMS', '1')
    fake_llm(answers={'ngadat': 'keluhan', 'kencang banget': 'keluhan'})
    entry = _entry()

    stats = ne.refine_need_polarity([[entry]])

    assert stats['over_cap'] == 1 and stats['judged'] == 1
    by_id = {c['id']: c for c in entry['candidates']}
    assert by_id['c1']['polarity'] == 'negative'
    assert by_id['c2']['polarity'] == 'positive'


# --------------------------------------------------------------------------
# Evidence Verifier
# --------------------------------------------------------------------------

POS = 'Wifi di sini kencang banget, cocok buat kerja seharian.'
NEG = 'Sayangnya wifi lemot dan sering putus waktu dipakai kerja.'
OFF = 'Pelayannya ramah dan harganya cukup terjangkau untuk mahasiswa.'


@pytest.fixture
def no_embedding(monkeypatch):
    import retrieval.dense as dense

    monkeypatch.setattr(
        dense, 'score_documents', lambda *_a, **_k: ([], {'skipped': 'model_unavailable'})
    )


@pytest.mark.parametrize(
    'llm_label,expected',
    [
        ('keluhan', LABEL_CAVEAT),
        ('tidak_membahas', LABEL_IRRELEVANT),
        ('mendukung', LABEL_SUPPORTING),
    ],
)
def test_verifier_downgrades_supporting_only(fake_llm, no_embedding, llm_label, expected):
    fake = fake_llm(
        answers={'kencang banget': llm_label, 'lemot': 'mendukung', 'ramah': 'mendukung'}
    )

    verdicts, tel = verify_quotes([POS, NEG, OFF], need_text='Wi-Fi cepat', pills=['wifi_kencang'])

    assert verdicts[quote_key(POS)]['label'] == expected
    # caveat / irrelevant dari kamus tidak dikirim dan tidak pernah naik.
    assert verdicts[quote_key(NEG)]['label'] == LABEL_CAVEAT
    assert verdicts[quote_key(OFF)]['label'] == LABEL_IRRELEVANT
    assert 'lemot' not in fake.prompts[0] and 'ramah' not in fake.prompts[0]
    assert tel['supporting'] + tel['caveat'] + tel['irrelevant'] == 3
    assert 'text' not in verdicts[quote_key(POS)]
    if expected != LABEL_SUPPORTING:
        assert verdicts[quote_key(POS)]['source'] == 'evidence_verifier+llm'
