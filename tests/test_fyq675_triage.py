import logging
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq675-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'cc')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from archeus.core.domain.actions import Action  # noqa: E402
from archeus.core.policy import rules  # noqa: E402
from archeus.infra import paths  # noqa: E402


@pytest.mark.parametrize('spelling, clean', [
    ('.//x', 'x'),
    ('././/x', 'x'),
    ('.///a//b', 'a/b'),
])
def test_clean_strips_leading_dot_after_collapsing_separators(spelling, clean):
    assert rules._clean(spelling) == clean


def test_a_deny_is_hit_by_a_dot_double_slash_spelling():
    rule = {'decision': 'DENY', 'match': {'path_glob': ['x']}}
    act = Action(action_class='exec', target='cat', paths=('.//x',))
    assert rules.matches(rule, act)


def test_sentinel_with_embedded_nul_fails_closed():
    assert paths.sentinel_present('bad\x00name') is True


def test_sentinel_unreadable_warning_reaches_core_logger(monkeypatch, caplog):
    def denied(path):
        raise PermissionError(13, 'denied', path)
    monkeypatch.setattr(paths.os, 'lstat', denied)
    monkeypatch.setattr(paths.os.path, 'lexists', lambda p: False)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        assert paths.sentinel_present(os.path.join(_HOME, 'STOP')) is True
    assert any('unreadable' in r.getMessage() for r in caplog.records
               if r.name == 'archeus.core')


def test_cancel_of_a_reaped_job_still_kills_its_leftover_proc(monkeypatch):
    from claude_sessions import gui_api
    job = gui_api.new_job('probe')
    job['status'] = 'error'
    leftover = object()
    job.setdefault('procs', []).append(leftover)
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    killed = []
    monkeypatch.setattr(gui_api._proc, 'kill_tree', lambda p: killed.append(p))
    assert gui_api.job_cancel(job['id']) is False
    assert killed == [leftover]
    assert job['status'] == 'error'
