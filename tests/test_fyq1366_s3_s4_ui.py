"""fyq1366: S3/S4 fixes on the TUI progress runners (triage-qwen-r65 F3, F5, F9;
triage-qwen-r66 F1, F2, F6, F9). Fakes only: no real process is started."""
import threading

import pytest

from claude_sessions import memory, proc as proc_mod, quota, ui


class _Stream:
    def __init__(self, read_fn):
        self._read = read_fn

    def read(self):
        return self._read()


class _Stdin:
    def __init__(self, write_fn):
        self._write = write_fn

    def write(self, text):
        self._write(text)

    def close(self):
        pass


class _Child:
    pid = 7

    def __init__(self, returncode, out_read=lambda: '', err_read=lambda: '',
                 write=lambda text: None):
        self.returncode = returncode
        self.stdout = _Stream(out_read)
        self.stderr = _Stream(err_read)
        self.stdin = _Stdin(write)

    def poll(self):
        return self.returncode


@pytest.fixture
def rig(monkeypatch):
    """Child exits at once; terminate_tree records the kill and releases any blocked reader."""
    gate = threading.Event()
    killed = []

    def build(child):
        def terminate_tree(p, pid, budget=None):
            killed.append(pid)
            gate.set()
        monkeypatch.setattr('subprocess.Popen', lambda *a, **k: child)
        monkeypatch.setattr(proc_mod, 'terminate_tree', terminate_tree)
        monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
        monkeypatch.setattr(ui, 'poll_event', lambda: None)
        monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
        monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
        monkeypatch.setattr(ui, 'flush_input', lambda: None)
        return killed
    build.gate = gate
    return build


@pytest.fixture
def latch(monkeypatch):
    """Spy on the note written for a failed run (ui._note_failure)."""
    calls = []
    monkeypatch.setattr(ui, '_note_failure',
                        lambda args, env, code, errs, chunks=(): calls.append(
                            {'code': code, 'errs': list(errs), 'chunks': list(chunks)}))
    return calls


def _stdin_run():
    return ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=5)


# (1) r66 F1 as amended by fyq1376 (T-2706 F1): output the pipe delivers once the kill releases
# it is latched, because a hung run's output only arrives then (the readers append at EOF)
def test_fyq1366_1_output_released_by_the_kill_is_latched(monkeypatch, rig):
    seen = []
    monkeypatch.setattr(quota, 'note_failure', lambda args, env, text: seen.append(text))
    child = _Child(1, out_read=lambda: (rig.gate.wait(10), 'AFTER-KILL-MARK')[1],
                   err_read=lambda: 'exit one')
    killed = rig(child)
    assert _stdin_run() == (None, False)
    assert killed == [7]
    assert seen and any('AFTER-KILL-MARK' in t for t in seen)


# (2) r66 F2: the sync runner ends a hung tree before it reports a failed run
def test_fyq1366_2_failed_sync_run_ends_the_tree_before_it_reports(monkeypatch, rig):
    child = _Child(1, out_read=lambda: (rig.gate.wait(10), 'x')[1])
    killed = rig(child)
    reported_with = []
    monkeypatch.setattr(ui, '_note_failure',
                        lambda *a, **k: reported_with.append(len(killed)))
    assert ui.run_with_progress(['x'], [], 'label', timeout=5) == (None, False)
    assert reported_with == [1]


# (3) r66 F6 + r65 F5: a feeder still blocked on stdin counts as hung and is joined after the kill
def test_fyq1366_3_a_feeder_blocked_by_a_descendant_counts_as_hung(rig, latch):
    def write(text):
        rig.gate.wait(10)
        raise BrokenPipeError('written after the kill')
    child = _Child(0, out_read=lambda: 'ok', write=write)
    killed = rig(child)
    assert _stdin_run() == (None, False)
    assert killed == [7]
    # fyq1376 (T-2706 F2): the feeder error is latched by type name, never by its text
    joined = ''.join(''.join(c['errs']) for c in latch)
    assert 'BrokenPipeError' in joined
    assert 'written after the kill' not in joined


# (4) r65 F9: a stdin write error reaches the latch as its type name, never its text
def test_fyq1366_4_stdin_write_error_text_is_not_reported(rig, latch):
    def write(text):
        raise ValueError('leaked-body-SENTINEL')
    rig(_Child(1, write=write))
    assert _stdin_run() == (None, False)
    joined = ''.join(''.join(c['errs']) for c in latch)
    assert 'SENTINEL' not in joined
    assert 'ValueError' in joined


# (5) r65 F3: raw CLI stderr is redacted before last_call_error, the quota note and the event
def test_fyq1366_5_raw_cli_stderr_is_redacted_before_it_is_stored(monkeypatch, rig):
    from claude_sessions import events
    seen, recorded = [], []
    monkeypatch.setattr(quota, 'note_failure', lambda args, env, text: seen.append(text))
    monkeypatch.setattr(events, 'record', lambda *a, **k: recorded.append((a, k)))
    monkeypatch.setattr(memory, 'last_call_error', '', raising=False)
    rig(_Child(1, err_read=lambda: 'Error: token=abc123SENTINEL bad'))
    assert _stdin_run() == (None, False)
    assert 'abc123SENTINEL' not in memory.last_call_error
    assert not any('abc123SENTINEL' in t for t in seen)
    assert not any('abc123SENTINEL' in repr(r) for r in recorded)
    assert 'claude exited 1' in memory.last_call_error


# (6) r66 F9: keys typed during the post-loop joins are flushed too
@pytest.mark.parametrize('call', [
    lambda: ui.run_with_progress(['x'], [], 'label', timeout=5),
    lambda: _stdin_run(),
])
def test_fyq1366_6_input_is_flushed_after_the_post_loop_joins(monkeypatch, rig, call):
    flushes = []
    rig(_Child(0, out_read=lambda: 'ok'))
    monkeypatch.setattr(ui, 'flush_input', lambda: flushes.append(1))
    assert call() == ('ok', False)
    assert len(flushes) == 2
