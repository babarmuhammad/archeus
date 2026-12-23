"""fyq1729: a failure that said nothing (Qwen T-2842 #5, proposals 943-2 and 943-3)."""
import pytest

from archeus.core.verification import reviewer
from claude_sessions import main, memory, notify, provision


@pytest.mark.parametrize('lists', [{}, {'requirements_met': ['r1']}, {'risks': []}, {'risks': ['slow']}])
def test_a_review_that_sends_work_back_names_what_to_change(lists):
    assert reviewer.check({'verdict': 'changes_requested', 'summary': 's', **lists}) == [
        'a review that asks for changes names none']


@pytest.mark.parametrize('name', ['requirements_missing', 'regressions'])
def test_one_named_problem_is_enough(name):
    assert reviewer.check({'verdict': 'changes_requested', 'summary': 's', name: ['x']}) == []


@pytest.mark.parametrize('ok, code', [(True, 0), (False, 1)])
def test_sync_accounts_exits_with_the_result(monkeypatch, ok, code):
    monkeypatch.setattr(provision, 'diff', lambda: {'clean': False})
    monkeypatch.setattr(provision, 'report', lambda d: [])
    monkeypatch.setattr(provision, 'apply', lambda d, progress: [('a', 'plugin', 'x', True),
                                                                 ('b', 'plugin', 'x', ok)])
    monkeypatch.setattr('sys.stdout.reconfigure', lambda **k: None, raising=False)
    assert provision.main(['--yes']) == code


def test_a_memory_worker_that_fails_at_once_still_notifies(monkeypatch, tmp_path):
    def broken(*a):
        raise RuntimeError('graph is gone')
    monkeypatch.setattr(memory, 'acquire_scan_lock', lambda p: True)
    monkeypatch.setattr(memory, 'clear_scan_lock', lambda p: None)
    monkeypatch.setattr(memory, 'load_memory', broken)
    sent = []
    monkeypatch.setattr(notify, 'send', lambda title, message='': sent.append(title) or True)
    main._bg_scan_cli(str(tmp_path / 'proj'), '')
    assert len(sent) == 1 and 'graph is gone' in sent[0]
