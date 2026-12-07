"""Qwen T-2534 triage (fyq979): red/green pins for the two fixes, strict xfail
pins for the owner items."""

import copy
import importlib.util
import os
from types import SimpleNamespace

import pytest

from archeus.api import auth, routes
from claude_sessions import session_menu
from claude_sessions.session_menu import _delete_session
from claude_sessions import workspace as w

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('check_wheel',
                                              os.path.join(ROOT, 'tools', 'check_wheel.py'))
check_wheel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_wheel)


def test_delete_reports_a_transcript_outside_the_folder_named_like_the_session(tmp_path, monkeypatch):
    outside = tmp_path / 'elsewhere' / 'abc.jsonl'
    outside.parent.mkdir()
    outside.write_text('{}\n', encoding='utf-8')
    folder = tmp_path / 'proj'
    folder.mkdir()
    monkeypatch.setattr(session_menu.store, 'transcript_path', lambda f, sid: str(outside))
    assert _delete_session(str(folder), 'abc') == ['abc.jsonl: transcript still there']


def test_child_env_for_the_install_check_drops_pythonoptimize():
    env = check_wheel.without_node({'PYTHONOPTIMIZE': '1', 'PATH': '', 'KEEP': 'x'})
    assert 'PYTHONOPTIMIZE' not in env
    assert env['KEEP'] == 'x'


class _Req:
    def __init__(self, step_up, fail_revoke):
        self.principal = {'device_id': 'dvc_u', 'paired': True, 'origin': 'paired'}
        self.api = SimpleNamespace(step_up=step_up,
                                   sse=SimpleNamespace(close_device=lambda device: None))
        self.fail_revoke = fail_revoke

    def run(self, fn, args=None, keyed=True):
        if fn is routes.commands.revoke_device and self.fail_revoke:
            raise RuntimeError('writer busy')
        return {'seq': 1}


@pytest.mark.xfail(strict=True, reason='OWNER: a failed revoke escapes _step_up_failed as a 500; '
                   'test_gaps3_api_routes_e pins the raise. Recommend 429 step_up_locked with '
                   'Retry-After, keeping the lockout audit and the retry')
def test_failed_revoke_does_not_escape_the_wrong_pin_handler():
    su = auth.StepUpFailures()
    for _ in range(su.LIMIT):
        su.failed('dvc_u')
    routes._step_up_failed(_Req(su, fail_revoke=True))


@pytest.mark.xfail(strict=True, reason='OWNER: the lockout doubles with no cap (StepUpFailures '
                   'docstring) and 900.0 * 2 ** 1100 raises OverflowError. Recommend capping the '
                   'wait at 24 h')
def test_repeat_lockout_wait_stays_bounded():
    su = auth.StepUpFailures(clock=lambda: 0.0)
    su._repeats['dvc_u'] = 1100
    for _ in range(su.LIMIT):
        su.failed('dvc_u')
    assert su.lock_of('dvc_u')[0] <= 86400


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    state = SimpleNamespace(
        manifest={'operations': {}, 'mcp': {'count': 0, 'servers': []},
                  'baseline': {'head_at_gen': 'old-sha', 'readme_hash': 'old-hash',
                               'sessions_at_gen': 1, 'op': 'memory', 'last_run': 'before'}},
        live={'repo': {'head_sha': ''}, 'file_hashes': {'README.md': {'exists': True, 'sha256': ''}},
              'claude_md_files': [], 'sessions': {'analyzed_count': 3},
              'mcp_ready': False, 'mcp_live': []},
        saved=[])
    monkeypatch.setattr(w, 'load_manifest', lambda *a: copy.deepcopy(state.manifest))
    monkeypatch.setattr(w, '_gather_live', lambda *a: state.live)
    monkeypatch.setattr(w, '_source_inputs', lambda m: {})
    monkeypatch.setattr(w, '_now_iso', lambda: 'now')
    monkeypatch.setattr(w, '_evaluate', lambda m, live: ([], 0, False))
    monkeypatch.setattr(w, 'save_manifest', lambda *a: state.saved.append(copy.deepcopy(a[1])) or True)
    state.run = lambda op='memory': w.update_manifest(str(tmp_path / 'repo'), str(tmp_path / 'p'), op)
    return state


@pytest.mark.xfail(strict=True, reason='OWNER: an unmeasured HEAD keeps the stored baseline '
                   '(test_fyq846 pins it), so a repo whose .git went away stays "repo moved" for '
                   'good. Recommend storing None for "not measured" and "" for "no repo"')
def test_repo_without_git_clears_the_stored_head(refresh):
    refresh.run()
    assert refresh.saved[0]['baseline']['head_at_gen'] == ''
