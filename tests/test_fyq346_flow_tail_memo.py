from claude_sessions import flowgraph


def test_tail_events_parses_an_unchanged_transcript_once(tmp_path, monkeypatch):
    f = tmp_path / 'session.jsonl'
    f.write_text('{}\n', encoding='utf-8')
    calls = []

    def fake_build(path, *, harness='claude', limit=None, offset=0):
        calls.append(path)
        yield {'o': 1, 'type': 'user'}
        yield {'o': 2, 'type': 'assistant'}

    monkeypatch.setattr(flowgraph, 'build_events', fake_build)

    first = flowgraph.tail_events(str(f), 0)
    second = flowgraph.tail_events(str(f), 0)
    assert first == second
    assert len(calls) == 1

    f.write_text('{}\n{}\n', encoding='utf-8')
    flowgraph.tail_events(str(f), 0)
    assert len(calls) == 2
