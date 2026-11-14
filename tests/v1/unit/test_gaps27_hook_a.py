"""Gap probes for archeus/harnesses/hook.py (T-1792): a byte-order mark on the hook's
stdin (hook.py:238-243), the request bound at its exact edge (hook.py:194), a tool
call whose name is not text or is missing (hook.py:192-193), a deny from Core whose
reason is not text (hook.py:88-91, 244-249), and the encoding stdin is read in, which
main never sets (hook.py:229-233 reconfigure, 238 read). The tests drive `run`, `main`
and `guarded` with a fake stdin and stdout, the hook's own WAIT_S and the request bound
patched through monkeypatch, and every path under tmp_path. Nothing spawns a process,
reads the real home directory or touches the network. The locale encoding is simulated
with an explicit cp1252 stream, never read from the host, so the probes are the same on
Windows, Linux and macOS.
"""

import io
import json
import os
import sys

import pytest

from archeus.harnesses import hook

EID = 'exe_' + '0' + 'A' * 25
NONCE = 'ab' * 16
NO_ANSWER = 'Archeus did not answer; denied and halted (fail closed)'
TOO_LARGE = 'the tool call is too large for Archeus to judge; halted (fail closed)'


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(hook, 'WAIT_S', 0.2)
    monkeypatch.setattr(hook, 'POLL_S', 0.01)


def _env(monkeypatch, tmp_path, eid=EID):
    """The identity the hook reads from its environment, set through monkeypatch so
    teardown restores it; `ARCHEUS_HOOK_ACTIVE` is seeded empty, since `main` sets it."""
    env = {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
           'ARCHEUS_HOOK_TOKEN': 'hook_t'}
    monkeypatch.setenv('ARCHEUS_HOOK_ACTIVE', '')
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return env


def _main(monkeypatch, tmp_path, stdin):
    """`main` as `__main__` runs it, with the payload on *stdin* (any text stream)."""
    _env(monkeypatch, tmp_path)
    out, err = io.StringIO(), io.StringIO()
    monkeypatch.setattr(sys, 'stdin', stdin)
    monkeypatch.setattr(sys, 'stdout', out)
    monkeypatch.setattr(sys, 'stderr', err)
    return hook.main(), out.getvalue(), err.getvalue()


def _box(tmp_path):
    return os.path.join(str(tmp_path), 'run', 'exec', EID, 'req')


def _request(tmp_path, seq=1):
    with open(os.path.join(_box(tmp_path), '%d.req.json' % seq), encoding='utf-8') as f:
        return json.load(f)


@pytest.mark.parametrize('text', ['﻿{"tool_name": "Read"}', '﻿{}'],
                         ids=['call', 'empty-object'])
def test_a_byte_order_mark_on_stdin_halts_and_asks_nothing(tmp_path, monkeypatch, text):
    """hook.py:238 + 242-243: json refuses a text that starts with the BOM, and the
    broad `except` turns that into a halt by the exception's name. A BOM is what some
    Windows pipelines put in front of stdin, so the halt is the fail-closed answer, not
    an allow; the test pins that nothing is asked and no run directory is made."""
    code, out, err = _main(monkeypatch, tmp_path, io.StringIO(text))
    assert (code, err) == (0, '')
    answer = json.loads(out)
    assert answer['continue'] is False
    assert answer['stopReason'] == 'the Archeus hook failed: JSONDecodeError'
    assert answer['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert not os.path.exists(os.path.join(str(tmp_path), 'run'))


@pytest.mark.parametrize('extra, expected', [(0, NO_ANSWER), (1, TOO_LARGE)],
                         ids=['at-the-bound', 'one-byte-over'])
def test_the_request_bound_is_exact_at_its_edge(tmp_path, fast, monkeypatch, extra, expected):
    """hook.py:194 (`len(json.dumps(body)) > MAX_REQUEST_BYTES - 64`): a body of exactly
    the bound is still written and asked, and one byte more is refused before anything
    is written. The bound is patched small so the edge is cheap to reach. Turn `>` into
    `>=` and the largest legal call is refused; drop the 64 and a request is written
    that Core cannot read."""
    monkeypatch.setattr(hook, 'MAX_REQUEST_BYTES', 1000)
    base = len(json.dumps({'token': 'hook_t', 'tool': 'Read', 'input': {'p': ''},
                           'cwd': None, 'nonce': NONCE}))
    n = 1000 - 64 - base + extra
    assert hook.run({'tool_name': 'Read', 'tool_input': {'p': 'a' * n}}, _env_map(tmp_path)) \
        == ('halt', expected)
    if extra == 0:
        assert os.path.getsize(os.path.join(_box(tmp_path), '1.req.json')) < 1000
    else:
        assert os.listdir(_box(tmp_path)) == ['halted.json']


def _env_map(tmp_path, eid=EID):
    return {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
            'ARCHEUS_HOOK_TOKEN': 'hook_t'}


@pytest.mark.parametrize('payload', [{'tool_name': 7}, {'tool_name': None},
                                     {'tool_name': ['Read']}, {}],
                         ids=['int', 'null', 'list', 'missing'])
def test_a_call_whose_tool_name_is_not_text_is_asked_and_never_allowed_here(
        tmp_path, fast, payload):
    """hook.py:192-193 (`payload.get('tool_name')`, `tool_input`, `cwd`): the hook does
    not judge the name itself. A name that is not text, or no name at all, is written
    to Core exactly as it arrived, with the missing fields as null, and the call waits
    for Core's answer. Filtering here with a string check, or allowing on a missing
    field, would let a call past the gate the hook is for."""
    assert hook.run(payload, _env_map(tmp_path)) == ('halt', NO_ANSWER)
    req = _request(tmp_path)
    assert (req['tool'], req['input'], req['cwd']) == (payload.get('tool_name'), None, None)


def _core_deny(d, seq, reason):
    res = os.path.join(d, 'res')
    os.makedirs(res, exist_ok=True)
    request = {'token': 'hook_t', 'tool': 'Read', 'input': None, 'cwd': None,
               'nonce': NONCE, 'seq': seq}
    doc = {'decision': 'deny', 'reason': reason, 'nonce': NONCE,
           'digest': hook.request_digest(request)}
    with open(os.path.join(res, '%d.res.json' % seq), 'w', encoding='utf-8') as f:
        json.dump(doc, f)


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: archeus/harnesses/hook.py:244 answer() runs outside the '
                          'try in main, so a deny whose reason is not text raises TypeError '
                          'at :249 instead of writing the reason to stderr; guarded still '
                          'exits 2, the reason is lost')
def test_a_deny_whose_reason_is_not_text_still_leaves_its_reason_on_stderr(
        tmp_path, monkeypatch):
    """hook.py:88-91 and 244-249: Core's deny carries the reason on stderr at exit 2
    (the documented protocol). A reason that is a number, from a Core bug, should
    still reach stderr as text. Today `main` itself raises TypeError from the write,
    outside its own exception handler."""
    monkeypatch.setattr(os, 'urandom', lambda n: bytes.fromhex(NONCE) if n == 16 else b'\0' * n)
    _core_deny(os.path.join(str(tmp_path), 'run', 'exec', EID), 1, 5)
    code, out, err = _main(monkeypatch, tmp_path, io.StringIO('{"tool_name": "Read"}'))
    assert (code, out, err) == (2, '', '5')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: archeus/harnesses/hook.py:238 json.load(sys.stdin) reads stdin '
                      'in the locale encoding (cp1252 for a Windows pipe), while :232 '
                      'reconfigures only stdout and stderr to UTF-8; a UTF-8 path arrives '
                      'mangled and Core judges a path the tool does not touch')
def test_stdin_is_read_as_utf8_whatever_the_locale(tmp_path, fast, monkeypatch):
    """hook.py:229-238: the hook is told the tool call as UTF-8 JSON by Claude Code. Fed
    a cp1252 stream, a non-ASCII file name must still reach the request byte for byte.
    The fix is to read stdin as UTF-8 as well as writing the answer that way."""
    raw = json.dumps({'tool_name': 'Read', 'tool_input': {'file_path': 'café.txt'}},
                     ensure_ascii=False)
    stdin = io.TextIOWrapper(io.BytesIO(raw.encode('utf-8')), encoding='cp1252')
    _main(monkeypatch, tmp_path, stdin)
    assert _request(tmp_path)['input'] == {'file_path': 'café.txt'}
