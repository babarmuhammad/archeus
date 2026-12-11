"""fyq1416 (P24 fix, triage-qwen-r68-1413 rows T-2711 and T-2713 on mcp.py, gateway.py, ui.py).
Fakes only: no real process, no network, no real Claude. OWNER rows are strict xfail pins."""
import io
import threading

import pytest

from claude_sessions import gateway, mcp, memory, proc as proc_mod, quota, ui

BREAKS = [' ', ' ', '\u0085', '\x0b', '\x0c', '\x1c']
INVISIBLES = ['﻿', '​', '⁠', '‎', '‏', '­']

CHUNK = b'data: {"choices": [{"delta": {"content": "a"}}]}\n'
FINISH = b'data: {"choices": [{"finish_reason": "stop"}]}\n'
BIG = b'data: ' + b'x' * 200 + b'\n'


# ── T-2713 F1: a line break the splitter does not cut on hides a secret label ──

@pytest.mark.parametrize('sep', BREAKS)
def test_secret_label_after_a_break_on_an_unarmed_line_is_masked(sep):
    out = mcp.mask_detail(f'Scope: local{sep}Environment: API_TOKEN=zzbrk1\n')
    assert 'zzbrk1' not in out


@pytest.mark.parametrize('sep', BREAKS)
def test_secret_label_after_a_break_on_a_block_depth_line_arms_the_block(sep):
    out = mcp.mask_detail(f'  Status: ok{sep}Environment: API_TOKEN=zzbrk2\n    OTHER=zzbrk3\n')
    assert 'zzbrk2' not in out and 'zzbrk3' not in out


@pytest.mark.parametrize('sep', BREAKS)
def test_secret_label_with_its_value_on_the_next_line_arms_the_block(sep):
    out = mcp.mask_detail(f'Scope: local{sep}Environment:\n    TOKEN=zzbrk4\n')
    assert 'zzbrk4' not in out


def test_value_after_a_break_inside_an_armed_block_stays_masked():
    out = mcp.mask_detail('  Environment:\n    API_BASE=zzplain8\n  Status: ok   TOKEN=zzbrk5\n')
    assert 'zzbrk5' not in out


# ── T-2711 F7 / T-2713 F5: invisible characters on either side of the indent ──

@pytest.mark.parametrize('prefix', INVISIBLES)
def test_invisible_after_indent_still_arms_the_block(prefix):
    out = mcp.mask_detail(f'Scope: local\n  {prefix}Environment:\n    TOKEN=zzbom11\n')
    assert 'zzbom11' not in out


@pytest.mark.parametrize('prefix', INVISIBLES)
def test_invisible_after_indent_still_masks_an_inline_value(prefix):
    out = mcp.mask_detail(f'Scope: local\n  {prefix}Environment: API_TOKEN=zzbom12\n')
    assert 'zzbom12' not in out


def test_invisible_between_two_indents_keeps_the_depth():
    out = mcp.mask_detail('  ﻿  Environment:\n    TOKEN=zzbom13\n')
    assert 'zzbom13' not in out


# ── T-2711 F5: a same-depth field label does not unmask a later indented value ──

def test_same_depth_label_does_not_unmask_an_indented_value_after_it():
    out = mcp.mask_detail('  Environment:\n    TOKEN=zzlab5\n  Status: ok\n    SECRET=zzsec5\n')
    assert 'zzlab5' not in out and 'zzsec5' not in out
    assert '  Status: ok' in out.splitlines()


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a field label at the block depth still prints its own text verbatim, so a '
    'crafted "  Status: <secret>" line is shown in clear. Pinned by tests/test_fyq1250_mask_detail_indent.py '
    'and tests/test_fyq1314_mask_detail_inline.py (Status: ok must print). Recommendation: '
    'mask a same-depth label line whose value is not one of a short known set.'))
def test_owner_label_line_value_at_block_depth_is_masked():
    out = mcp.mask_detail('  Environment:\n    TOKEN=zzlab6\n  Status: zzcred6\n')
    assert 'zzcred6' not in out


# ── T-2711 F1: an oversized frame after the finish chunk does not fail a [DONE] reply ──

@pytest.mark.xfail(strict=True, reason=(
    'coordinator deferral (fyq1481 T-2726 F1): a dropped frame after the finish chunk now fails the [DONE] '
    'exit as the EOF exit does. This pin asserts the opposite; no owner answer covers it.'))
def test_oversized_frame_after_the_finish_chunk_does_not_fail_a_done_reply(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = CHUNK + FINISH + BIG + b'data: [DONE]\n'
    assert len(list(gateway.iter_sse(io.BytesIO(body)))) == 2


def test_oversized_frame_before_the_finish_chunk_still_fails_at_done(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = CHUNK + BIG + FINISH + b'data: [DONE]\n'
    with pytest.raises(ConnectionError, match='lost a frame'):
        list(gateway.iter_sse(io.BytesIO(body)))


# ── T-2711 F2: an oversized data frame with a leading no-break space counts as a data frame ──

def test_oversized_data_frame_with_a_leading_no_break_space_counts_as_lost(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = CHUNK + b'\xc2\xa0' + BIG + b'data: [DONE]\n'
    with pytest.raises(ConnectionError, match='lost a frame'):
        list(gateway.iter_sse(io.BytesIO(body)))


# ── T-2711 F3: an oversized non-JSON data frame is not a lost chunk (OWNER) ──

@pytest.mark.xfail(strict=True, reason=(
    'OWNER: an oversized data frame whose payload is not JSON still fails a [DONE] reply. '
    'Pinned by tests/test_fyq1376_runner_mcp_gateway.py::test_fyq1376_3_lost_frame_before_done_raises. '
    'Recommendation: count an oversized data frame as lost only when its payload starts with "{".'))
def test_owner_oversized_non_json_data_frame_is_not_a_lost_chunk(monkeypatch):
    monkeypatch.setattr(gateway, 'SSE_MAX_LINE', 64)
    body = CHUNK + BIG + b'data: [DONE]\n'
    assert len(list(gateway.iter_sse(io.BytesIO(body)))) == 1


# ── T-2711 F9: a run whose pipe a descendant still holds says so in its failure ──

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
    build.gate = gate
    build.killed = killed
    return build


@pytest.fixture
def latch(monkeypatch):
    calls = []
    monkeypatch.setattr(ui, '_note_failure',
                        lambda args, env, code, errs, chunks=(): calls.append(
                            {'code': code, 'errs': list(errs), 'chunks': list(chunks)}))
    return calls


def test_output_still_open_after_the_kill_is_marked_in_the_failure(rig, latch):
    never = threading.Event()
    rig(_Child(1, out_read=lambda: (never.wait(12), '')[1], err_read=lambda: 'exit one'))
    try:
        assert ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=30) == (None, False)
    finally:
        never.set()
    joined = ''.join(''.join(c['errs']) for c in latch)
    assert 'exit one' in joined
    assert 'still open after the kill' in joined


# ── T-2711 F8: a feed error caused by our own kill is not a failure (OWNER) ──

@pytest.mark.xfail(strict=True, reason=(
    'OWNER: a stdin write broken by our own kill is latched as a failure for a child that exited 0. '
    'Pinned by tests/test_fyq1366_s3_s4_ui.py::test_fyq1366_3_a_feeder_blocked_by_a_descendant_counts_as_hung '
    'and tests/test_fyq1376_runner_mcp_gateway.py::test_fyq1376_2_feeder_broken_by_the_kill_is_latched. '
    'Recommendation: ignore a feed error raised after the kill started, keep one raised before it.'))
def test_owner_feed_error_from_our_own_kill_is_not_latched(rig, latch):
    def write(text):
        rig.gate.wait(10)
        raise BrokenPipeError('written after the kill')
    rig(_Child(0, out_read=lambda: 'ok', write=write))
    ui.run_with_progress_stdin(['x'], 'prompt', [], 'label', timeout=5)
    assert not any('BrokenPipeError' in e for c in latch for e in c['errs'])
