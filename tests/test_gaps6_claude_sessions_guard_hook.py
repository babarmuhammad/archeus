"""T-1296: the highest-risk uncovered branches of the PreToolUse guard.

Source slice under test: ``claude_sessions/guard_hook.py`` lines **28-58** inclusive
(the body of ``main()``), at the MXC integration tip 6bbd3b44. Everything outside the
slice (module docstring, imports, the :17-25 stream reconfigure, the :60-64
``if __name__ == '__main__'`` wrapper) is read-only context and is owned by other
cards; the wrapper is only used here as the documented sink for an exception that
``main()`` itself lets escape.

These are CANDIDATE branches read out of the source, not measured coverage: no coverage
tool was run in this container, and "no test asserts X" is a reading of the suite, not a
measurement. Ranked denial/fail-closed first, then boundaries, then error paths. Each
entry names the closest existing test and why that assertion misses the case:

 1. :53-57  explanation ``stderr.write`` raising ``UnicodeEncodeError`` must still return
            the block (2). Closest: ``tests/test_hook_encoding.py:88``
            ``test_a_block_still_blocks_when_its_message_is_non_ascii`` - a healthy
            subprocess pipe; that file's own docstring records that a real stderr uses
            ``errors='backslashreplace'`` and therefore *cannot* raise, so the except at
            :55-56 has never been exercised anywhere.  -> test_01_...
 2. :53-57  the same write raising ``BrokenPipeError`` (closed pipe) stays 2 with exactly
            one attempted write and nothing on stdout. Closest:
            ``tests/v1/unit/test_gaps27_cs_context_inject_models_b.py:91``
            ``test_block_exits_two_and_writes_only_the_message_to_stderr`` - healthy
            write, so a regression that moves the write out of the try, or retries it
            after the pipe died, is invisible there.  -> test_02_...
 3. :45-49  the INVALID-PATTERN explanation write at :47-48 is the one stream write in
            ``main()`` that is NOT inside a try: if it raises, the exception escapes
            ``main()`` and the wrapper at :60-64 converts a BLOCK into exit 0, i.e. the
            exact fail-open the module docstring promises against. Closest:
            ``tests/test_r52_hunt_a.py:49`` ``test_invalid_guard_regex_fails_closed`` -
            asserts only ``main() == 2`` with a healthy stderr. The card's fail-open
            premise (invalid pattern -> silent allow) is contradicted by the source
            design and is NOT kept as a test; the real defect is fixed and pinned by
            test_03_invalid_pattern_block_survives_a_failing_explanation_write.
             -> test_03_invalid_pattern_block_survives_a_failing_explanation_write
 4. :45-49  with a healthy stderr an invalid pattern blocks (2), names the pattern and
            the rule once, writes nothing to stdout, and reaches the matcher exactly
            once with the pattern verbatim. Closest: ``tests/test_r52_hunt_a.py:49`` -
            return code only: an empty stderr, a duplicated write or a mangled pattern
            all pass there.  -> test_04_...
 5. :42     only the SELECTED field is handed to the matcher; hostile text in other
            fields, in the payload root, or in a different tool_input key stays inert,
            and nothing shell- or process-related is touched at all. Closest:
            ``tests/v1/unit/test_gaps27_cs_guard_hooks_b.py:85`` ``_block`` - always
            builds ``{'tool_input': {'command': ...}}`` with the dangerous text in the
            selected field, so "the guard reads the wrong thing" cannot be seen.
             -> test_05_...
 6. :42/:44 the pattern and the value reach the REAL ``re.search`` unchanged: no quoting,
            stripping, case folding or shell layer in between, and a supplied inline flag
            (``(?s)``) really does carry ``.`` across a newline where it does not without
            it. Closest: ``tests/v1/unit/test_gaps27_cs_guard_deny_a.py:79``
            ``LITERAL_CASES`` (test at :97) - behaviour-only, all values unanchored and whitespace-free,
            so ``val.strip()``/``pattern`` surgery before the search would pass there.
             -> test_06_...
 7. :29-32  too few argv returns 0 without touching stdin at all, and the optional
            message default is used exactly (and NOT substituted for an empty one).
            Closest: ``tests/v1/unit/test_gaps27_cs_guard_deny_a.py:47`` ``block`` -
            always passes 3 or 4 argv, so the early return and the default string are
            unpinned.  -> test_07_... (two tests)
 8. :42/:50 falsy or missing input shapes (no tool_input, ``None``/``0``/``''`` tool_input,
            missing field, empty value, JSON null value) all allow with nothing written to
            either stream, and the empty string is what is handed to the matcher.
            Closest: ``tests/v1/unit/test_gaps27_cs_guard_deny_a.py:68``
            ``test_non_object_payload_allows`` - top level only; every case there still
            carries a real ``tool_input.command``.  -> test_08_...
 9. :36-39  the two stdin branches and their order: a failing pipe read allows (0) without
            reaching the matcher, and the raw-bytes branch (``sys.stdin.buffer``) is the
            one taken for a pipe, feeding ``json.loads`` before the search and stripping
            the BOM by ``utf-8-sig`` decode so a BOM still blocks. Closest:
            ``tests/v1/unit/test_gaps27_cs_guard_deny_a.py:58``
            ``test_empty_or_non_json_stdin_allows_without_searching`` (malformed JSON is
            therefore covered and NOT re-probed here) plus
            ``tests/test_r52_hunt_a.py:49`` which never inspects read/parse/search order.
             -> test_09_... (two tests)
10. :42 + :60-64 a malformed ``tool_input`` (list, list of items, number, bare string, ``true``) makes
            ``main()`` itself raise ``AttributeError`` - the dangerous text never reaches
            the matcher - and the wrapper turns that crash into exit 0, so the shape of a
            payload bypasses a deny rule silently. Same contract for a non-``re.error``
            failure out of the matcher. Closest:
            ``tests/v1/unit/test_gaps27_cs_context_inject_models_b.py:86``
            ``test_bad_stdin_exits_zero_with_no_output`` - asserts only the exit code, so
            it cannot tell a deliberate allow from a swallowed crash, and never shows that
            the matcher was skipped.  -> test_10_... (two tests)

Deliberately NOT re-probed (already pinned elsewhere): malformed/empty JSON
(``test_gaps27_cs_guard_deny_a.py:58``), non-object top level (:68), BOM and locale decode
(:107, :112), non-string command ``str()`` (:73), the literal-regex matrix (:79/:97).

Seams, all in process: ``guard_hook.sys``, ``guard_hook.re`` and ``guard_hook.json`` are
replaced per test (never the real ``re``/``json`` modules), stdin is a recording seam with
and without ``.buffer``, stderr can be made to raise. The wrapper is exercised by
``exec``-ing the module source with a fake ``__import__`` seam, never by subprocess or by
runpy over real streams. No process, socket, file, credential or environment value is
read; no Windows-native call is involved, so nothing here is skipped and nothing is
xfail-free. Dangerous strings are assembled from
fragments and are only ever text handed to the matcher.
"""

import builtins
import io
import json
import os
import re
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from claude_sessions import guard_hook

SRC_TEXT = open(guard_hook.__file__, encoding='utf-8').read()

#: the module's own default, spelled out rather than imported
DEFAULT_MESSAGE = 'archeus: blocked by archeus\n'

#: inert fragments, joined only to be handed to a regex matcher as text
DANGER = 'rm' + ' -rf /'
SAFE = 'echo hello'


class FakeStream(io.StringIO):
    """stdout/stderr seam. Records the reconfigure calls the module makes at
    :21-25 (outside this slice) so no test here depends on them."""

    def __init__(self):
        super().__init__()
        self.reconfigures = []

    def reconfigure(self, **kwargs):
        self.reconfigures.append(kwargs)


class StdinSeam:
    """A pipe-shaped stdin that records every access.

    Built with ``text=`` it has no ``.buffer`` (the str branch of :36); built with
    ``raw=`` it has one (the raw-bytes branch). ``fail`` makes the read raise, which
    is how :38-39 is reached with something other than bad JSON.
    """

    def __init__(self, raw=None, text=None, fail=None, journal=None):
        self.raw = raw
        self.text = text
        self.fail = fail
        self.journal = journal if journal is not None else []
        self.reads = []

    @property
    def buffer(self):
        if self.text is not None:
            raise AttributeError('text-only stdin has no buffer')
        outer = self

        class _Reader:
            def read(self):
                outer.journal.append('stdin.buffer.read')
                outer.reads.append('buffer')
                if outer.fail:
                    raise outer.fail
                return outer.raw

        return _Reader()

    def read(self):
        self.journal.append('stdin.read')
        self.reads.append('text')
        if self.fail:
            raise self.fail
        if self.text is not None:
            return self.text
        return self.raw.decode('utf-8')


class ReSeam:
    """Stands in for the ``re`` module inside guard_hook only (the real ``re``
    module is never patched). Records the arguments verbatim, delegates to the
    real engine, and can raise whatever the card needs."""

    error = re.error

    def __init__(self, journal=None, raise_from_search=None):
        self.journal = journal if journal is not None else []
        self.raise_from_search = raise_from_search
        self.calls = []

    def search(self, pattern, value, flags=0):
        self.calls.append((pattern, value, flags))
        self.journal.append(('re.search', pattern, value, flags))
        if self.raise_from_search is not None:
            raise self.raise_from_search
        return re.search(pattern, value, flags)


class JsonSeam:
    """Stands in for the ``json`` module inside guard_hook only. Records what
    ``loads`` was handed, and refuses ``load``: the guard must read stdin itself."""

    def __init__(self, journal=None, raise_from_loads=None):
        self.journal = journal if journal is not None else []
        self.raise_from_loads = raise_from_loads
        self.calls = []

    def loads(self, raw):
        self.calls.append(raw)
        self.journal.append(('json.loads', raw))
        if self.raise_from_loads is not None:
            raise self.raise_from_loads
        return json.loads(raw)

    def load(self, fp, *args, **kwargs):
        raise AssertionError('the guard reads stdin itself, never json.load')


class GuardHarness:
    """Everything ``main()`` can see, replaced with something that records."""

    def __init__(self, monkeypatch):
        self.monkeypatch = monkeypatch
        self.journal = []
        self.stdout = FakeStream()
        self.stderr = FakeStream()
        self.streams = SimpleNamespace(argv=['guard_hook.py', 'command', DANGER],
                                       stdin=StdinSeam(text='{}', journal=self.journal),
                                       stdout=self.stdout,
                                       stderr=self.stderr)
        monkeypatch.setattr(guard_hook, 'sys', self.streams)
        self.re = None
        self.json = None

    # ── inputs ───────────────────────────────────────────────────────────────
    def set_argv(self, *argv):
        self.streams.argv = list(argv)

    def feed(self, data):
        """str branch of :36 (no .buffer)."""
        self.streams.stdin = StdinSeam(text=json.dumps(data), journal=self.journal)

    def feed_text(self, text):
        self.streams.stdin = StdinSeam(text=text, journal=self.journal)

    def feed_raw(self, raw):
        """raw-bytes branch of :36 (has .buffer)."""
        self.streams.stdin = StdinSeam(raw=raw, journal=self.journal)

    def feed_failing_read(self, exc, raw=None, text=None):
        self.streams.stdin = StdinSeam(raw=raw, text=text, fail=exc, journal=self.journal)

    # ── seams ────────────────────────────────────────────────────────────────
    def use_re(self, raise_from_search=None):
        self.re = ReSeam(journal=self.journal, raise_from_search=raise_from_search)
        self.monkeypatch.setattr(guard_hook, 're', self.re)
        return self.re

    def use_json(self, raise_from_loads=None):
        self.json = JsonSeam(journal=self.journal, raise_from_loads=raise_from_loads)
        self.monkeypatch.setattr(guard_hook, 'json', self.json)
        return self.json

    def stderr_raises(self, exc):
        """stderr whose write fails, keeping the call list (and nothing else)."""
        write = Mock(name='write', side_effect=exc)
        self.streams.stderr = SimpleNamespace(write=write)
        return write

    # ── observations ─────────────────────────────────────────────────────────
    def run(self):
        return guard_hook.main()

    def out(self):
        stream = self.streams.stdout
        return stream.getvalue() if hasattr(stream, 'getvalue') else ''

    def err(self):
        stream = self.streams.stderr
        return stream.getvalue() if hasattr(stream, 'getvalue') else ''

    def assert_silent(self):
        assert self.out() == ''
        assert self.err() == ''


@pytest.fixture
def guard(monkeypatch):
    return GuardHarness(monkeypatch)


@pytest.fixture
def privileged_calls(monkeypatch):
    """Anything that could execute, spawn or open a channel is refused and recorded.
    The guard's whole job is one regex and two writes; a call here is a bug."""
    calls_made = []

    def refuse(name):
        def _f(*args, **kwargs):
            calls_made.append((name, args, kwargs))
            raise AssertionError('the guard must never touch %s' % name)
        return _f

    targets = [(os, 'system'), (os, 'popen'), (os, 'startfile'), (os, 'execv'),
               (subprocess, 'Popen'), (subprocess, 'run'), (subprocess, 'call'),
               (subprocess, 'check_call'), (subprocess, 'check_output')]
    for mod, attr in targets:
        monkeypatch.setattr(mod, attr, refuse('%s.%s' % (mod.__name__, attr)), raising=False)
    return calls_made


@pytest.fixture
def real_streams(monkeypatch):
    """The process's own stdin/stdout/stderr, replaced by recorders so 'no real
    stream was touched' is an assertion rather than a comment."""
    real_stdin = StdinSeam(text='{"tool_input": {"command": "' + DANGER + '"}}')
    real_out, real_err = FakeStream(), FakeStream()
    monkeypatch.setattr(sys, 'stdin', real_stdin)
    monkeypatch.setattr(sys, 'stdout', real_out)
    monkeypatch.setattr(sys, 'stderr', real_err)
    return real_stdin, real_out, real_err


def _exit_now(code=0):
    raise SystemExit(code)


def run_module_body(argv, stdin, stderr=None, re_seam=None, json_seam=None):
    """Execute the module body as ``__main__`` with fake streams and a fake
    ``__import__``, so the :60-64 wrapper runs without a real process."""
    fake_sys = SimpleNamespace(argv=list(argv), stdin=stdin,
                               stdout=FakeStream(), stderr=stderr or FakeStream(),
                               exit=Mock(name='sys.exit', side_effect=_exit_now))
    seams = {'sys': fake_sys}
    if re_seam is not None:
        seams['re'] = re_seam
    if json_seam is not None:
        seams['json'] = json_seam
    real_import = builtins.__import__

    def fake_import(name, globals=None, locals=None, fromlist=(), level=0):
        if not fromlist and name in seams:
            return seams[name]
        return real_import(name, globals, locals, fromlist, level)

    namespace = {'__name__': '__main__',
                 '__builtins__': dict(vars(builtins), __import__=fake_import)}
    with pytest.raises(SystemExit) as exit_info:
        exec(compile(SRC_TEXT, str(guard_hook.__file__), 'exec'), namespace)
    fake_sys.exit.assert_called_once()
    return exit_info.value.code, fake_sys


# ── 1-2: the block must survive its own explanation ──────────────────────────

def test_01_block_survives_a_unicodeencodeerror_on_the_explanation_write(guard, real_streams,
                                                                          privileged_calls):
    """:53-57. The block is decided before the explanation is written, so a write that
    raises UnicodeEncodeError (a non-ASCII message on a locale-codepage stream is the
    real-world case) must still return 2. Removing the try/except
    at :55-56 (or moving the write before the decision) turns the block into an allow,
    which is what this catches."""
    guard.set_argv('guard_hook.py', 'command', DANGER, 'caffè ▕ 日本')
    guard.feed({'tool_input': {'command': DANGER}})
    guard.use_re()
    guard.use_json()
    write = guard.stderr_raises(UnicodeEncodeError('cp1252', 'caff', 0, 1, 'synthetic'))

    assert guard.run() == 2
    write.assert_called_once_with('archeus: caffè ▕ 日本\n')
    assert guard.out() == ''
    assert guard.journal == ['stdin.read', ('json.loads', guard.json.calls[0]),
                             ('re.search', DANGER, DANGER, 0)]
    assert privileged_calls == []
    real_stdin, real_out, real_err = real_streams
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')
    assert real_stdin.reads == []


def test_02_broken_pipe_on_the_explanation_write_still_blocks_with_one_write_and_no_stdout(
        guard, real_streams, privileged_calls):
    """:53-57 with BrokenPipeError: the decision is already made, so it stays 2, the
    write is attempted exactly once (no retry loop against a dead pipe) and nothing
    ever reaches stdout. Catches: inverting `except Exception: pass` at :55-56 into a
    re-raise, or writing to stdout instead of stderr."""
    guard.set_argv('guard_hook.py', 'command', DANGER, 'nope')
    guard.feed({'tool_input': {'command': DANGER}})
    guard.use_re()
    guard.use_json()
    write = guard.stderr_raises(BrokenPipeError(32, 'synthetic EPIPE'))

    assert guard.run() == 2
    assert write.call_args_list == [call('archeus: nope\n')]
    assert guard.out() == ''
    assert privileged_calls == []
    _real_stdin, real_out, real_err = real_streams
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')


# ── 3-4: the invalid-pattern branch, which is fail-CLOSED ────────────────────

def test_03_invalid_pattern_block_survives_a_failing_explanation_write(guard,
                                                                       real_streams,
                                                                       privileged_calls):
    """:45-49. The invalid-pattern explanation write must not be able to undo the block:
    a failing stderr write (UnicodeEncodeError) is swallowed and main() still returns 2,
    the wrapper exits 2, one write is attempted and stdout stays empty. Before the fix the
    write sat outside any try, the error escaped main(), and the wrapper turned the block
    into exit 0 (a silent allow)."""
    guard.set_argv('guard_hook.py', 'command', '[', 'block-rm-rf')
    guard.feed({'tool_input': {'command': DANGER}})
    search_calls = guard.use_re()
    guard.use_json()
    write = guard.stderr_raises(UnicodeEncodeError('cp1252', 'archeus: ', 8, 9, 'synthetic'))

    assert guard.run() == 2
    write.assert_called_once_with("archeus: invalid guard pattern '[' in rule "
                                  "'block-rm-rf'; blocking until it is fixed\n")
    assert guard.out() == ''
    assert [c[0] for c in search_calls.calls] == ['[']

    code, fake_sys = run_module_body(
        ['guard_hook.py', 'command', '[', 'block-rm-rf'],
        StdinSeam(text=json.dumps({'tool_input': {'command': DANGER}})),
        stderr=Mock(name='stderr',
                    write=Mock(name='write',
                               side_effect=UnicodeEncodeError('cp1252', 'a', 0, 1, 'synthetic'))))
    assert code == 2
    fake_sys.exit.assert_called_once_with(2)
    assert fake_sys.stdout.getvalue() == ''
    assert privileged_calls == []
    _real_stdin, real_out, real_err = real_streams
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')


def test_04_invalid_pattern_blocks_once_naming_rule_and_pattern_and_leaving_stdout_clean(
        guard, real_streams, privileged_calls):
    """:45-49 with a healthy stderr. Catches: returning 0 instead of 2 for a broken rule
    (a broken rule must not silently allow what it was written to stop), writing the
    explanation twice, writing it to stdout, or dropping the pattern/rule names."""
    guard.set_argv('guard_hook.py', 'command', '(', 'block-force-push')
    guard.feed({'tool_input': {'command': DANGER}})
    search_calls = guard.use_re()
    guard.use_json()

    assert guard.run() == 2
    assert guard.err() == ("archeus: invalid guard pattern '(' in rule "
                           "'block-force-push'; blocking until it is fixed\n")
    assert guard.out() == ''
    assert search_calls.calls == [('(', DANGER, 0)]
    assert privileged_calls == []
    _real_stdin, real_out, real_err = real_streams
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')


# ── 5-6: what actually reaches the matcher ───────────────────────────────────

def test_05_only_the_selected_field_reaches_the_matcher_other_text_stays_inert(
        guard, privileged_calls):
    """:42. Hostile copies of the pattern sit in a sibling tool_input key, in the payload
    root and in a non-selected field; only ``argv[1]``'s field is read. Catches: reading
    the whole payload (or the wrong key) instead of the selected field - which would
    either block everything or, mirrored, let the selected field be ignored - and any
    shell/process layer: the matcher is handed text, nothing is executed.
    The dangerous strings are inert by construction: they are only ever arguments."""
    guard.set_argv('guard_hook.py', 'command', DANGER)
    guard.feed({'tool_name': DANGER,
                'tool_input': {'command': SAFE, DANGER: DANGER, 'file_path': DANGER},
                'cwd': DANGER})
    search_calls = guard.use_re()
    guard.use_json()

    assert guard.run() == 0
    assert search_calls.calls == [(DANGER, SAFE, 0)]
    guard.assert_silent()
    assert privileged_calls == []


def test_06_pattern_and_value_reach_the_real_search_verbatim(guard, privileged_calls):
    """:42/:44. A supplied inline flag carries ``.`` across a newline only because the
    real ``re.search`` honours it (negative control first), and a pattern padded with
    spaces only matches while neither side was quoted, stripped, folded or otherwise
    pre-processed. Catches: a quoting/normalising layer in front of the search, or
    ``str()``/``.strip()`` applied to the value before matching."""
    frag, tail = 'rm' + ' -rf', '/'
    across_newline = frag + '\n' + tail            # the dangerous text, split by a newline
    pattern_plain = frag + '.' + tail
    pattern_flagged = '(?s)' + pattern_plain
    pattern_padded = '  ' + DANGER + '  '

    guard.set_argv('guard_hook.py', 'command', pattern_plain)
    guard.feed({'tool_input': {'command': across_newline}})
    search_calls = guard.use_re()
    guard.use_json()
    assert guard.run() == 0                        # '.' does not cross a newline by itself
    assert guard.err() == ''

    guard.set_argv('guard_hook.py', 'command', pattern_flagged)
    assert guard.run() == 2                        # the flag, honoured by the real engine
    assert guard.err() == DEFAULT_MESSAGE
    assert guard.out() == ''
    guard.streams.stderr = FakeStream()

    guard.set_argv('guard_hook.py', 'command', pattern_padded)
    guard.feed({'tool_input': {'command': pattern_padded}})
    assert guard.run() == 2                        # nothing was stripped on the way in
    assert guard.err() == DEFAULT_MESSAGE
    assert search_calls.calls == [(pattern_plain, across_newline, 0),
                                  (pattern_flagged, across_newline, 0),
                                  (pattern_padded, pattern_padded, 0)]
    guard.streams.stderr = FakeStream()
    guard.assert_silent()
    assert privileged_calls == []


# ── 7: argv boundary ────────────────────────────────────────────────────────

def test_07_too_few_arguments_allow_without_touching_stdin_or_the_matcher(guard, real_streams,
                                                                         privileged_calls):
    """:29-30. With 0, 1 or 2 argv the guard returns 0 before stdin is read: a hook
    mis-wired without its pattern must never block, and must never consume the pipe the
    caller still needs. Catches: dropping the length check (IndexError, or a stdin read
    that steals the caller's payload)."""
    guard.use_re()
    guard.use_json()
    for argv in ([], ['guard_hook.py'], ['guard_hook.py', 'command']):
        stdin = StdinSeam(raw=b'{"tool_input": {"command": "' + DANGER.encode() + b'"}}',
                          journal=guard.journal)
        guard.streams.argv = argv
        guard.streams.stdin = stdin
        assert guard.run() == 0
        assert stdin.reads == []
    assert guard.re.calls == []
    assert guard.json.calls == []
    guard.assert_silent()
    real_stdin, real_out, real_err = real_streams
    assert real_stdin.reads == []
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')
    assert privileged_calls == []


def test_07_optional_message_default_is_used_exactly_and_not_replaced_by_an_empty_one(guard,
                                                                                      real_streams,
                                                                                      privileged_calls):
    """:32. Three argv: the hard-coded default is written byte for byte. Four argv with
    an empty message: the user's empty message is honoured (``archeus: \\n``), the
    default is NOT substituted. Catches: ``or``-style defaulting (which would swallow an
    intentional empty message) or a changed default string."""
    guard.feed({'tool_input': {'command': DANGER}})
    guard.use_re()
    guard.use_json()

    guard.set_argv('guard_hook.py', 'command', DANGER)
    assert guard.run() == 2
    assert guard.err() == DEFAULT_MESSAGE
    guard.streams.stderr = FakeStream()

    guard.set_argv('guard_hook.py', 'command', DANGER, '')
    assert guard.run() == 2
    assert guard.err() == 'archeus: \n'
    assert guard.out() == ''
    assert 'blocked by archeus' not in guard.err()
    real_stdin, real_out, real_err = real_streams
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')
    assert privileged_calls == []


# ── 8: falsy and missing shapes ─────────────────────────────────────────────

def test_08_falsy_or_missing_input_shapes_allow_with_no_output_on_either_stream(guard,
                                                                                privileged_calls):
    """:42/:50. Every falsy or missing shape allows, and the value handed to the matcher
    is exactly ``''`` (a JSON null becomes ``'None'``, which is documented here rather
    than assumed). Catches: a missing key being read as ``None``/absent and then blocked,
    a falsy tool_input raising, or the empty value defaulting to the whole payload."""
    guard.set_argv('guard_hook.py', 'command', DANGER)
    search_calls = guard.use_re()
    guard.use_json()
    cases = [
        ({}, ''),
        ({'tool_input': None}, ''),
        ({'tool_input': {}}, ''),
        ({'tool_input': 0}, ''),
        ({'tool_input': ''}, ''),
        ({'tool_input': {'other': DANGER}}, ''),
        ({'tool_input': {'command': ''}}, ''),
        ({'tool_input': {'command': None}}, 'None'),
        ({'command': DANGER}, ''),
    ]
    for data, expected_value in cases:
        guard.feed(data)
        assert guard.run() == 0, data
        assert search_calls.calls[-1] == (DANGER, expected_value, 0), data
    guard.assert_silent()
    assert [c[1] for c in search_calls.calls] == [v for _d, v in cases]
    assert privileged_calls == []


# ── 9: the stdin branches ───────────────────────────────────────────────────

def test_09_a_failing_stdin_read_allows_before_the_matcher(guard, real_streams, privileged_calls):
    """:36-39 with a read that raises instead of returning junk. A hook that cannot read
    its own input must allow, must not search, and must not claim anything. Catches: the
    except narrowed away (an EPIPE in the hook becomes a block), or a search running on
    a half-read payload. The card's malformed-JSON case is already pinned by
    test_gaps27_cs_guard_deny_a.py:58 and is deliberately not repeated."""
    guard.set_argv('guard_hook.py', 'command', DANGER)
    guard.feed_failing_read(OSError(32, 'synthetic EPIPE'), raw=b'')
    search_calls = guard.use_re()
    json_seam = guard.use_json()

    assert guard.run() == 0
    assert search_calls.calls == []
    assert json_seam.calls == []
    guard.assert_silent()
    real_stdin, real_out, real_err = real_streams
    assert real_stdin.reads == []
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')
    assert privileged_calls == []


def test_09_a_pipe_takes_the_raw_bytes_branch_and_a_bom_still_blocks_in_order(guard,
                                                                              real_streams,
                                                                              privileged_calls):
    """:36-37/:44. With a pipe-shaped stdin the raw-bytes branch is the one taken, the
    bytes go to ``json.loads`` after a ``utf-8-sig`` decode (so the BOM a caller may add
    cannot turn a block into an allow), and the order is exactly read -> loads -> search.
    Catches: swapping the ternary at :36 (locale decode), removing ``utf-8-sig`` (a BOM
    silently allows the dangerous command), or searching the raw bytes."""
    body = json.dumps({'tool_input': {'command': DANGER}}, ensure_ascii=False).encode('utf-8')
    guard.set_argv('guard_hook.py', 'command', DANGER, 'blocked by policy')
    guard.feed_raw(b'\xef\xbb\xbf' + body)
    search_calls = guard.use_re()
    json_seam = guard.use_json()

    assert guard.run() == 2
    assert guard.err() == 'archeus: blocked by policy\n'
    assert guard.out() == ''
    assert json_seam.calls == [body.decode('utf-8')]          # BOM gone before json.loads
    assert search_calls.calls == [(DANGER, DANGER, 0)]
    assert [step if isinstance(step, str) else step[0] for step in guard.journal] == \
        ['stdin.buffer.read', 'json.loads', 're.search']
    real_stdin, real_out, real_err = real_streams
    assert real_stdin.reads == []
    assert (real_out.getvalue(), real_err.getvalue()) == ('', '')
    assert privileged_calls == []


# ── 10: what escapes main(), and what the wrapper does about it ─────────────

def test_10_a_malformed_tool_input_crashes_main_and_the_wrapper_allows_it(guard, privileged_calls):
    """:42 plus the :60-64 contract. A truthy non-dict ``tool_input`` makes ``main()``
    itself raise AttributeError - it does NOT return 0 - so the payload shape (a list
    where a dict is expected) bypasses a deny rule, and the wrapper hides that crash as
    exit 0. Pinned as it is: crash escapes main, dangerous text never reaches the
    matcher, nothing is written, the process ends 0. If main() is ever fixed to allow
    these shapes deliberately, this test and the wrapper half below move with it."""
    guard.set_argv('guard_hook.py', 'command', DANGER)
    search_calls = guard.use_re()
    guard.use_json()

    # raw payload texts, not python objects: the shape is what the guard must survive
    for shape in ('[' + json.dumps(DANGER) + ']',        # a list where a dict is expected
                  '[' + json.dumps(['a', 'b']) + ']',     # list of harmless items
                  '7',                                   # a number
                  '0.5',
                  json.dumps(DANGER),                    # the dangerous text as a bare string
                  'true'):
        guard.feed_text('{"tool_input": ' + shape + '}')
        with pytest.raises(AttributeError):
            guard.run()
    assert search_calls.calls == []
    guard.assert_silent()
    assert privileged_calls == []

    code, fake_sys = run_module_body(
        ['guard_hook.py', 'command', DANGER],
        StdinSeam(text=json.dumps({'tool_input': [DANGER]})))
    assert code == 0
    fake_sys.exit.assert_called_once_with(0)
    assert fake_sys.stdout.getvalue() == ''
    assert fake_sys.stderr.getvalue() == ''


def test_10_an_unexpected_matcher_failure_is_converted_to_an_allow_by_the_wrapper(guard,
                                                                                  privileged_calls):
    """:43-44 plus the :60-64 contract. Only ``re.error`` is handled inside ``main()``;
    any other exception out of the matcher escapes and the wrapper exits 0. That is the
    documented top-level contract, and it is also the shape of every fail-open this file
    warns about, so it is pinned from the inside: the same fake ``re`` raises
    RuntimeError straight out of ``main()``, and the exec'd module body with a fake
    ``__import__`` seam exits 0 with both streams untouched and the dangerous text never
    matched. No subprocess, no runpy over real streams, no Windows dependency."""
    boom = RuntimeError('synthetic matcher failure')
    guard.set_argv('guard_hook.py', 'command', DANGER)
    guard.feed({'tool_input': {'command': DANGER}})
    guard.use_json()
    guard.use_re(raise_from_search=boom)

    with pytest.raises(RuntimeError) as escaped:
        guard.run()
    assert escaped.value is boom
    assert guard.out() == '' and guard.err() == ''
    assert privileged_calls == []

    code, fake_sys = run_module_body(
        ['guard_hook.py', 'command', DANGER],
        StdinSeam(text=json.dumps({'tool_input': {'command': DANGER}})),
        re_seam=ReSeam(raise_from_search=boom))
    assert code == 0
    fake_sys.exit.assert_called_once_with(0)
    assert fake_sys.stdout.getvalue() == ''
    assert fake_sys.stderr.getvalue() == ''
