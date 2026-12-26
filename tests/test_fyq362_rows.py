"""Audit rows r55 T-2305..T-2312 (fyq362): waiter permit on start failure, sandbox
vocabulary, stats cache sharing and FIFO refresh, choice file replay, rev-parse
failure read as unborn HEAD, workspace help, memo eviction and copies, HEAD read
decode errors, worklog summary cap, memdirty line breaks."""

import json
import os
import socket
import threading

import pytest

from claude_sessions import codex, flowgraph, gui, harnesses, main, memdirty_hook
from claude_sessions import proc, review, sessions, stats, versions, worklog, cli
from claude_sessions.gui_api import BadRequest


def test_a_waiter_whose_thread_fails_to_start_gives_its_permit_back(monkeypatch):
    srv = gui.make_server(0)
    try:
        for _ in range(gui.MAX_CONNECTIONS):
            assert srv._slots.acquire(blocking=False)

        class NoThread:
            def __init__(self, *a, **kw):
                pass

            def start(self):
                raise RuntimeError("can't start new thread")

        monkeypatch.setattr(gui.threading, 'Thread', NoThread)
        a, b = socket.socketpair()
        try:
            with pytest.raises(RuntimeError):
                srv.process_request(a, ('127.0.0.1', 1))
            assert a.fileno() == -1
        finally:
            b.close()
        taken = 0
        while srv._waiters.acquire(blocking=False):
            taken += 1
        assert taken == gui.MAX_WAITERS
    finally:
        srv.server_close()


def test_a_sandbox_outside_the_harness_vocabulary_is_refused_before_launch(monkeypatch):
    real = harnesses.of(None)
    monkeypatch.setattr(harnesses, 'of',
                        lambda cfgdir=None: {**real, 'sandboxes': ('read-only', 'workspace-write')})
    launched = []
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **kw: launched.append(a) or (True, ''))
    with pytest.raises(BadRequest):
        gui._api_launch({}, {'path': '', 'enc': '', 'choice': 'new',
                             'opts': {'sandbox': '-c'}})
    assert launched == []
    gui._api_launch({}, {'path': '', 'enc': '', 'choice': 'new',
                         'opts': {'sandbox': 'read-only'}})
    assert len(launched) == 1


def test_codex_sandbox_goes_through_the_plain_value_check():
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex', 'new', {'sandbox': '-c'}, '')
    assert codex.launch_argv('codex', 'new', {'sandbox': 'read-only'}, '')[-2:] == ['-s', 'read-only']


@pytest.fixture
def no_disk_cache(monkeypatch):
    monkeypatch.setattr(stats, '_disk_cache', {})
    monkeypatch.setattr(sessions, '_info_cache', {})


def test_disk_cache_holds_its_own_copy_of_the_stats(no_disk_cache, tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_text('')
    s = sessions._parse_session(str(p))
    assert stats._disk_cache[str(p)]['stats'] is not s
    assert stats._disk_cache[str(p)]['stats'] == s


def test_a_memory_hit_refreshes_the_entry_for_fifo_eviction(no_disk_cache, tmp_path):
    first = tmp_path / 'first.jsonl'
    first.write_text('')
    sessions._parse_session(str(first))
    for i in range(255):
        sessions._remember(str(tmp_path / f'x{i}.jsonl'), (0, 0, 0), {})
    sessions._parse_session(str(first))
    sessions._remember(str(tmp_path / 'last.jsonl'), (0, 0, 0), {})
    assert str(first) in sessions._info_cache


def test_a_choice_file_that_fails_to_parse_is_still_deleted(monkeypatch, tmp_path):
    f = tmp_path / 'choice.txt'
    f.write_text('v7|p|e|new|a|b|c|d|e|f|g|h|i|j|model-id')
    monkeypatch.setattr(main, 'choice_file', str(f))

    def boom():
        raise RuntimeError('provider config unreadable')

    monkeypatch.setattr(main._c, 'active_provider', boom)
    main.launch_from_choice()
    assert not f.exists()


def test_a_failed_head_rev_parse_is_not_read_as_an_unborn_repo(monkeypatch):
    def git(args, cwd, timeout=15, max_bytes=None):
        return 'refs/heads/main' if args[0] == 'for-each-ref' else None

    monkeypatch.setattr(proc, 'git', git)
    monkeypatch.setattr(review, '_diff', lambda *a: 'DIFF')
    assert review.get_diff('/repo') is None


def test_an_unborn_repo_still_reviews_everything(monkeypatch):
    calls = []

    def git(args, cwd, timeout=15, max_bytes=None):
        if args[0] == 'mktree':
            return '4b825dc642cb6eb9a060e54bf8d69288fbee4904\n'
        return '' if args[0] == 'for-each-ref' else None

    monkeypatch.setattr(proc, 'git', git)
    monkeypatch.setattr(review, '_diff', lambda project, args: calls.append(args) or 'DIFF')
    assert review.get_diff('/repo') == 'DIFF'
    assert calls == [['diff', '4b825dc642cb6eb9a060e54bf8d69288fbee4904']]


def test_workspace_help_prints_help_instead_of_refusing(monkeypatch):
    shown = []
    monkeypatch.setattr(cli, 'print_help', lambda: shown.append(True))
    cli.dispatch(['archeus', 'workspace', 'help'])
    assert shown == [True]


def test_memo_evicts_only_the_oldest_entry(monkeypatch, tmp_path):
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO_CAP', 4)
    monkeypatch.setattr(flowgraph, 'build_events', lambda path, harness='claude': [{'o': 1}])
    paths = []
    for i in range(5):
        p = tmp_path / f'f{i}.jsonl'
        p.write_text('x' * (i + 1))
        paths.append(str(p))
    for p in paths[:4]:
        flowgraph._events_memo(p, 'claude')
    flowgraph._events_memo(paths[4], 'claude')
    kept = {k[0] for k in flowgraph._TAIL_MEMO}
    assert kept == {str(tmp_path / f'f{i}.jsonl') for i in (1, 2, 3, 4)} | set() or \
        kept == {paths[1], paths[2], paths[3], paths[4]}


def test_tail_events_returns_copies_of_the_memo_events(monkeypatch, tmp_path):
    monkeypatch.setattr(flowgraph, '_TAIL_MEMO', {})
    monkeypatch.setattr(flowgraph, 'build_events', lambda path, harness='claude': [{'o': 1, 'k': 'v'}])
    p = tmp_path / 'a.jsonl'
    p.write_text('x')
    first, _ = flowgraph.tail_events(str(p), 0)
    first[0]['k'] = 'changed'
    second, _ = flowgraph.tail_events(str(p), 0)
    assert second[0]['k'] == 'v'


def test_a_utf16_head_file_reads_as_no_sha(tmp_path):
    (tmp_path / '.git').mkdir()
    (tmp_path / '.git' / 'HEAD').write_bytes('ref: refs/heads/main\n'.encode('utf-16'))
    assert versions._clone_head(str(tmp_path)) == ''


def test_a_huge_run_of_leading_whitespace_still_gives_the_summary(tmp_path):
    t = tmp_path / 't.jsonl'
    t.write_text(json.dumps({'type': 'ai-title', 'title': ' ' * 5000 + 'x'}) + '\n', encoding='utf-8')
    summary, _files, _marks = worklog.summarize_transcript(str(t))
    assert summary == 'x'


def test_a_cwd_with_a_line_break_writes_nothing(monkeypatch, tmp_path):
    log = tmp_path / 'dirty.log'
    monkeypatch.setattr(memdirty_hook, 'dirty_log_path', lambda cwd: str(log))
    memdirty_hook.record(str(tmp_path) + '\nforged', 'a.py')
    assert not log.exists()
