"""fyq1316: S2 fixes from the Qwen r64 triage (T-2662 F3, T-2671 F1 and F2, T-2663 F1 and F2,
T-2665 F1, T-2673 F1)."""
import hashlib
import importlib.util
import io
import pathlib
import threading
import time

import pytest

from archeus.core.knowledge import ingest
from claude_sessions import config as config_mod
from claude_sessions import gateway
from claude_sessions import gui_api
from claude_sessions import memory
from claude_sessions import notify
from claude_sessions import quota
from claude_sessions import ui
from claude_sessions import versions as v

_CITE = pathlib.Path(__file__).resolve().parents[1] / "tools" / "v2_research" / "cite_check.py"
_spec = importlib.util.spec_from_file_location("cite_check", _CITE)
cite_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cite_check)


# ── T-2662 F3: an oversized SSE line leaves the reply incomplete ──────

def test_an_oversized_sse_line_after_the_finish_chunk_is_a_cut_stream(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64, raising=False)
    fp = io.BytesIO(b'data: {"choices": [{"delta": {"content": "a"}}]}\n'
                    b'data: {"choices": [{"finish_reason": "stop"}]}\n'
                    b'data: ' + b'x' * 200 + b'\n')
    with pytest.raises(ConnectionError):
        list(gateway.iter_sse(fp))


# ── T-2671 F1: a seen warning does not wait for a stuck console print ─

def test_a_seen_warning_does_not_wait_for_the_print_lock(monkeypatch):
    monkeypatch.setattr(gateway, '_warned', {'seen'})
    done = threading.Event()

    def call():
        gateway._warn_once('seen', 'line')
        done.set()

    with gateway._print_lock:
        threading.Thread(target=call, daemon=True).start()
        assert done.wait(2), 'a seen warning waited for the print lock'


# ── T-2671 F2: a failed stdin write is a failed run ───────────────────

class _BrokenStdin:
    def write(self, text):
        raise BrokenPipeError('child is gone')

    def close(self):
        pass


class _DoneProc:
    pid = 1
    returncode = 0

    def __init__(self, stdin):
        self.stdin = stdin
        self.stdout = io.StringIO('')
        self.stderr = io.StringIO('')

    def poll(self):
        return 0


class _InlineThread:
    def __init__(self, target=None, *a, **k):
        self._target = target

    def start(self):
        self._target()

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return False


def test_a_failed_stdin_write_is_reported_as_a_failed_run(monkeypatch, tmp_path):
    failures = []
    monkeypatch.setattr(ui, '_note_failure', lambda *a, **k: failures.append(a))
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr('subprocess.Popen', lambda *a, **k: _DoneProc(_BrokenStdin()))
    monkeypatch.setattr('threading.Thread', _InlineThread)

    out, cancelled = ui.run_with_progress_stdin(
        ['x'], 'prompt', [], 'label', timeout=5, cwd=str(tmp_path))

    assert (out, cancelled) == (None, False)
    assert failures, 'a failed stdin write looked like an empty success'


class _HungThread(_InlineThread):
    def is_alive(self):
        return True


def test_a_failed_stdin_write_still_ends_a_descendant_holding_the_pipes(monkeypatch, tmp_path):
    # Codex delta18 #2: the failure return must not skip terminate_tree
    from claude_sessions import proc as proc_mod
    ended = []
    monkeypatch.setattr(ui, '_note_failure', lambda *a, **k: None)
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr('subprocess.Popen', lambda *a, **k: _DoneProc(_BrokenStdin()))
    monkeypatch.setattr('threading.Thread', _HungThread)
    monkeypatch.setattr(proc_mod, 'terminate_tree', lambda p, pid: ended.append(pid))

    out, cancelled = ui.run_with_progress_stdin(
        ['x'], 'prompt', [], 'label', timeout=5, cwd=str(tmp_path))

    assert (out, cancelled) == (None, False)
    assert ended == [1]


# ── T-2663 F1: a version token glued to letters is not a meeting date ─
# OWNER: Q108(a) (test_fyq1295) lets letters sit before a date, so this stays
# a strict xfail until the owner picks the rule.

class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.fixture
def store(monkeypatch):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: Q108(a) lets letters sit before a date, so release-v2024-01-31.md is dated '
    '2024-01-31 (T-2663 F1). Recommendation: refuse a version token (v + digits) before '
    'the date and keep Q108(a) for other letters.'))
def test_a_version_token_is_not_a_meeting_date(store, tmp_path):
    p = tmp_path / 'release-v2024-01-31.md'
    p.write_text('body\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))


# ── T-2663 F2: the name cut only removes real dates ───────────────────

def test_the_name_cut_keeps_a_date_that_is_not_real(store, tmp_path):
    p = tmp_path / 'Meeting2024-13-45.md'
    p.write_text('body\n', encoding='utf-8')
    got = ingest.read_notes(str(p), allow_undated=True)
    assert got['name'] == 'Meeting2024-13-45'


# ── T-2665 F1: GONE is judged per mention, not on folded flags ────────

def test_gone_needs_one_mention_neither_negated_nor_across():
    quotes = [('make_thing', False, True), ('make_thing', True, False)]
    verdict = cite_check.classify(quotes, 2, 2, ['a = 1', 'b = 2', 'c = 3'])
    assert verdict[0] == 'WEAK', verdict


# ── T-2673 F1: the restart latch releases without a quit ─────────────

@pytest.fixture
def home(monkeypatch, tmp_path):
    monkeypatch.setattr(config_mod, 'config_dir', str(tmp_path / 'home'))
    monkeypatch.setattr(notify, 'job_finished', lambda *a, **k: None)
    monkeypatch.setattr(v, 'self_install_mode', lambda: 'pip')
    monkeypatch.setattr(v, 'self_installed', lambda: '1.6.0')
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', 0.0)
    return tmp_path / 'home'


def _wait(jid):
    for _ in range(1000):
        job = gui_api._job(jid)
        if job['status'] not in ('running', 'awaiting'):
            return job
        time.sleep(0.01)
    raise AssertionError('the archeus_update job did not finish')


def test_a_successful_restart_hold_expires_after_about_a_minute(home, monkeypatch):
    monkeypatch.setattr(v, 'update_self', lambda restart=False, defer=False: (True, 'restarting'))
    jid = gui_api.api_job_start({}, {'kind': 'archeus_update', 'restart': True})['job']
    assert _wait(jid)['status'] == 'done'
    assert 50 < gui_api._RESTART_PENDING - time.monotonic() <= 61


def test_a_job_is_accepted_once_the_restart_hold_has_passed(home, monkeypatch):
    monkeypatch.setattr(gui_api, '_RESTART_PENDING', time.monotonic() - 1)
    later = gui_api.start_job('later job', lambda: None)
    assert _wait(later)['status'] == 'done'
