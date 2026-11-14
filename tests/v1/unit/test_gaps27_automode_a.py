"""T-1814: claude_sessions/automode.py gap probes (read at the worktree tip).

Branches no existing test pins: a CLI stdout with a byte-order mark (automode.py:66,
json.loads of the raw text, fallback at :70); the reader on a non-object autoMode
(automode.py:99-100); the writer's refusal for falsy non-object autoMode (:118-119)
and a null autoMode (:120); a bare string passed as the entries list (:112); a
whitespace-only entry list clearing the block (:112-122); a second write replacing
rather than merging (:126); permissions.defaultMode surviving an environment write
(:116-131 against hooks._save); a settings.json with a byte-order mark and CRLF line
ends read and rewritten through the real hooks._load and hooks._save (hooks.py:748-758,
jsonstore.py:39); the denial reader on a log with a byte-order mark and CRLF line ends
(transcripts.py:46-50 lstrip and json.loads); summarise with limit 1 and 0 (:176-183,
:173); newest-first order after a rotation wrapped the log (:203-220, :229-245); a
rotation of a CRLF log (:236-243); a multi-byte command cut at 500 characters (:211-213).

Strict xfails are the three source defects: automode.py:66 (BOM-prefixed CLI JSON is
returned as text), automode.py:100 (a truthy non-object autoMode raises AttributeError
in environment()), automode.py:112 (a str passed as entries is split into characters).

Nothing here spawns a process, opens a socket or reads the real home directory: the CLI
runner is faked at proc.run, and settings and logs live under tmp_path.
"""

import copy
import json
import os
from types import SimpleNamespace

import pytest

from harness import Sandbox
from claude_sessions import automode, hooks, proc


@pytest.fixture
def cli(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    box = SimpleNamespace(calls=[],
                          reply=SimpleNamespace(returncode=0, stdout='{}', stderr=''))

    def run(args, env=None, timeout=None, **kw):
        box.calls.append({'args': list(args), 'env': env})
        return box.reply

    monkeypatch.setattr(automode, '_claude', lambda: '/fake/claude')
    monkeypatch.setattr(proc, 'run', run)
    return box


@pytest.fixture
def account(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    path = tmp_path / 'acct' / 'settings.json'
    path.parent.mkdir()
    monkeypatch.setattr(hooks, 'settings_path_for', lambda cfgdir=None: str(path))
    return path


def _settings(path):
    return json.loads(path.read_bytes().decode('utf-8-sig'))


# ── the CLI runner ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/automode.py:66 json.loads of the raw '
                          'stdout, no BOM strip; a BOM-prefixed JSON falls to the text '
                          'branch at :70 and is returned as a string')
def test_a_byte_order_mark_on_cli_json_is_still_parsed(cli):
    cli.reply = SimpleNamespace(returncode=0, stdout='﻿{"rules": []}', stderr='')
    ok, data = automode.config_json('acct')
    assert ok and data == {'rules': []}


def test_crlf_terminated_cli_json_parses_to_the_object(cli):
    """automode.py:61 strips the output and :66 parses it, so CRLF line ends
    are harmless."""
    cli.reply = SimpleNamespace(returncode=0, stdout='{"rules": ["a"]}\r\n', stderr='')
    assert automode.defaults_json('acct') == (True, {'rules': ['a']})


@pytest.mark.parametrize('cfgdir', [None, ''])
def test_no_config_dir_leaves_the_inherited_claude_config_dir_alone(cli, monkeypatch, cfgdir):
    """automode.py:55-57 sets CLAUDE_CONFIG_DIR only when cfgdir is truthy, so a
    missing or empty cfgdir must inherit the parent's value unchanged."""
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', 'inherited-dir')
    automode.config_json(cfgdir)
    assert cli.calls[0]['env']['CLAUDE_CONFIG_DIR'] == 'inherited-dir'


# ── the settings block: malformed and wrong-typed shapes ─────

@pytest.mark.parametrize('am', [
    pytest.param('oops', marks=pytest.mark.xfail(
        strict=True, raises=AttributeError,
        reason='defect: claude_sessions/automode.py:100 (a truthy non-object '
               'autoMode is passed to .get; the writer at :118 refuses it)')),
    pytest.param(['x'], marks=pytest.mark.xfail(
        strict=True, raises=AttributeError,
        reason='defect: claude_sessions/automode.py:100 (a truthy non-object '
               'autoMode is passed to .get; the writer at :118 refuses it)')),
    pytest.param(5, marks=pytest.mark.xfail(
        strict=True, raises=AttributeError,
        reason='defect: claude_sessions/automode.py:100 (a truthy non-object '
               'autoMode is passed to .get; the writer at :118 refuses it)')),
    [], 0, False, None,
])
def test_the_reader_returns_no_entries_for_any_non_object_auto_mode(account, am):
    """automode.py:99-100: `(am or {})` only guards falsy values. Falsy non-objects
    read as empty; truthy non-objects raise instead of reading as empty."""
    account.write_text(json.dumps({'autoMode': am}), encoding='utf-8')
    assert automode.environment() == []


@pytest.mark.parametrize('am', [False, 0, [], ''])
def test_the_writer_refuses_any_falsy_non_object_auto_mode_and_keeps_the_file(account, am):
    """automode.py:118-119: `cur is not None and not isinstance(cur, dict)` refuses
    every non-null non-object, including the falsy ones the reader treats as empty."""
    raw = json.dumps({'autoMode': am, 'model': 'opus'})
    account.write_text(raw, encoding='utf-8')
    ok, msg = automode.set_environment(['a'])
    assert ok is False
    assert 'not an object' in msg
    assert account.read_text(encoding='utf-8') == raw


def test_a_null_auto_mode_is_treated_as_absent_and_written(account):
    """automode.py:117-120: `cur` is None, so `am` starts empty and the block is
    created."""
    account.write_text(json.dumps({'autoMode': None}), encoding='utf-8')
    assert automode.set_environment(['Org: acme'])[0]
    assert _settings(account)['autoMode'] == {'environment': ['$defaults', 'Org: acme']}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/automode.py:112 iterates a str, so '
                          '"Org: acme" is stored as one entry per character')
def test_a_bare_string_passed_as_entries_is_not_split_into_characters(account):
    ok, _msg = automode.set_environment('Org: acme')
    assert not ok or _settings(account)['autoMode']['environment'] == \
        ['$defaults', 'Org: acme']


def test_whitespace_only_entries_clear_the_block_and_report_zero(account):
    """automode.py:112-114 drops blank and sentinel-only entries, leaving no
    entries, so :121-122 removes the environment and :130 removes the empty block."""
    account.write_text(json.dumps({'autoMode': {'environment': ['$defaults', 'old']}}),
                       encoding='utf-8')
    ok, msg = automode.set_environment(['  ', '$defaults', '\t'])
    assert ok and msg == 'saved 0 entry(ies)'
    assert 'autoMode' not in _settings(account)


# ── state transitions ────────────────────────────────────────

def test_a_second_write_replaces_the_entries_instead_of_merging(account):
    """automode.py:121-126 rebuilds `environment` from the new list only."""
    automode.set_environment(['a', 'b'])
    automode.set_environment(['c'])
    assert _settings(account)['autoMode']['environment'] == ['$defaults', 'c']


def test_an_environment_write_leaves_the_default_mode_the_typed_editor_set(account):
    """automode.py:116-131 read-modifies-writes the whole settings object, so the
    permissions written by ccsettings in an earlier step survive."""
    account.write_text(json.dumps({'permissions': {'allow': ['Bash(ls:*)']}}),
                       encoding='utf-8')
    assert automode.set_default_mode('auto')[0]
    assert automode.set_environment(['Org: acme'])[0]
    got = _settings(account)
    assert got['permissions'] == {'allow': ['Bash(ls:*)'], 'defaultMode': 'auto'}
    assert automode.default_mode() == 'auto'


# ── files read with a byte-order mark and CRLF ───────────────

def test_a_settings_file_with_bom_and_crlf_is_read_and_rewritten(account):
    """hooks.py:748-754 reads through jsonstore.load (utf-8-sig) and :757-758 writes
    back; automode.py:99 and :116 go through those, so the mark is accepted and the
    rewritten file is plain UTF-8 that a strict parser reads."""
    body = json.dumps({'autoMode': {'environment': ['$defaults', 'Org: acme'],
                                    'soft_deny': ['$defaults', 'no migrations']},
                       'permissions': {'defaultMode': 'auto'}}, indent=2)
    account.write_bytes(('﻿' + body.replace('\n', '\r\n')).encode('utf-8'))
    assert automode.environment() == ['$defaults', 'Org: acme']
    assert automode.default_mode() == 'auto'

    assert automode.set_environment(['Org: beta'])[0]
    raw = account.read_bytes()
    assert not raw.startswith(b'\xef\xbb\xbf')
    got = json.loads(raw.decode('utf-8'))
    assert got['autoMode'] == {'environment': ['$defaults', 'Org: beta'],
                               'soft_deny': ['$defaults', 'no migrations']}
    assert got['permissions'] == {'defaultMode': 'auto'}


def test_a_denial_log_with_bom_and_crlf_keeps_every_record(tmp_path, monkeypatch):
    """transcripts.py:46-50 lstrips the mark from each line and json.loads ignores
    the trailing \\r, so no record is lost (automode.py:168-173)."""
    Sandbox(monkeypatch, tmp_path)
    project = str(tmp_path / 'proj')
    os.makedirs(os.path.dirname(automode.denials_path(project)))
    log = automode.denials_path(project)
    with open(log, 'wb') as f:
        f.write(b'\xef\xbb\xbf{"tool":"Read","command":"a"}\r\n'
                b'{"tool":"Bash","command":"git push"}\r\n')
    got = automode.denials(project)
    assert [d['tool'] for d in got] == ['Bash', 'Read']


def test_rotating_a_crlf_log_leaves_only_whole_records(tmp_path, monkeypatch):
    """automode.py:236-243 keeps the tail after the first b'\\n', so the surviving
    bytes start at a record boundary and every kept line still parses."""
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(automode, '_MAX_BYTES', 400)
    monkeypatch.setattr(automode, '_KEEP_BYTES', 200)
    p = tmp_path / 'denied.jsonl'
    rows = [json.dumps({'tool': 'Bash', 'command': 'cmd %d' % i, 'reason': 'why'})
            for i in range(40)]
    p.write_bytes(('\r\n'.join(rows) + '\r\n').encode('utf-8'))
    automode._rotate(str(p))
    kept = [line for line in p.read_bytes().split(b'\n') if line.strip()]
    for line in kept:
        json.loads(line.decode('utf-8'))
    assert json.loads(kept[-1].decode('utf-8'))['command'] == 'cmd 39'
    assert len(p.read_bytes()) <= 200


# ── denial reads and summaries: boundaries and wrap ──────────

def test_a_wrapped_log_still_lists_the_newest_denial_first(tmp_path, monkeypatch):
    """automode.py:203-220 appends and :229-245 trims; after the trim the newest
    record must still come first from :173."""
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(automode, '_MAX_BYTES', 2048)
    monkeypatch.setattr(automode, '_KEEP_BYTES', 1024)
    project = str(tmp_path / 'proj')
    for i in range(300):
        automode.record(project, 'Bash', 'git push %d' % i, 'why')
    got = automode.denials(project)
    assert got[0]['command'] == 'git push 299'
    assert got[1]['command'] == 'git push 298'


def test_summarise_limit_counts_only_the_newest_records(tmp_path, monkeypatch):
    """automode.py:183 passes limit into denials, and :173 keeps the newest N."""
    Sandbox(monkeypatch, tmp_path)
    project = str(tmp_path / 'proj')
    for cmd in ('git a', 'git b', 'rm c'):
        automode.record(project, 'Bash', cmd, 'why')
    got = automode.summarise(project, limit=1)
    assert [(g['key'], g['count']) for g in got] == [('Bash:rm', 1)]


def test_a_zero_limit_returns_no_denials(tmp_path, monkeypatch):
    """automode.py:173: `[:0]` is empty for a log that has records."""
    Sandbox(monkeypatch, tmp_path)
    project = str(tmp_path / 'proj')
    automode.record(project, 'Bash', 'git a', 'why')
    assert automode.denials(project, limit=0) == []
    assert automode.summarise(project, limit=0) == []


def test_a_multibyte_command_is_cut_at_500_characters_and_stays_valid(tmp_path, monkeypatch):
    """automode.py:211-213 cuts the redacted text by characters, so a multi-byte
    command yields a valid line of exactly 500 characters."""
    Sandbox(monkeypatch, tmp_path)
    project = str(tmp_path / 'proj')
    assert automode.record(project, 'Bash', '中' * 600, '')
    row = automode.denials(project)[0]
    assert row['command'] == '中' * 500
