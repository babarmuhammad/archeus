"""Codex delta15 findings: a big transcript is streamed not memoised, core.worktree is read
with git's quoting, the background usage poll shares the single-flight lock."""

from claude_sessions import flowgraph, repos, usage


def test_a_transcript_over_the_memo_size_is_streamed_and_not_kept(monkeypatch, tmp_path):
    path = tmp_path / 't.jsonl'
    path.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO_MAX_BYTES', 0)
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    monkeypatch.setattr(flowgraph, 'build_events', lambda p, harness='claude', offset=0: iter(()))
    got = flowgraph._events_memo(str(path), 'claude')
    assert not isinstance(got, list)
    assert flowgraph._TAIL_MEMO == {}


def test_a_small_transcript_is_kept(monkeypatch, tmp_path):
    path = tmp_path / 't.jsonl'
    path.write_text('{}\n', encoding='utf-8')
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    monkeypatch.setattr(flowgraph, 'build_events', lambda p, harness='claude', offset=0: iter(()))
    flowgraph._events_memo(str(path), 'claude')
    assert len(flowgraph._TAIL_MEMO) == 1


def test_core_worktree_is_read_with_git_quoting():
    assert repos._cfg_value(' "../../../child #1" ') == '../../../child #1'
    assert repos._cfg_value('../child  # a note') == '../child'
    assert repos._cfg_value('"a\\\\b"') == 'a\\b'


def test_a_submodule_with_a_quoted_core_worktree_links_back(tmp_path):
    tree = tmp_path / 'tree #1'
    store = tmp_path / 'store'
    tree.mkdir()
    store.mkdir()
    rel = '../tree #1'
    (store / 'config').write_text('[core]\n\tworktree = "%s"\n' % rel, encoding='utf-8')
    assert repos._linked_back(str(tree), str(store))


def test_the_background_poll_runs_under_the_refresh_lock(monkeypatch):
    seen = []

    def poll(name, d, active):
        seen.append(usage._refresh_lock.locked())
        usage._stop.set()
        return True

    monkeypatch.setattr(usage, '_targets', lambda: [('a', 'd')])
    monkeypatch.setattr(usage, '_poll_account', poll)
    usage._stop.clear()
    try:
        usage._background()
    finally:
        usage._stop.clear()
    assert seen == [True]
