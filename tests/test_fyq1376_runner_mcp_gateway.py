"""fyq1376 (P24 fix, triage-qwen-r67 S2 rows T-2704 F1, T-2705 F1 and F3, T-2706 F1, F2, F6).
Fakes only: no real process, no network, no real Claude."""
import io
import threading

import pytest

from claude_sessions import gateway, mcp, memory, proc as proc_mod, quota, ui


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
    """The child exits at once; a descendant holds the pipes until terminate_tree releases them."""
    gate = threading.Event()

    def build(child):
        def terminate_tree(p, pid, budget=None):
            gate.set()
        monkeypatch.setattr('subprocess.Popen', lambda *a, **k: child)
        monkeypatch.setattr(proc_mod, 'terminate_tree', terminate_tree)
        monkeypatch.setattr(quota, 'preflight', lambda args, env=None: (env, None))
        monkeypatch.setattr(ui, 'poll_event', lambda: None)
        monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
        monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
        monkeypatch.setattr(ui, 'flush_input', lambda: None)
    build.gate = gate
    return build


@pytest.fixture
def latch(monkeypatch):
    calls = []
    monkeypatch.setattr(ui, '_note_failure',
                        lambda args, env, code, errs, chunks=(): calls.append(
                            {'code': code, 'errs': list(errs), 'chunks': list(chunks)}))
    return calls


# T-2706 F1/F6: a run whose pipe is held by a descendant latches what the child wrote
def test_fyq1376_1_hung_sync_run_latches_its_stdout(rig, latch):
    rig(_Child(1, out_read=lambda: (rig.gate.wait(10), 'LIMIT-MARK')[1],
               err_read=lambda: 'exit one'))
    assert ui.run_with_progress(['x'], [], 'label', timeout=5) == (None, False)
    assert latch and 'LIMIT-MARK' in ''.join(latch[0]['chunks'])


# T-2706 F2: a stdin write that only breaks because the kill closed the pipe is latched by type
def test_fyq1376_2_feeder_broken_by_the_kill_is_latched(rig, latch):
    def write(text):
        rig.gate.wait(10)
        raise BrokenPipeError('written after the kill')
    rig(_Child(0, out_read=lambda: 'ok', write=write))
    assert ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=5) == (None, False)
    assert latch and 'BrokenPipeError' in ''.join(''.join(c['errs']) for c in latch)


# T-2704 F1: a dropped data frame followed by [DONE] is not a complete reply
def test_fyq1376_3_lost_frame_before_done_raises(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = (b'data: {"choices": [{"delta": {"content": "a"}}]}\n'
            b'data: ' + b'x' * 200 + b'\n'
            b'data: [DONE]\n')
    with pytest.raises(ConnectionError, match='lost a frame'):
        list(gateway.iter_sse(io.BytesIO(body)))


# T-2705 F1: a column-0 field label inside an indented armed block does not end the masking
def test_fyq1376_4_column_zero_label_does_not_unmask_later_values():
    out = mcp.mask_detail('  Environment:\n    TOKEN=zzlab1\nStatus: ok\n    SECRET=zzsec1\n')
    assert 'zzlab1' not in out
    assert 'zzsec1' not in out


# T-2705 F3: only the first KEY of an inline Environment line is echoed
def test_fyq1376_5_only_the_first_inline_key_is_echoed():
    out = mcp.mask_detail('Environment: TOKEN=zzv1 ABC123=zzv2\nStatus: ok\n')
    assert 'zzv1' not in out and 'zzv2' not in out
    assert 'ABC123' not in out
    assert 'Environment: TOKEN=[redacted]' in out.splitlines()
