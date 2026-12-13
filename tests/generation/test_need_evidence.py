"""Bukti per need (semantik + leksikal), validasi verdict LLM, dan guard cakupan need."""

from __future__ import annotations

from generation import need_evidence as ne
from retrieval import dense as semantic_match

REVIEWS = [
    {'id': 1, 'rating': 5, 'text': 'Tempatnya nyaman buat nugas, mushollanya bagus dan bersih.'},
    {'id': 2, 'rating': 4, 'text': 'Suasananya sunyi, enak buat fokus kerja.'},
    {'id': 3, 'rating': 2, 'text': 'Sayang colokan minim, susah ngecas laptop.'},
    {'id': 4, 'rating': 5, 'text': 'Kopinya enak dan pelayanannya ramah.'},
]

# Kemiripan makna tiruan (need query -> potongan klausa yang dianggap relevan).
SEMANTIC = {
    'tersedia musala atau tempat sholat': ('mushollanya bagus dan bersih', 0.93),
    'suasana tenang, tidak berisik': ('Suasananya sunyi', 0.95),
    'banyak colokan untuk ngecas laptop': ('colokan minim', 0.88),
}


def _stub_semantic(monkeypatch):
    monkeypatch.setattr(semantic_match, 'model_available', lambda: True)

    def fake_score(query, items):
        clause = SEMANTIC.get(query, ('', 0.0))[0].lower()
        return [
            0.8 if clause and clause.split()[0] in (t or '').lower() else 0.1 for _, t in items
        ], {}

    def fake_match(reviews, terms, threshold=None, max_clauses=None):
        clause, sim = SEMANTIC.get(terms[0], ('', 0.0))
        out = {}
        for idx, review in enumerate(reviews):
            if clause and clause.lower() in review['text'].lower() and sim >= (threshold or 0):
                out[idx] = {'score': sim, 'clause': clause, 'term': terms[0]}
        return out, {}

    monkeypatch.setattr(semantic_match, 'score_reviews_by_id', fake_score)
    monkeypatch.setattr(semantic_match, 'match_reviews', fake_match)


def _needs():
    return ne.needs_from_intent(
        [
            {'label': 'musala', 'query': 'tersedia musala atau tempat sholat'},
            {'label': 'tidak terlalu ribut', 'query': 'suasana tenang, tidak berisik'},
            {'label': 'colokan', 'query': 'banyak colokan untuk ngecas laptop'},
            {'label': 'parkir luas', 'query': 'area parkir yang luas'},
        ]
    )


def test_semantic_match_finds_musala_without_spelling_match(monkeypatch):
    _stub_semantic(monkeypatch)
    rows = {r['label']: r for r in ne.collect_need_evidence(REVIEWS, _needs())}
    assert rows['musala']['data_verdict'] == ne.VERDICT_SUPPORTED
    assert rows['musala']['candidates'][0]['clause'] == 'mushollanya bagus dan bersih'
    assert rows['tidak terlalu ribut']['data_verdict'] == ne.VERDICT_SUPPORTED
    assert rows['colokan']['data_verdict'] == ne.VERDICT_COMPLAINED
    assert rows['parkir luas']['data_verdict'] == ne.VERDICT_ABSENT


def test_clause_polarity_absence_and_idioms():
    assert ne.clause_polarity('ngga ada musholla') == 'negative'
    assert ne.clause_polarity('sayangnya kurang mushola') == 'negative'
    assert ne.clause_polarity('mushollanya bagus') == 'positive'
    assert ne.clause_polarity('tidak ramai') == 'positive'
    assert ne.clause_polarity('nyaman banget buat duduk lama') == 'positive'
    assert ne.clause_polarity('pelayanan lama banget') == 'negative'


def test_validator_rejects_absent_verdict_when_strong_evidence(monkeypatch):
    _stub_semantic(monkeypatch)
    evidence = ne.collect_need_evidence(REVIEWS, _needs())
    llm_needs = [
        {'id': 'n1', 'verdict': 'tidak_dibahas', 'evidence': []},  # salah: ada bukti kuat
        {'id': 'n2', 'verdict': 'didukung', 'evidence': ['c999']},  # ID palsu dibuang
        {'id': 'n4', 'verdict': 'didukung', 'evidence': []},  # tanpa kandidat sama sekali
    ]
    verdicts, stats = ne.validate_need_verdicts(llm_needs, evidence)
    by_label = {v['label']: v for v in verdicts}
    assert by_label['musala']['verdict'] == ne.VERDICT_SUPPORTED
    assert by_label['musala']['source'] == 'override'
    assert (
        by_label['tidak terlalu ribut']['evidence']
        and 'c999' not in by_label['tidak terlalu ribut']['evidence']
    )
    assert by_label['parkir luas']['verdict'] == ne.VERDICT_ABSENT
    assert by_label['colokan']['source'] == 'data'  # LLM tidak mengisi -> diisi dari data
    assert stats['overridden'] == 2


def test_guard_adds_missing_needs_and_absence(monkeypatch):
    _stub_semantic(monkeypatch)
    evidence = ne.collect_need_evidence(REVIEWS, _needs())
    verdicts, _ = ne.validate_need_verdicts([], evidence)
    paragraph = 'Toko ini cocok buat kerja karena suasananya sunyi dan enak buat fokus.'
    out, added = ne.ensure_need_coverage(paragraph, evidence, verdicts)
    assert any('musala' in s and 'mushollanya bagus' in s for s in added)
    assert any('colokan' in s and 'mengeluhkan' in s for s in added)
    assert any(s.startswith('Belum ada ulasan yang membahas parkir luas') for s in added)
    # Need yang sudah dibahas (tenang/sunyi) tidak diduplikasi.
    assert not any('tidak terlalu ribut' in s for s in added)
    assert out.startswith(paragraph)


def test_guard_no_duplicate_when_paragraph_covers_everything(monkeypatch):
    _stub_semantic(monkeypatch)
    evidence = ne.collect_need_evidence(REVIEWS, _needs())
    verdicts, _ = ne.validate_need_verdicts([], evidence)
    paragraph = (
        'Toko ini pas buat kerja karena suasananya sunyi dan mushollanya bagus. '
        'Sayangnya ada keluhan colokan minim. Belum ada ulasan yang membahas parkir luas.'
    )
    out, added = ne.ensure_need_coverage(paragraph, evidence, verdicts)
    assert added == []
    assert out == paragraph


def test_needs_fallback_to_keywords_and_pills():
    needs = ne.needs_from_intent([], fallback_keywords=['coffee', 'wifi', 'musala'])
    assert [n['label'] for n in needs] == ['wifi', 'musala']
    pill_needs = ne.needs_from_pills(
        ['musholla'],
        pill_labels={'musholla': 'Ada musholla'},
        pill_mapping={'musholla': {'dense_query': 'ada musholla', 'review_keywords': ['sholat']}},
    )
    assert pill_needs[0]['query'] == 'ada musholla'
    assert 'sholat' in pill_needs[0]['terms']


def _evidence_and_verdicts(monkeypatch):
    _stub_semantic(monkeypatch)
    evidence = ne.collect_need_evidence(REVIEWS, _needs())
    verdicts, _ = ne.validate_need_verdicts([], evidence)
    return evidence, verdicts


def test_modal_quotes_come_from_need_clauses(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    display, caveats = ne.need_modal_quotes(evidence, verdicts)
    assert [row['need_label'] for row in display] == ['musala', 'tidak terlalu ribut']
    assert display[0]['quote'] == 'mushollanya bagus dan bersih'
    assert display[0]['quote_full'].startswith('Tempatnya nyaman')
    assert caveats and caveats[0]['need_label'] == 'colokan'
    # Kopi/pelayanan (ulasan 4) tidak diminta user, jadi tidak muncul sebagai kutipan.
    assert all(row['review_id'] != 4 for row in display + caveats)


def test_support_predicate_uses_needs_not_retrieval_tokens(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    supports = ne.need_support_predicate(evidence, verdicts)
    assert supports('mushollanya bagus dan bersih')
    assert not supports('wifi kencang')  # token retrieval bocoran hint pill
    assert not supports('colokan minim')  # keluhan bukan dukungan


def test_deterministic_paragraph_covers_every_need(monkeypatch):
    evidence, _ = _evidence_and_verdicts(monkeypatch)
    text = ne.deterministic_need_paragraph('Upz', evidence, avg_rating=4.6)
    assert text.startswith('Upz layak dipertimbangkan untuk musala dan tidak terlalu ribut')
    assert 'mengeluhkan' in text and 'colokan minim' in text
    assert 'Belum ada ulasan yang membahas parkir luas' in text
    assert 'wifi' not in text.lower()


def test_citation_check_drops_uncited_and_unsupported_claims(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    cid = {e['label']: e['candidates'][0]['id'] for e in evidence if e['candidates']}
    sentences = [
        {
            'text': 'Upz pas buat kerja karena mushollanya bagus dan bersih.',
            'evidence': [cid['musala']],
            'need': ['n1'],
        },
        {
            'text': 'Suasananya sunyi jadi enak fokus.',
            'evidence': [cid['tidak terlalu ribut']],
            'need': ['n2'],
        },
        {'text': 'Belum ada ulasan yang membahas parkir luas.', 'evidence': [], 'need': ['n4']},
        {
            'text': 'Sebaiknya datang sebelum sore agar dapat tempat.',
            'evidence': [cid['musala']],
            'need': ['n1'],
        },
        {'text': 'Parkirnya luas dan mudah.', 'evidence': [cid['musala']], 'need': ['n4']},
        {'text': 'Belum ada ulasan soal musala.', 'evidence': [], 'need': ['n1']},
        {'text': 'Pokoknya recommended banget.', 'evidence': [], 'need': []},
    ]
    kept, stats = ne.check_sentence_citations(
        sentences,
        evidence,
        verdicts,
        shop_name='Upz',
        use_embedding=False,
    )
    assert kept == [
        'Upz pas buat kerja karena mushollanya bagus dan bersih.',
        'Suasananya sunyi jadi enak fokus.',
        'Belum ada ulasan yang membahas parkir luas.',
    ]
    assert stats['absence_sentences'] == 1
    assert stats['reasons'] == {
        'unsupported_fact': 1,
        'absent_need_claim': 1,
        'contradicts_evidence': 1,
        'uncited': 1,
    }


def test_negation_tak_is_not_a_complaint():
    assert ne.clause_polarity('tenang dan tak berisik') == 'positive'


def test_term_window_avoids_whole_review_polarity():
    text = 'SANGAT BAIK, RAPI, ADEM, SOFANYA WANGI, KADANG KALAU RAMAI WIFINYA AGAK DROP'
    window = ne._term_window(text, ['adem'])
    assert 'ADEM' in window and 'DROP' not in window
    assert ne.clause_polarity(window) == 'positive'


def test_double_negative_jarang_ribut_is_praise():
    assert ne.clause_polarity('pengunjung disini jarang ribut') == 'positive'
    assert ne.clause_polarity('jarang ada colokan') == 'negative'


def test_lexical_terms_match_as_phrase_not_bag_of_words():
    reviews = [
        {'text': 'saya sama anak saya kesini, tidak banyak yang kecil porsinya'},
        {'text': 'Sofanya nyaman'},
        {'text': 'tempat duduknya yang nyaman'},
    ]
    assert ne._lexical_hits(
        reviews, ['tidak banyak anak kecil', 'sofa', 'tempat duduk nyaman']
    ) == [1, 2]


def test_generic_semantic_noise_does_not_override_llm_absent(monkeypatch):
    # "Suasananya sunyi" pada 0.90 untuk need lain = noise generik; LLM bilang tidak dibahas.
    monkeypatch.setitem(SEMANTIC, 'tersedia sofa empuk', ('Suasananya sunyi', 0.90))
    _stub_semantic(monkeypatch)
    needs = ne.needs_from_intent([{'label': 'sofa empuk', 'query': 'tersedia sofa empuk'}])
    evidence = ne.collect_need_evidence(REVIEWS, needs)
    verdicts, stats = ne.validate_need_verdicts(
        [{'id': 'n1', 'verdict': 'tidak_dibahas', 'evidence': []}],
        evidence,
    )
    assert verdicts[0]['verdict'] == ne.VERDICT_ABSENT and verdicts[0]['source'] == 'llm'


def test_negated_need_lexical_mentions_are_complaints_not_strong(monkeypatch):
    _stub_semantic(monkeypatch)
    reviews = [
        {'id': 1, 'rating': 3, 'text': 'Sore hari banyak anak kecil berlarian.'},
        {'id': 2, 'rating': 5, 'text': 'Enak, tidak ada anak kecil jadi tenang.'},
    ]
    needs = ne.needs_from_intent(
        [
            {
                'label': 'tidak banyak anak kecil',
                'query': 'bebas anak kecil',
                'terms': ['anak kecil'],
            },
        ]
    )
    entry = ne.collect_need_evidence(reviews, needs)[0]
    polarity = {c['review_id']: c['polarity'] for c in entry['candidates']}
    assert polarity == {1: 'negative', 2: 'positive'}
    assert not ne.has_strong_evidence(entry)


SMOKE_FREE_NEED = {
    'label': 'bebas asap rokok',
    'query': 'ruangan bebas asap rokok atau area non smoking',
    'terms': ['bebas rokok', 'non smoking'],
}


def test_unwanted_stems_come_from_negation_scope():
    assert ne._unwanted_need_stems(SMOKE_FREE_NEED) == {'asap', 'rokok', 'smoking'}


def test_negated_need_semantic_hits_judged_against_the_need(monkeypatch):
    # Embedding menyamakan "ada ruangan smoking" dengan "bebas rokok"; sentimennya pun positif.
    monkeypatch.setattr(semantic_match, 'model_available', lambda: True)
    monkeypatch.setattr(
        semantic_match, 'score_reviews_by_id', lambda q, items: ([0.1] * len(items), {})
    )

    def fake_match(reviews, terms, threshold=None, max_clauses=None):
        return {
            i: {'score': 0.89, 'clause': r['text'], 'term': terms[0]} for i, r in enumerate(reviews)
        }, {}

    monkeypatch.setattr(semantic_match, 'match_reviews', fake_match)
    reviews = [
        {'id': 1, 'rating': 5, 'text': 'Tersedia ruangan smoking indoor'},
        {'id': 2, 'rating': 5, 'text': 'Area bebas smoking dikasi AC'},
        {'id': 3, 'rating': 4, 'text': 'Ruang non smoking masih ada sedikit aroma asap rokok'},
    ]
    entry = ne.collect_need_evidence(reviews, ne.needs_from_intent([SMOKE_FREE_NEED]))[0]
    polarity = {c['review_id']: c['polarity'] for c in entry['candidates']}
    assert polarity == {1: 'negative', 2: 'positive', 3: 'negative'}  # 3: "asap rokok" tanpa negasi
    # Klausa yang tidak menyebut hal yang tidak diinginkan kembali ke sentimen klausa.
    unwanted = ne._unwanted_need_stems(SMOKE_FREE_NEED)
    assert ne._negated_need_clause_polarity('Suasananya tenang dan sejuk', unwanted) is None


def test_absence_sentence_with_membahas_and_negation_collision(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    sentences = [
        {'text': 'Suasananya sunyi dan tidak berisik.', 'evidence': ['c2'], 'need': ['n2']},
        {'text': 'Ulasan yang ada belum membahas parkir luas.', 'evidence': [], 'need': []},
    ]
    kept, stats = ne.check_sentence_citations(sentences, evidence, verdicts, use_embedding=False)
    assert len(kept) == 2 and stats['absence_sentences'] == 1


def test_coverage_sentence_reports_number_of_supporting_reviews(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    by_label = {e['label']: e for e in evidence}
    verdict_by_id = {v['need_id']: v for v in verdicts}
    musala = by_label['musala']  # 1 ulasan positif
    single = ne.coverage_sentence(musala, verdict_by_id[musala['need_id']])
    assert 'baru satu ulasan' in single

    many = dict(musala, n_pos=3)
    plural = ne.coverage_sentence(many, verdict_by_id[musala['need_id']])
    assert 'setidaknya 3 ulasan' in plural and 'baru satu' not in plural


def test_citation_check_drops_overgeneralized_claim_on_thin_evidence(monkeypatch):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    musala = next(e for e in evidence if e['label'] == 'musala')
    cid = musala['candidates'][0]['id']
    sentence = [
        {
            'text': 'Pengunjung umumnya menyebut mushollanya bagus dan bersih.',
            'evidence': [cid],
            'need': [musala['need_id']],
        }
    ]

    kept, stats = ne.check_sentence_citations(sentence, evidence, verdicts, use_embedding=False)
    assert kept == [] and stats['reasons'] == {'overgeneralized': 1}

    honest = [
        {
            'text': 'Satu pengunjung menyebut mushollanya bagus dan bersih.',
            'evidence': [cid],
            'need': [musala['need_id']],
        }
    ]
    kept, _ = ne.check_sentence_citations(honest, evidence, verdicts, use_embedding=False)
    assert len(kept) == 1

    # Dengan >= 2 ulasan pendukung, generalisasi diperbolehkan.
    widened = [dict(e, n_pos=3) if e is musala else e for e in evidence]
    kept, _ = ne.check_sentence_citations(sentence, widened, verdicts, use_embedding=False)
    assert len(kept) == 1


def test_vector_lookup_uses_unflattened_review_text(monkeypatch):
    """Regresi T9: teks untuk lookup vektor harus sama dengan teks yang di-hash backfill.

    generation.need_evidence dulu mengirim teks yang spasinya diratakan, sedangkan backfill dan lajur
    dense memakai `reviews.review_text` apa adanya. Hash tidak cocok sehingga tiap request
    meng-embed ulang dan menimpa vektor tersimpan.
    """
    from retrieval import hybrid

    review = {
        'id': 9,
        'rating': 5,
        'text': 'Kopinya enak\n\nTempatnya sunyi, enak buat fokus kerja.',
    }
    sent = []

    monkeypatch.setattr(semantic_match, 'model_available', lambda: True)

    def spy_score(query, items):
        sent.extend(items)
        return [0.0] * len(items), {}

    monkeypatch.setattr(semantic_match, 'score_reviews_by_id', spy_score)
    monkeypatch.setattr(semantic_match, 'match_reviews', lambda *a, **k: ({}, {}))
    ne.collect_need_evidence(
        [review], ne.needs_from_intent([{'label': 'tenang', 'query': 'suasana tenang'}])
    )

    assert sent == [(9, review['text'])]
    assert sent[0][1] == hybrid.review_text(review)


# Karakterisasi check_sentence_citations: mengunci keluaran (kalimat lolos + statistik)
# untuk cabang yang belum dites di atas: cek embedding, kontek tambahan, opening_dropped,
# format dropped_texts, item kalimat string, dan kalimat ketiadaan campuran yang bersitasi.
_CITATION_SENTENCES = [
    {'text': 'Harganya murah untuk ukuran tempat ini.', 'evidence': ['c1'], 'need': ['n1']},
    {
        'text': 'Upz pas buat kerja karena mushollanya bagus dan bersih.',
        'evidence': ['c1'],
        'need': ['n1'],
    },
    'Kalimat polos tanpa sitasi apapun.',
    {'text': 'Cocok untuk ibadah dengan nyaman.', 'evidence': ['c1'], 'need': ['n1']},
    {'text': 'Lokasinya strategis di pusat kota.', 'cite': 'c2', 'need': 'n2'},
    {'text': 'Tersedia promo setiap akhir pekan.', 'evidence': ['c3'], 'need': ['n3']},
    {'text': '', 'evidence': []},
    {
        'text': 'Belum ada ulasan soal colokan, tapi suasananya sunyi.',
        'evidence': ['c2'],
        'need': ['n2'],
    },
]
_KEPT_BASE = [
    'Upz pas buat kerja karena mushollanya bagus dan bersih.',
    'Belum ada ulasan soal colokan, tapi suasananya sunyi.',
]
_DROPPED_BASE = [
    '[unsupported_fact:harga,murah] Harganya murah untuk ukuran tempat ini.',
    '[uncited] Kalimat polos tanpa sitasi apapun.',
    '[ungrounded] Cocok untuk ibadah dengan nyaman.',
    '[ungrounded] Lokasinya strategis di pusat kota.',
    '[unsupported_fact:promo] Tersedia promo setiap akhir pekan.',
]


def _citation_stats(kept, dropped, reasons, embedding_checks):
    return {
        'method': 'citation',
        'sentences': 7,
        'kept': kept,
        'dropped': dropped,
        'absence_sentences': 0,
        'embedding_checks': embedding_checks,
        'reasons': reasons,
        'dropped_texts': None,
        'opening_dropped': True,
    }


def _run_citations(monkeypatch, dense_patches=None, **kwargs):
    evidence, verdicts = _evidence_and_verdicts(monkeypatch)
    assert {e['label']: e['candidates'][0]['id'] for e in evidence if e['candidates']} == {
        'musala': 'c1',
        'tidak terlalu ribut': 'c2',
        'colokan': 'c3',
    }
    for name, value in (dense_patches or {}).items():
        monkeypatch.setattr(semantic_match, name, value)
    kept, stats = ne.check_sentence_citations(
        _CITATION_SENTENCES, evidence, verdicts, shop_name='Upz', **kwargs
    )
    dropped_texts = stats.pop('dropped_texts')
    stats['dropped_texts'] = None
    return kept, stats, dropped_texts


def test_citation_check_without_embedding(monkeypatch):
    kept, stats, dropped = _run_citations(monkeypatch, use_embedding=False)
    assert kept == _KEPT_BASE
    assert dropped == _DROPPED_BASE
    assert stats == _citation_stats(2, 5, {'unsupported_fact': 2, 'uncited': 1, 'ungrounded': 2}, 0)


def test_citation_check_extra_context_allows_fact_tokens(monkeypatch):
    kept, stats, dropped = _run_citations(
        monkeypatch, use_embedding=False, extra_context=['promo akhir pekan']
    )
    assert kept == _KEPT_BASE
    assert dropped[-1] == '[ungrounded] Tersedia promo setiap akhir pekan.'
    assert stats == _citation_stats(2, 5, {'unsupported_fact': 1, 'uncited': 1, 'ungrounded': 3}, 0)


def test_citation_check_embedding_rescues_paraphrase(monkeypatch):
    def score(text, docs):
        return [0.9 if 'ibadah' in text else 0.2 for _ in docs], {}

    kept, stats, dropped = _run_citations(monkeypatch, {'score_documents': score})
    assert kept == [_KEPT_BASE[0], 'Cocok untuk ibadah dengan nyaman.', _KEPT_BASE[1]]
    assert dropped == [d for d in _DROPPED_BASE if 'ibadah' not in d]
    assert stats == _citation_stats(3, 4, {'unsupported_fact': 2, 'uncited': 1, 'ungrounded': 1}, 2)


def test_citation_check_embedding_unavailable_or_failing(monkeypatch):
    expected_reasons = {'unsupported_fact': 2, 'uncited': 1, 'ungrounded': 2}
    unavailable = {
        'model_available': lambda: False,
        'score_documents': lambda text, docs: ([0.99], {}),
    }
    kept, stats, dropped = _run_citations(monkeypatch, unavailable)
    assert (kept, dropped) == (_KEPT_BASE, _DROPPED_BASE)
    assert stats == _citation_stats(2, 5, expected_reasons, 0)

    def boom(text, docs):
        raise RuntimeError('embedding gagal')

    failing = {'model_available': lambda: True, 'score_documents': boom}
    kept, stats, dropped = _run_citations(monkeypatch, failing)
    assert (kept, dropped) == (_KEPT_BASE, _DROPPED_BASE)
    assert stats == _citation_stats(2, 5, expected_reasons, 2)


def test_fact_token_accepts_review_spelling_variants():
    assert ne._fact_supported('indoor', {'indoorny', 'sejuk'})
    assert ne._fact_supported('parkir', {'parkiran'})
    # Fakta pendek tanpa toleransi: "buka" bukan "bukan", "jam" bukan "jamur".
    assert not ne._fact_supported('buka', {'bukan'})
    assert not ne._fact_supported('jam', {'jamur'})
    assert not ne._fact_supported('indoor', {'outdoor'})


def test_guard_label_lowercased_mid_sentence_but_acronyms_kept():
    assert ne.mid_sentence_label('Kursi empuk') == 'kursi empuk'
    assert ne.mid_sentence_label('AC dingin') == 'AC dingin'
    assert ne.join_labels(['Ruangan dingin', 'wifi']) == 'ruangan dingin dan wifi'
