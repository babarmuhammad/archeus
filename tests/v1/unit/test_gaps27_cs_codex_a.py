"""Probes for claude_sessions/codex.py branches no existing test pins.

Every Codex home is built under tmp_path. The codex CLI is faked by replacing
`harnesses.exe` and `proc.run`; no process is spawned and no socket is opened.
Device-name rollout paths are checked through a spy on `transcripts.iter_json`
so nothing ever opens a real device.

Strict xfails name the source line that disagrees with the premise stated in
the probe's docstring.
"""

import json
import os
import sqlite3
from types import SimpleNamespace

import pytest

from claude_sessions import codex, harnesses, paths, proc

TS = '2026-09-14T22:14:01.100Z'
DB_COLS = ('id', 'rollout_path', 'cwd', 'preview', 'first_user_message',
           'model', 'tokens_used', 'git_branch', 'archived', 'updated_at_ms',
           'created_at_ms')


@pytest.fixture
def home(tmp_path):
    h = tmp_path / 'codex-home'
    h.mkdir()
    return str(h)


def _folder(home, cwd):
    return os.path.join(home, 'projects', paths.encode_component(codex.real_cwd(cwd)))


def _db(home, rows):
    con = sqlite3.connect(os.path.join(home, 'state_5.sqlite'))
    con.execute('CREATE TABLE threads (%s)' % ', '.join(DB_COLS))
    for r in rows:
        con.execute('INSERT INTO threads VALUES (%s)' % ', '.join('?' * len(DB_COLS)), r)
    con.commit()
    con.close()


def _row(sid, rollout, cwd, *, archived=0, updated=1_700_000_000_000,
         created=None, preview='hello', first='hello', model='gpt-5.5'):
    return (sid, rollout, cwd, preview, first, model, 0, 'main', archived,
            updated, created)


def _write(path, lines, *, bom=False, eol='\n'):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    raw = (eol.join(lines) + eol).encode('utf-8')
    if bom:
        raw = b'\xef\xbb\xbf' + raw
    with open(path, 'wb') as f:
        f.write(raw)
    return path


def _rec(kind, payload, ts=TS):
    return json.dumps({'timestamp': ts, 'type': kind, 'payload': payload})


def _msg(kind='user_message'):
    return _rec('event_msg', {'type': kind, 'message': 'hi'})


def _stats():
    return {'first_ts': None, 'last_ts': None, 'cwd': '', 'models': [],
            'count': 0, 'preview': '', 'headless': False, 'api_errors': 0,
            'usage_by_model': {}}


def _inside(p, root):
    try:
        root = os.path.abspath(root)
        return os.path.commonpath([os.path.abspath(p), root]) == root
    except ValueError:
        return False


def _fake_codex(monkeypatch, stdout='[]', returncode=0, calls=None):
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: 'codex-fake')

    def run(args, **kw):
        if calls is not None:
            calls.append(list(args))
        return SimpleNamespace(returncode=returncode, stdout=stdout, stderr='')

    monkeypatch.setattr(proc, 'run', run)


# --- rollout counting: codex.py:160-180 ----------------------------------

def test_truncated_and_garbage_lines_do_not_stop_the_count(home, tmp_path):
    """codex.py:172-179 counts event_msg turns; transcripts.py:51-54 skips a
    line that does not parse. A cut-off last line or junk between turns must
    neither stop the scan nor be counted."""
    roll = _write(str(tmp_path / 'r.jsonl'), [
        _msg('user_message'),
        _msg('agent_message'),
        '{"timestamp": "x", "type": "event_msg", "payload": {"type": "user_mes',
        'not json at all, event_msg inside',
        _msg('user_message'),
        '{"type":"event_msg","payload":{"type":"user_message"',
    ])
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', roll, cwd)])
    assert codex.scan(_folder(home, cwd)) == [
        (1_700_000_000.0, 's1', 'hello', 3)]


def test_bom_and_crlf_rollout_counts_every_turn(home, tmp_path):
    """codex.py:172 reads through transcripts.iter_json, which strips a BOM from
    the first line (transcripts.py:48) after the prefilter. A Windows-written
    rollout with BOM and CRLF must count both turns."""
    roll = _write(str(tmp_path / 'r.jsonl'),
                  [_msg('user_message'), _msg('agent_message')],
                  bom=True, eol='\r\n')
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', roll, cwd)])
    assert codex.scan(_folder(home, cwd))[0][3] == 2


def test_non_dict_payload_and_wrong_type_are_not_turns(home, tmp_path):
    """codex.py:175-178: a non-dict payload is skipped, and a payload whose
    `type` is not one of the two turn kinds is not counted. Only the one real
    user_message counts."""
    roll = _write(str(tmp_path / 'r.jsonl'), [
        _rec('event_msg', [1, 'user_message']),
        _rec('event_msg', 'user_message'),
        _rec('event_msg', {'type': ['user_message']}),
        _rec('event_msg', {'type': 'token_count', 'info': None}),
        _msg('user_message'),
    ])
    assert codex._count(roll) == 1


def test_missing_rollout_and_directory_rollout_count_zero(home, tmp_path):
    """codex.py:169-170 and codex.py:129-130: a rollout that is missing, or a
    directory, gives 0 rather than a guess (transcripts.py:38-39 returns on
    OSError)."""
    os.makedirs(str(tmp_path / 'adir'))
    cwd = str(tmp_path / 'proj')
    _db(home, [
        _row('gone', str(tmp_path / 'missing.jsonl'), cwd, updated=2_000),
        _row('dir', str(tmp_path / 'adir'), cwd, updated=1_000),
    ])
    got = {sid: n for _m, sid, _p, n in codex.scan(_folder(home, cwd))}
    assert got == {'gone': 0, 'dir': 0}


def test_large_rollout_counted_from_prefiltered_lines(tmp_path):
    """codex.py:172 prefilters on 'event_msg' (transcripts.py:46), so 3000
    tool-traffic lines of about 1 KB are never parsed and the 500 turns are
    counted exactly. Pins the count on a file well past the usual size."""
    filler = _rec('response_item', {'type': 'function_call', 'arguments': 'x' * 1000})
    lines = []
    for i in range(3000):
        lines.append(filler)
        if i % 6 == 0:
            lines.append(_msg('user_message'))
    roll = _write(str(tmp_path / 'big.jsonl'), lines)
    assert os.path.getsize(roll) > 3_000_000
    assert codex._count(roll) == 500


# --- fold: codex.py:183-280 ---------------------------------------------

def test_fold_tolerates_non_dict_payload(tmp_path):
    """codex.py:200-202 replaces a non-dict payload with {}, so a session_meta
    or event_msg whose payload is a string moves nothing in the stats."""
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': 'user_message'}, s)
    codex.fold({'type': 'turn_context'}, s)
    codex.fold({'type': 'session_meta', 'payload': ['cwd']}, s)
    assert s['count'] == 0 and s['models'] == [] and s['cwd'] == ''


def test_fold_bad_and_non_string_timestamps_are_ignored():
    """codex.py:190-197 only folds a string timestamp that iso_to_epoch can
    parse. A garbage string or a number leaves first_ts and last_ts unset,
    and a valid one sets both."""
    s = _stats()
    codex.fold({'timestamp': 'not-a-date', 'type': 'session_meta', 'payload': {}}, s)
    codex.fold({'timestamp': 12345, 'type': 'session_meta', 'payload': {}}, s)
    assert s['first_ts'] is None and s['last_ts'] is None
    codex.fold({'timestamp': TS, 'type': 'session_meta', 'payload': {}}, s)
    assert s['first_ts'] is not None and s['last_ts'] == s['first_ts']


def test_fold_session_meta_cwd_wrong_type_ignored():
    """codex.py:204-205 takes cwd only when it is a non-empty string."""
    s = _stats()
    codex.fold({'type': 'session_meta', 'payload': {'cwd': 5}}, s)
    codex.fold({'type': 'session_meta', 'payload': {'cwd': ''}}, s)
    assert s['cwd'] == ''


def test_fold_models_most_recent_last():
    """codex.py:212-216 moves a repeated model to the end, so `models[-1]` is
    the model of the last turn (A, B, A ends as [B, A])."""
    s = _stats()
    for m in ('A', 'B', 'A'):
        codex.fold({'type': 'turn_context', 'payload': {'model': m}}, s)
    assert s['models'] == ['B', 'A']


def test_fold_token_count_banks_delta_not_sum():
    """codex.py:251-278: total_token_usage is cumulative, so two events must
    bank the difference, not the sum. Input 100 then 150 with 20 cached gives
    in=130 (not 180), out=25, cache_read=20."""
    s = _stats()
    s['models'] = ['m1']
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 100, 'cached_input_tokens': 20,
                              'output_tokens': 10}}}}, s)
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 150, 'cached_input_tokens': 20,
                              'output_tokens': 25}}}}, s)
    assert s['usage_by_model']['m1'] == {
        'in': 130, 'out': 25, 'cache_read': 20, 'cache_create': 0}


def test_fold_cached_above_input_never_negative():
    """codex.py:245-248 clamps the non-cached input at zero when the cache
    count exceeds the prompt, and cache_read keeps the cached figure."""
    s = _stats()
    s['models'] = ['m']
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 10, 'cached_input_tokens': 50,
                              'output_tokens': 1}}}}, s)
    assert s['usage_by_model']['m']['in'] == 0
    assert s['usage_by_model']['m']['cache_read'] == 50


def test_fold_resumed_rollout_restart_never_banks_negative():
    """codex.py:278 uses max(0, ...), so a resumed rollout whose cumulative
    count restarts lower does not subtract from what was already banked."""
    s = _stats()
    s['models'] = ['m']
    for n in (100, 40):
        codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
            'total_token_usage': {'input_tokens': n, 'output_tokens': 0}}}}, s)
    assert s['usage_by_model']['m']['in'] == 100


def test_fold_non_dict_info_is_a_no_op():
    """codex.py:268-270: a token_count whose info is not a dict, or whose
    usage is all zero, banks nothing."""
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': 'x'}}, s)
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': 0}}}}, s)
    assert s['usage_by_model'] == {}


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/codex.py:245-246 _split does '
                          'arithmetic on token fields with no type check, so a '
                          'numeric string raises TypeError out of fold(); '
                          'sessions.py:186 has no guard around fold')
def test_fold_numeric_strings_in_token_count_are_tolerated():
    """A token count written as a string is the wrong type, but fold runs once
    per record with no guard (sessions.py:186-187), so one such record must not
    end the whole session's stats. The Claude fold guards with _tok
    (sessions.py `_tok`), which is the precedent this asks for."""
    s = _stats()
    s['models'] = ['m']
    codex.fold({'type': 'event_msg', 'payload': {'type': 'token_count', 'info': {
        'total_token_usage': {'input_tokens': '100', 'output_tokens': 5}}}}, s)
    assert s['usage_by_model']['m']['in'] == 100


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/codex.py:224 calls .strip() on '
                          'the user_message text without a str check; an int '
                          'message raises AttributeError out of fold()')
def test_fold_non_string_user_message_is_tolerated():
    """A user_message whose message is not a string is malformed. The stats
    fold must skip it and keep counting, the same way a malformed line is
    skipped in transcripts.iter_json (transcripts.py:51-54)."""
    s = _stats()
    codex.fold({'type': 'event_msg', 'payload': {'type': 'user_message', 'message': 5}}, s)
    assert s['count'] == 1
    assert s['preview'] == ''


# --- index and session id: codex.py:43-157 -------------------------------

@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/codex.py:143 does arithmetic on '
                          'updated_at_ms from the index with no type check; a '
                          'text value raises TypeError out of scan(), while '
                          'codex.py:51-53 says an unknown shape reads as empty')
def test_index_text_timestamp_does_not_raise(home, tmp_path):
    """codex.py:51-53 declares the index is another program's file, and a
    shape this version does not know must read as "no sessions" rather than an
    error. An updated_at_ms stored as text is such a shape."""
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', str(tmp_path / 'r.jsonl'), cwd, updated='1700000000000')])
    out = codex.scan(_folder(home, cwd))
    assert isinstance(out, list)


def test_scan_missing_timestamps_and_flattened_preview(home, tmp_path):
    """codex.py:143-146: with no updated or created time the mtime is 0.0, and
    the preview is stripped with newlines turned into spaces."""
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', str(tmp_path / 'none.jsonl'), cwd, updated=None,
                    created=None, preview=' hi\nthere ')])
    assert codex.scan(_folder(home, cwd)) == [(0.0, 's1', 'hi there', 0)]


def test_projects_one_entry_for_both_cwd_spellings(home, tmp_path):
    """codex.py:71-80 and codex.py:99-116: the extended-length prefix and the
    bare path name the same project, so it appears once."""
    _db(home, [
        _row('a', '', '\\\\?\\C:\\proj', updated=1_000),
        _row('b', '', 'C:\\proj', updated=2_000),
    ])
    got = codex.projects(home)
    assert len(got) == 1
    assert got[0][1] == 'C:\\proj'


def test_real_cwd_strips_prefix_and_keeps_unc():
    """codex.py:71-80: `\\\\?\\` is dropped, `\\\\?\\UNC\\` becomes `\\\\`, and
    a missing value is an empty string."""
    assert codex.real_cwd('\\\\?\\C:\\proj') == 'C:\\proj'
    assert codex.real_cwd('\\\\?\\UNC\\srv\\share\\x') == '\\\\srv\\share\\x'
    assert codex.real_cwd('  C:\\p  ') == 'C:\\p'
    assert codex.real_cwd(None) == ''


def test_session_id_is_only_a_query_parameter(home, tmp_path):
    """codex.py:151-157: the session id is bound as an SQL parameter, never
    joined into a path. Traversal, separators, device names and an embedded NUL
    match no row and open nothing (iter_json is never called)."""
    real = str(tmp_path / 'sessions' / 'real.jsonl')
    _db(home, [_row('real-sid', real, str(tmp_path / 'proj'))])
    folder = _folder(home, str(tmp_path / 'proj'))
    seen = []
    orig = codex._t.iter_json
    codex._t.iter_json = lambda p, **kw: seen.append(p) or iter(())
    try:
        for sid in ('../../secret', 'a/b', 'CON', 'NUL', 'aux.txt', 'a\x00b', ''):
            assert codex.transcript_path(folder, sid) == ''
        assert codex.transcript_path(folder, 'real-sid') == real
    finally:
        codex._t.iter_json = orig
    assert seen == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:146 and codex.py:172 '
                          'open the index rollout_path with no containment under '
                          'the Codex home; a path outside it is read and counted')
def test_rollout_outside_home_is_not_opened(home, tmp_path):
    """codex.py:146 hands `rollout_path` from the index straight to _count
    (codex.py:172), which opens it. The index belongs to Codex and the
    transcripts live under $CODEX_HOME/sessions (module docstring, lines 13-14),
    so a rollout path outside the home should not be read. The probe puts two
    valid turns in a file outside the home and expects a count of 0."""
    outside = tmp_path / 'elsewhere' / 'r.jsonl'
    _write(str(outside), [_msg('user_message'), _msg('agent_message')])
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', str(outside), cwd)])
    assert codex.scan(_folder(home, cwd))[0][3] == 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:146 and codex.py:172 '
                          'pass a device-name rollout_path to the opener; '
                          'on Windows an open of CON or NUL reads a console or '
                          'the null device rather than a rollout')
def test_device_name_rollout_path_is_not_opened(home, tmp_path):
    """Device names are the case containment must catch: on Windows a relative
    `CON` or `NUL` is a device, not a file under the home. A spy on
    iter_json records each path that reaches the opener, so nothing real is
    opened. Every opened path must sit under the home."""
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('d1', 'NUL', cwd, updated=2_000),
               _row('d2', 'CON', cwd, updated=1_000)])
    seen = []
    orig = codex._t.iter_json
    codex._t.iter_json = lambda p, **kw: seen.append(p) or iter(())
    try:
        codex.scan(_folder(home, cwd))
    finally:
        codex._t.iter_json = orig
    assert all(_inside(p, home) for p in seen)


def test_spy_sees_the_in_home_rollout_path(home, tmp_path):
    """Control for the device-name probe: the spy receives the rollout path
    the code opens, and a path under the home is accepted by the containment
    check, so the xfail above fails for the source and not for the spy."""
    inside = os.path.join(home, 'sessions', '2026', '09', '14', 'r.jsonl')
    cwd = str(tmp_path / 'proj')
    _db(home, [_row('s1', inside, cwd)])
    seen = []
    orig = codex._t.iter_json
    codex._t.iter_json = lambda p, **kw: seen.append(p) or iter(())
    try:
        codex.scan(_folder(home, cwd))
    finally:
        codex._t.iter_json = orig
    assert seen == [inside] and _inside(inside, home)


# --- launch argv: codex.py:281-330 --------------------------------------

@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:297 and codex.py:299 '
                          'put the session id into argv unvalidated, so an '
                          'option-shaped id reaches codex as an option; '
                          'codex.py:612-620 validates the same kind of value at '
                          'the sink for mcp remove')
def test_launch_argv_option_shaped_session_id_is_not_an_option():
    """A session id that starts with a dash is an option to the codex binary.
    codex.py:612-620 refuses option-shaped names at the sink ("the argv-list
    form stops a shell, and this stops the name being an option"), and the
    resume id deserves the same. The probe expects '--help' not to appear."""
    args = codex.launch_argv('codex', 'resume:--help', {}, None)
    assert '--help' not in args


def test_launch_argv_shapes_and_permission_translation():
    """codex.py:293-330: the resume, continue and fork verbs, the model, effort
    as a config key, Codex-native policies passed through, a Claude mode
    translated, a Claude mode with no Codex equivalent dropped (codex.py:341-344,
    315-317), sandbox, add-dir, cwd, and the prompt last."""
    assert codex.launch_argv('codex', 'continue', {}, None) == ['codex', 'resume', '--last']
    assert codex.launch_argv('codex', 'fork:abc', {}, None) == ['codex', 'fork', 'abc']
    full = codex.launch_argv('codex', 'new', {
        'model': 'm', 'effort': 'high', 'perm': 'bypassPermissions',
        'sandbox': 'workspace-write', 'add_dirs': ['d1'], 'prompt': 'hi'},
        'C:\\w')
    assert full[1:] == ['-m', 'm', '-c', 'model_reasoning_effort=high', '-a', 'never',
                        '-s', 'workspace-write', '--add-dir', 'd1', '-C', 'C:\\w', 'hi']
    assert '-a' not in codex.launch_argv('codex', 'new', {'perm': 'plan'}, None)
    assert codex.launch_argv('codex', 'new', {'perm': 'untrusted'}, None)[1:] == [
        '-a', 'untrusted']


# --- config.toml: codex.py:689-708 --------------------------------------

def test_config_model_crlf_top_level_wins_over_profile(home):
    """codex.py:706 cuts at the first '\\n[', which also matches '\\r\\n[' in a
    CRLF file, so the top-level model is read and the profile's is not
    (codex.py:707 comment: a profile model is not what a bare run uses)."""
    with open(os.path.join(home, 'config.toml'), 'wb') as f:
        f.write(b'model = "gpt-a"\r\n[profiles.x]\r\nmodel = "gpt-b"\r\n')
    assert codex.models(home) == ['gpt-a']


@pytest.mark.parametrize('text', [
    'model = 5\n',
    'model = ["x"]\n',
    'model = ""\n',
    '# model = "x"\n',
    'modelx = "x"\n',
])
def test_config_model_wrong_shapes_read_as_no_model(home, text):
    """codex.py:707 needs a quoted, non-empty string on a line that starts with
    the key. A number, an array, an empty string, a comment or a longer key
    name gives no model, and models() returns []."""
    with open(os.path.join(home, 'config.toml'), 'w', encoding='utf-8') as f:
        f.write(text)
    assert codex.models(home) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:706 splits on \'\\n[\', '
                          'so a file that opens with a section header is not '
                          'split and a profile model is read as the top-level '
                          'default')
def test_config_model_file_opening_with_a_section_is_not_top_level(home):
    """TOML puts every top-level key before the first section, so a file that
    starts with `[profiles.p]` has no top-level model at all. The split at
    codex.py:706 misses that because there is no newline before the first '[',
    and the profile's model is returned as the default."""
    with open(os.path.join(home, 'config.toml'), 'w', encoding='utf-8') as f:
        f.write('[profiles.p]\nmodel = "x"\n')
    assert codex.models(home) == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:699-707 reads with '
                          "encoding='utf-8' and no BOM strip, and the regex at "
                          'codex.py:707 starts with \\s*, which does not match '
                          'U+FEFF; a BOM-prefixed config.toml loses its model')
def test_config_model_with_bom_is_read(home):
    """A Windows editor can write config.toml with a UTF-8 BOM. The TOML spec
    lets a reader skip it, and this file is written by Codex on Windows, so the
    default model should still be found."""
    with open(os.path.join(home, 'config.toml'), 'wb') as f:
        f.write(b'\xef\xbb\xbfmodel = "gpt-x"\n')
    assert codex.models(home) == ['gpt-x']


def test_config_model_only_first_64k_is_read(home):
    """codex.py:701 reads at most 65536 characters, so a model that sits past
    that point is not seen. Pins the bound."""
    with open(os.path.join(home, 'config.toml'), 'w', encoding='utf-8') as f:
        f.write('x = 1\ny = "' + 'a' * 70000 + '"\nmodel = "late"\n')
    assert codex.models(home) == []


def test_config_path_that_is_a_directory_gives_no_model(home):
    """codex.py:699-703: an OSError on open (here config.toml is a directory)
    returns '' and models() still answers from the index, which is empty."""
    os.makedirs(os.path.join(home, 'config.toml'))
    assert codex.models(home) == []


def test_models_index_recency_then_config_default_first(home, tmp_path):
    """codex.py:364-372: models come newest use first, blanks and repeats are
    dropped, and the config default is inserted at the front."""
    with open(os.path.join(home, 'config.toml'), 'w', encoding='utf-8') as f:
        f.write('model = "cfg"\n')
    cwd = str(tmp_path / 'proj')
    _db(home, [
        _row('a', '', cwd, updated=1, model='old'),
        _row('b', '', cwd, updated=5, model='new'),
        _row('c', '', cwd, updated=3, model=None),
        _row('d', '', cwd, updated=4, model='  '),
    ])
    assert codex.models(home) == ['cfg', 'new', 'old']


# --- MCP list and remove: codex.py:563-632 -------------------------------

def test_mcp_list_drops_env_values_and_keeps_keys(monkeypatch, home):
    """codex.py:597-604: env values never leave the function, only the sorted
    keys do. The CLI is faked, so no process runs."""
    calls = []
    payload = json.dumps([{'name': 'ctx', 'enabled': True, 'disabled_reason': None,
                           'transport': {'type': 'stdio', 'command': 'npx',
                                         'args': ['-y', 'x'],
                                         'env': {'API_KEY': 'sekrit-value', 'A': '1'}}}])
    _fake_codex(monkeypatch, stdout=payload, calls=calls)
    out = codex.mcp_list(home)
    assert calls == [['codex-fake', 'mcp', 'list', '--json']]
    assert out == [{'name': 'ctx', 'enabled': True, 'why': '', 'kind': 'stdio',
                    'command': 'npx', 'args': ['-y', 'x'], 'env_keys': ['A', 'API_KEY']}]
    assert 'sekrit-value' not in repr(out)


@pytest.mark.parametrize('stdout, rc', [
    ('not json', 0),
    ('{"a": 1}', 0),
    ('[]', 1),
])
def test_mcp_list_non_json_non_list_or_failed_is_empty(monkeypatch, home, stdout, rc):
    """codex.py:586-594: a nonzero exit, unparseable output, or a non-list
    result gives []."""
    _fake_codex(monkeypatch, stdout=stdout, returncode=rc)
    assert codex.mcp_list(home) == []


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/codex.py:596 calls .get on the '
                          'transport without a dict check; a row whose transport '
                          'is a string raises AttributeError and empties the list '
                          'of every other server too')
def test_mcp_list_non_dict_transport_does_not_raise(monkeypatch, home):
    """Rows are checked as dicts (codex.py:594), but the transport inside one
    row is not. A string transport is a shape the CLI should not emit, and the
    other servers in the same listing must still come back."""
    _fake_codex(monkeypatch, stdout=json.dumps([
        {'name': 'bad', 'transport': 'stdio'},
        {'name': 'ok', 'transport': {'type': 'stdio', 'command': 'c'}},
    ]))
    out = codex.mcp_list(home)
    assert [r['name'] for r in out] == ['bad', 'ok']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:603 calls list() on '
                          'args, so a string args value splits into characters '
                          'instead of being kept as one argument')
def test_mcp_list_string_args_stay_one_argument(monkeypatch, home):
    """A string where a list of arguments belongs must not be split into single
    characters, because that is a different command line from the one codex
    would run."""
    _fake_codex(monkeypatch, stdout=json.dumps([
        {'name': 'a', 'transport': {'type': 'stdio', 'command': 'c', 'args': 'abc'}}]))
    assert codex.mcp_list(home)[0]['args'] == ['abc']


def test_mcp_remove_refuses_option_and_separator_names(monkeypatch, home):
    """codex.py:620-621: a name that starts with a dash, a path separator, a
    space, an empty value, or runs past 64 characters is refused before the
    CLI runs. A valid name is passed through after `--`."""
    calls = []
    _fake_codex(monkeypatch, calls=calls)
    for bad in ('--force', '-x', '../evil', 'a/b', 'a b', '', 'x' * 65):
        ok, msg = codex.mcp_remove(bad, home)
        assert ok is False and msg.startswith('not a server name')
    assert calls == []
    ok, _ = codex.mcp_remove('x' * 64, home)
    assert ok is True and calls == [['codex-fake', 'mcp', 'remove', '--', 'x' * 64]]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:612 and codex.py:620 '
                          'use re.match with $, which also matches before a '
                          'trailing newline, so "name\\n" passes validation and '
                          'reaches the CLI')
def test_mcp_remove_name_with_trailing_newline_is_refused(monkeypatch, home):
    """The validation exists so a wire value cannot reach the CLI as a name it
    was not meant to be. A trailing newline is not a name character, so the
    name must be refused before the CLI runs."""
    calls = []
    _fake_codex(monkeypatch, calls=calls)
    ok, _ = codex.mcp_remove('good\n', home)
    assert ok is False
    assert calls == []


# --- rate limits: codex.py:406-483 --------------------------------------

def _rate_home(home):
    return os.path.join(home, 'sessions', '2026', '11', '14')


def test_rate_limits_string_numbers_and_last_record_wins(home):
    """codex.py:419-435 accepts numeric strings (float and int conversion), and
    codex.py:479-482 keeps the LAST rate_limits record. The label comes from the
    window length: 10080 minutes is weekly, 300 is session."""
    _write(os.path.join(_rate_home(home), 'r.jsonl'), [
        _rec('event_msg', {'type': 'token_count', 'rate_limits': {
            'primary': {'used_percent': '42.5', 'window_minutes': '300'}}}),
        _rec('event_msg', {'type': 'token_count', 'rate_limits': {
            'primary': {'used_percent': 10, 'window_minutes': 10080,
                        'resets_at': '2026-11-20T00:00:00Z'},
            'secondary': {'used_percent': '5', 'window_minutes': 300}}}),
    ])
    assert codex.rate_limits(home) == [
        ('weekly', 10.0, '2026-11-20T00:00:00Z'), ('session', 5.0, '')]


def test_rate_limits_non_dict_window_is_ignored(home):
    """codex.py:420-421 and codex.py:479-480: a window that is not a dict is
    dropped and the other one is kept."""
    _write(os.path.join(_rate_home(home), 'r.jsonl'), [
        _rec('event_msg', {'type': 'token_count', 'rate_limits': {
            'primary': 'x', 'secondary': {'used_percent': 3, 'window_minutes': 300}}}),
    ])
    assert codex.rate_limits(home) == [('session', 3.0, '')]


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/codex.py:426 clamps NaN to 0.0 '
                          '(max(0.0, min(nan, 100.0)) is 0.0), so an unknown '
                          'percentage renders as an empty bar; codex.py:447-450 '
                          'says no recorded value must not look like 0% used')
def test_rate_limits_nan_percent_is_not_zero_percent(home):
    """json.loads accepts a bare NaN. A window whose used_percent is NaN has no
    known value, and the docstring at codex.py:447-450 says that must not be
    reported as 0% used. The probe expects no 0.0 window."""
    p = os.path.join(_rate_home(home), 'r.jsonl')
    _write(p, [
        '{"timestamp": "%s", "type": "event_msg", "payload": {"type": "token_count", '
        '"rate_limits": {"primary": {"used_percent": NaN, "window_minutes": 300}}}}' % TS,
    ])
    got = codex.rate_limits(home)
    assert not any(pct == 0.0 for _label, pct, _r in got)


def test_rate_limits_newest_rollout_by_mtime(home):
    """codex.py:457-467 picks the rollout with the newest mtime, not the one
    sorted first by name."""
    older = _write(os.path.join(_rate_home(home), 'a.jsonl'), [
        _rec('event_msg', {'type': 'token_count', 'rate_limits': {
            'primary': {'used_percent': 1, 'window_minutes': 300}}})])
    newer = _write(os.path.join(_rate_home(home), 'b.jsonl'), [
        _rec('event_msg', {'type': 'token_count', 'rate_limits': {
            'primary': {'used_percent': 9, 'window_minutes': 300}}})])
    os.utime(older, (1_800_000_000, 1_800_000_000))
    os.utime(newer, (1_900_000_000, 1_900_000_000))
    assert codex.rate_limits(home) == [('session', 9.0, '')]
    os.utime(older, (1_950_000_000, 1_950_000_000))
    assert codex.rate_limits(home) == [('session', 1.0, '')]


def test_rate_limits_without_sessions_dir_is_empty(home):
    """codex.py:454-456 and codex.py:468-469: no sessions folder, or no rollout
    in it, answers [] (the caller shows "no data", not 0%)."""
    assert codex.rate_limits(home) == []
    os.makedirs(os.path.join(home, 'sessions'))
    assert codex.rate_limits(home) == []
