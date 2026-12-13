"""_stream_curation: urutan event progress selama kurasi bertahap."""

from recommendation import pipeline


def _fake_curation(batches, outcome):
    def gen():
        for size in batches:
            yield ('batch', size)
        return outcome

    return gen()


def _run(monkeypatch, batches):
    outcome = {'recommendations': [], 'summary_stats': {}, 'telemetry': {}}
    monkeypatch.setattr(pipeline, '_start_curation', lambda *a: _fake_curation(batches, outcome))
    gen = pipeline._stream_curation([], None, None, [], [])
    events = []
    try:
        while True:
            events.append(next(gen))
    except StopIteration as done:
        return events, done.value, outcome


def test_rerank_sent_once_then_summary_per_batch(monkeypatch):
    events, value, outcome = _run(monkeypatch, [3, 2])
    assert [e[1]['stage'] for e in events] == ['rerank', 'summary', 'summary']
    assert events[0][1]['shortlisted'] == 3
    assert value is outcome


def test_no_batches_still_reports_empty_rerank(monkeypatch):
    events, value, outcome = _run(monkeypatch, [])
    assert [(e[1]['stage'], e[1]['shortlisted']) for e in events] == [('rerank', 0)]
    assert value is outcome
