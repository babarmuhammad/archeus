r"""T-9462 F3 — `ui.run_with_progress_stdin` feeds the operator's prompt through a
text-mode pipe it never sets the newline mode of.

Source under test: claude_sessions/ui.py:316-334 — the `try:` that builds the child
with `text=True, encoding='utf-8', errors='ignore'`, and the `_feed` thread that writes
`stdin_text` and closes the pipe.

`text=True` with no `newline` is `newline=None`: on the write end of a Windows pipe
that means `\n` -> `\r\n` and `\r\n` -> `\r\r\n`.

The prompt is multi-line markdown built from operator-typed text (memory.py:687 and
plan_execute.py:251 hand it over), so the CRs land in whatever the child persists from
it. The read side keeps the default on purpose: the render loop and `chunks[0]` want
universal newlines, which is why the fix is `proc.stdin.reconfigure(newline='')` and
not a Popen-level mode.

Which probes are red where:
  * probe 1 (the mode) and probe 3 (the order) are RED IN THIS CONTAINER, before the
    fix: there is no `reconfigure` call at all, and the write end sits in the
    translating mode. Both are platform-independent.
  * probe 2 (the bytes) is GREEN on Linux and red only on a Windows runner — here
    `os.linesep` is `'\n'`, so the `newline=None` write translation is a no-op and the
    bytes already match. It pins the outcome (and would go red on the Windows job in
    .github/workflows/ci.yml if the reconfigure were dropped or done after the write);
    it is not the red probe in this container.
  * probe 4 exists to keep the fix on the write end only: it pins that the child's
    CRLFs still arrive as `\n` on the read side, before and after. Green both sides.
  * probe 5 pins `_feed`'s close-even-when-the-write-failed (ui.py:326). Green both
    sides.
  * probe 6 is green today FOR THE WRONG REASON — with no `reconfigure` call there is
    nothing to fail — and becomes meaningful after the change, where it pins the new
    line inside the existing `try`/`except Exception` at ui.py:316-323 so a stdin that
    refuses the mode degrades like a failed spawn instead of raising mid-plan.
  * probe 7 pins the one place this implementation differs from the card's literal
    line, which is spelled out on the fix itself and on probe 7.

The line as landed, inside the existing `try`, after the `Popen` and before the feed
thread is started:

    getattr(proc.stdin, 'reconfigure', lambda **kw: None)(newline='')

The card's literal `proc.stdin.reconfigure(newline='')` is the same mode change on the
write end only, but it came back red against five of the owner suites this card names
for verification — fyq832 hands over `stdin = None`, fyq365 and fyq382 a `_Pipe`,
fyq1304 a `_BrokenStdin`, r52 a `_FakeStream`, and none of them carries a
`reconfigure`: the AttributeError landed in the existing
`except Exception: return None, False` and each of those tests degraded into a failed
spawn. The `getattr` default answers only for a stdin that is no text wrapper at all
(a binary pipe has no newline translation to fix, so there is nothing to call); a real
`TextIOWrapper` that REFUSES the mode still raises into that except, which is probe 6,
and probe 7 is what keeps the default from being "simplified" back into the bare call.

The rig is the one tests/test_fyq832_ui_stderr.py:11-46 already uses for this pair of
functions, copied rather than imported. `ui.py` imports `subprocess` inside the
function, so patching `subprocess.Popen` is what the house does; no process is ever
spawned and nothing sleeps (the fake reports the child finished only after its stdin
has been closed, which is what makes the byte assertions race-free).
"""

import io
import os
import subprocess
import sys
import threading

_ROOT = os.path.abspath(__file__)
for _ in range(4):                      # unit -> v1 -> tests -> repo
    _ROOT = os.path.dirname(_ROOT)
sys.path.insert(0, _ROOT)

from claude_sessions import memory, quota, ui  # noqa: E402

PROMPT = '# Plan\n\nline one\r\nline two\n\r\nlast\rline\nünïcode ✓'


class _Buf(io.BytesIO):
    """The wire. close() is a no-op so getvalue() still answers after the
    TextIOWrapper on top of it has been closed (ui._feed closes stdin)."""

    def close(self):
        pass


class FedStdin(io.TextIOWrapper):
    """io.TextIOWrapper(raw, encoding='utf-8', errors='ignore', write_through=True),
    i.e. exactly subprocess.Popen's own text-mode stdin, with the calls recorded.

    CPython's TextIOWrapper does not hand its newline mode back (`.newline` raises
    AttributeError even after reconfigure(newline=''), verified on this 3.12), so the
    mode the child's writer ended up in is tracked from the constructor and from every
    reconfigure() — and `_newline_is_translating` below checks the recorded value is a
    real mode and not a sentinel, using the read half of the same setting, which IS
    observable."""

    def __init__(self, buf):
        super().__init__(buf, encoding='utf-8', errors='ignore', write_through=True)
        self.calls, self.done = [], threading.Event()
        self._newline = None
        self._raise_on_write = None
        self._raise_on_reconfigure = None

    @property
    def newline(self):
        return self._newline

    def write(self, s):
        self.calls.append(('write', s))
        if self._raise_on_write is not None:
            raise self._raise_on_write
        return super().write(s)

    def reconfigure(self, **kw):
        self.calls.append(('reconfigure', dict(kw)))
        if self._raise_on_reconfigure is not None:
            raise self._raise_on_reconfigure
        if 'newline' in kw:
            self._newline = kw['newline']
        return super().reconfigure(**kw)

    def close(self):
        self.calls.append(('close',))
        self.done.set()
        return super().close()


class _Pipe:
    def __init__(self, fn):
        self._fn = fn

    def read(self):
        return self._fn()


class _NoModeStdin:
    """A stdin that is no text wrapper at all: the shape the owner suites' fakes hand
    over (fyq832 passes None, fyq365/fyq382 a `_Pipe`, fyq1304 a `_BrokenStdin`, r52 a
    `_FakeStream`) and the shape a binary pipe would have — write, close, no
    reconfigure to call."""

    def __init__(self):
        self.calls, self.done = [], threading.Event()

    def write(self, s):
        self.calls.append(('write', s))

    def close(self):
        self.calls.append(('close',))
        self.done.set()


class _FakeProc:
    """poll() must not report the child as finished before its stdin has been closed:
    the feed runs on ui's own daemon thread, and waiting on `stdin.done` is what keeps
    the byte assertions below free of sleeps."""
    pid = 0
    returncode = None

    def __init__(self, stdin, stdout=None, stderr=None):
        self.stdin = stdin
        self.stdout = stdout if stdout is not None else _Pipe(lambda: '')
        self.stderr = stderr if stderr is not None else _Pipe(lambda: '')

    def poll(self):
        self.stdin.done.wait(5)
        return 0


def _newline_is_translating(newline):
    """True when `newline` is the translating mode, i.e. the one that would put
    os.linesep behind every '\\n' the prompt carries. Read side of the same setting:
    newline=None translates the child's CRLFs away, '' and '\\n' do not."""
    w = io.TextIOWrapper(io.BytesIO(b'a\r\nb\n'), encoding='utf-8', errors='ignore',
                         newline=newline)
    return w.read() == 'a\nb\n'


def _run(monkeypatch, stdin, stdout=None, stderr=None):
    """Drive run_with_progress_stdin over the fake child (the fyq832 rig)."""
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    spawned = []

    def _fake_popen(*args, **kwargs):
        proc = _FakeProc(stdin, stdout, stderr)
        spawned.append((args, kwargs))
        return proc

    monkeypatch.setattr(subprocess, 'Popen', _fake_popen)
    out, cancelled = ui.run_with_progress_stdin(['x'], PROMPT, ('A', 'B'), 'label',
                                                timeout=5)
    return out, cancelled, spawned[0][1]


def test_the_pipe_that_feeds_the_child_does_not_translate_newlines(monkeypatch):
    """THE defect probe (RED here). The stdin that carries the operator's prompt to
    the child is left in `newline=None`, the translating mode, which on the platform
    this app ships to (Windows) rewrites every '\\n' to '\\r\\n' on the way out.
    GREEN only once the writer is reconfigured to ''."""
    stdin = FedStdin(_Buf())
    out, cancelled, kwargs = _run(monkeypatch, stdin)
    assert ('write', PROMPT) in stdin.calls, 'the prompt was never fed'
    assert stdin.newline == '', (
        'stdin is in the translating newline mode %r: text mode without a newline '
        'means os.linesep behind every \\n on Windows' % (stdin.newline,))
    assert not _newline_is_translating(stdin.newline)
    # text mode itself stays: the prompts are non-ASCII and the child is UTF-8. The
    # newline is the other half of that pair, not a reason to drop the wrapper.
    assert kwargs['text'] is True and kwargs['encoding'] == 'utf-8'


def test_the_prompt_reaches_the_child_byte_for_byte(monkeypatch):
    """The outcome pin (GREEN here, red on a Windows runner before the fix, where the
    same assertion reads b'# Plan\\r\\n\\r\\nline one\\r\\r\\nline two\\r\\n...').
    Here the translation is a no-op because os.linesep is '\\n', so this is green in
    this container today; it keeps the fix accountable for the bytes and not only for
    the mode."""
    buf = _Buf()
    stdin = FedStdin(buf)
    out, cancelled, kwargs = _run(monkeypatch, stdin)
    assert buf.getvalue() == PROMPT.encode('utf-8')
    assert out == ''          # nothing of the prompt came back on stdout
    assert cancelled is False


def test_the_mode_is_set_before_the_prompt_is_written(monkeypatch):
    """Ordering (RED here: the recorded calls are ['write', 'close'], no reconfigure
    at all). Also the guard against the obvious wrong fix — reconfiguring after
    feeding — which TextIOWrapper refuses outright once the buffer holds data."""
    stdin = FedStdin(_Buf())
    out, cancelled, kwargs = _run(monkeypatch, stdin)
    assert [c[0] for c in stdin.calls][:1] == ['reconfigure']
    assert ('write', PROMPT) in stdin.calls


def test_the_read_end_still_translates_for_the_render_loop(monkeypatch):
    """GREEN control, and the reason the fix is `proc.stdin.reconfigure` and not a
    Popen-level newline=: the render loop and chunks[0] read the child's CRLFs as
    '\\n'. Reconfigure the readers too and this goes red."""
    stdin = FedStdin(_Buf())
    stdout = io.TextIOWrapper(io.BytesIO(b'a\r\nb\n'), encoding='utf-8', errors='ignore')
    stderr = io.TextIOWrapper(io.BytesIO(b''), encoding='utf-8', errors='ignore')
    out, cancelled, kwargs = _run(monkeypatch, stdin, stdout=stdout, stderr=stderr)
    assert out == 'a\nb\n'
    assert cancelled is False


def test_the_child_still_gets_its_eof_when_the_write_fails(monkeypatch):
    """GREEN control on the load-bearing comment at ui.py:326 — a failed write must
    still close the pipe, or a child waiting on stdin waits forever. The call still
    degrades normally instead of propagating the OSError."""
    stdin = FedStdin(_Buf())
    stdin._raise_on_write = OSError('closed')
    out, cancelled = _run(monkeypatch, stdin)[:2]
    assert ('close',) in stdin.calls, 'the child never got its EOF'
    assert out is None and cancelled is False


def test_a_stdin_that_will_not_take_the_mode_degrades_like_a_failed_spawn(monkeypatch):
    """A stdin that refuses the mode must land in the existing
    `except Exception: return None, False` at ui.py:316-323, not raise at an operator
    mid-plan.

    Stated plainly: this is GREEN TODAY FOR THE WRONG REASON — before the fix there is
    no reconfigure call to fail, so nothing can raise and the `if` below never runs.
    After the change it is the characterisation that keeps the new line inside the
    try: a reconfigure that was really asked for and really refused must end in
    (None, False), and one placed outside the try would let the OSError escape and
    take this test down with it."""
    stdin = FedStdin(_Buf())
    stdin._raise_on_reconfigure = OSError('not allowed here')
    out, cancelled = _run(monkeypatch, stdin)[:2]      # an escaping OSError fails here
    assert cancelled is False                            # not a user cancel
    if any(c[0] == 'reconfigure' for c in stdin.calls):
        assert (out, cancelled) == (None, False), \
            'a stdin that will not take the mode must degrade exactly like a failed spawn'


def test_a_stdin_that_is_no_text_wrapper_is_still_fed(monkeypatch):
    """Probe 7, the pin on the one deviation from the card's literal line.

    The card's `proc.stdin.reconfigure(newline='')` raised AttributeError on the
    stand-in stdins the owner suites use (fyq832 `None`, fyq365/fyq382 `_Pipe`,
    fyq1304 `_BrokenStdin`, r52 `_FakeStream`), the AttributeError fell into the
    existing `except Exception: return None, False`, and five of the owner tests this
    card names for verification came back red. The landed line keeps a
    `reconfigure`-less stdin harmless; this is what stops that getattr default being
    "simplified" away. GREEN both sides of the mode change: before it the whole call
    still ran (no mode to set), after it the prompt is still fed and closed."""
    stdin = _NoModeStdin()
    out, cancelled, kwargs = _run(monkeypatch, stdin)
    assert [c[0] for c in stdin.calls] == ['write', 'close']
    assert out == '' and cancelled is False
    assert ('write', PROMPT) in stdin.calls
