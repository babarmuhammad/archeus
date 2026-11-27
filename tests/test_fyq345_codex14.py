"""Codex delta14 findings: waiter threads bounded, review diff failure not read as empty,
git rename/copy/type-change statuses counted."""

import socket
import threading

import claude_sessions.proc as proc
import claude_sessions.review as review
from archeus.core.execution import origin
from claude_sessions import gui


def test_connections_past_the_waiter_queue_are_dropped_without_a_thread():
    srv = gui.make_server(0)
    try:
        for _ in range(gui.MAX_CONNECTIONS):
            assert srv._slots.acquire(blocking=False)
        for _ in range(gui.MAX_WAITERS):
            assert srv._waiters.acquire(blocking=False)
        before = threading.active_count()
        a, b = socket.socketpair()
        try:
            srv.process_request(a, ('127.0.0.1', 1))
            assert threading.active_count() == before
            assert a.fileno() == -1
        finally:
            a.close()
            b.close()
    finally:
        srv.server_close()


def test_a_failed_head_diff_is_not_replaced_by_the_unstaged_diff(monkeypatch, tmp_path):
    calls = []

    def git(args, cwd, timeout=15, max_bytes=None):
        calls.append(args)
        return 'abc' if args[0] == 'rev-parse' else None

    monkeypatch.setattr(proc, 'git', git)
    assert review.get_diff(str(tmp_path)) is None
    assert ['diff'] not in calls


def test_with_no_commit_the_unstaged_diff_is_used(monkeypatch, tmp_path):
    def git(args, cwd, timeout=15, max_bytes=None):
        if args[0] == 'rev-parse':
            return None
        return '' if args[0] == 'for-each-ref' else 'diff text'

    monkeypatch.setattr(proc, 'git', git)
    assert review.get_diff(str(tmp_path)) == 'diff text'


def test_classify_counts_rename_copy_and_type_change_and_skips_blank_lines():
    got = origin.classify(['R a', 'C b', 'T c', '', '? d', 'A e', 'D f'], 10)
    assert got['origin'] == {'repo': 8, 'agent_added': 3, 'agent_modified': 1,
                             'agent_deleted': 1}
