"""Probes for claude_sessions/pi.py that no existing test pins.

Source leaned on: pi.py:38-52 (_dirs), 55-71 (_files), 74-93 (header, _sid),
96-120 (_cwd_of, projects), 130-172 (_home_of, _dir_for, scan, transcript_path),
175-204 (_text, _turn), 207-268 (fold), 271-306 (launch_argv), 309-320
(headless_argv), 357-395 (_declared_models, _model_entries, _declared_contexts),
398-513 (_list_models, configured), 542-629 (_data_dir, catalogue), 632-663
(auth_state), 666-682 (doctor); transcripts.py:21-62 (iter_json).

Every pi home is under tmp_path. harnesses.home_dir and harnesses.exe are
replaced, and proc.run raises unless a probe installs a fake, so no probe can
reach the real CLI or a real home.
"""

import builtins
import json
import math
import os
from types import SimpleNamespace

import pytest

from claude_sessions import harnesses, paths, pi, proc, transcripts

TS = '2026-09-14T21:38:00.000Z'


def _hdr(sid, cwd):
    return json.dumps({'type': 'session', 'id': sid, 'cwd': cwd, 'version': 3,
                       'timestamp': TS})


def _user(text):
    return json.dumps({'type': 'message', 'timestamp': TS,
                       'message': {'role': 'user', 'content': text}})


def _asst(model='m-a', usage=None):
    u = usage if usage is not None else {'input': 3, 'output': 2,
                                         'cacheRead': 1, 'cacheWrite': 0}
    return json.dumps({'type': 'message', 'timestamp': TS,
                       'message': {'role': 'assistant', 'model': model, 'usage': u}})


def _state():
    return {'preview': '', 'count': 0, 'title': '', 'usage_by_model': {},
            'models': [], 'first_ts': None, 'last_ts': None, 'branch': '',
            'cwd': '', 'api_errors': 0, 'headless': False}


def _session(home, dirname, fname, lines, eol='\n', bom=False):
    d = os.path.join(home, 'sessions', dirname)
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, fname)
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(('﻿' if bom else '') + eol.join(lines) + eol)
    return p


def _fname(uid):
    return '2026-09-14T21-38-00-000Z_%s.jsonl' % uid


def _folder(home, cwd):
    return os.path.join(home, 'projects', paths.encode_component(cwd))


def _models_json(home, text):
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, 'models.json'), 'w', encoding='utf-8',
              newline='') as f:
        f.write(text)


def _auth_json(home, text):
    os.makedirs(home, exist_ok=True)
    with open(os.path.join(home, 'auth.json'), 'w', encoding='utf-8') as f:
        f.write(text)


@pytest.fixture
def pihome(tmp_path, monkeypatch):
    home = tmp_path / 'pi-home'
    home.mkdir()
    bindir = tmp_path / 'bin'
    bindir.mkdir()
    exe = bindir / 'pi'
    exe.write_text('shim', encoding='utf-8')
    monkeypatch.setattr(harnesses, 'home_dir', lambda hid=None: str(home))
    monkeypatch.setattr(harnesses, 'exe', lambda hid=None: str(exe))
    monkeypatch.setattr(pi, '_CONFIGURED', {})
    monkeypatch.setattr(pi, '_CAT', {})

    def no_spawn(*a, **k):
        raise AssertionError('pi probe must not spawn a process: %r' % (a[:1],))
    monkeypatch.setattr(proc, 'run', no_spawn)
    return SimpleNamespace(home=str(home), bin=str(bindir), exe=str(exe),
                           tmp=str(tmp_path))


@pytest.fixture
def opened(monkeypatch):
    """Records every file `transcripts.iter_json` opens and the length of each
    line it yields, so a probe can prove how much of a file was read."""
    real_open = builtins.open
    log = []

    class _Counting:
        def __init__(self, fh, rec):
            self._fh = fh
            self._rec = rec

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._fh.close()
            return False

        def __iter__(self):
            for line in self._fh:
                self._rec.append(len(line))
                yield line

    def fake_open(path, *a, **k):
        rec = []
        log.append((str(path), rec))
        return _Counting(real_open(path, *a, **k), rec)

    monkeypatch.setattr(transcripts, 'open', fake_open, raising=False)
    return log


# ── malformed and truncated lines ────────────────────────────────────────────

def test_truncated_garbage_and_non_object_lines_are_skipped_and_the_rest_counted(pihome):
    """pi.py:159-161 (scan over prefiltered lines) and 186-204 (_turn).
    transcripts.py:49-62 drops a line that will not parse, one that is blank,
    and one that is not an object. The truncated assistant line passes the
    `"message"` prefilter, so it is the parse failure that drops it.
    """
    cwd = os.path.join(pihome.tmp, 'alpha')
    _session(pihome.home, '--alpha--', _fname('u1'), [
        _hdr('s1', cwd),
        _user('first'),
        '{"type":"message","message":{"role":"assistant","content":[{"type":"te',
        '[1,2]',
        'null',
        '"just a string"',
        '',
        _user('second'),
    ])
    got = pi.scan(_folder(pihome.home, cwd))
    assert [(sid, preview, count) for _m, sid, preview, count in got] == [
        ('s1', 'second', 2)]


def test_crlf_and_blank_lines_read_the_same_as_lf(pihome):
    """pi.py:74-82 (header) and 159-161 (scan). transcripts.py:48 strips the
    trailing CR from each line, and the blank line is skipped at :49-50.
    """
    cwd = os.path.join(pihome.tmp, 'crlf')
    lines = [_hdr('s2', cwd), '', _user('hello'), _asst(), _user('bye')]
    _session(pihome.home, '--crlf--', _fname('c1'), lines, eol='\r\n')
    got = pi.scan(_folder(pihome.home, cwd))
    assert [(sid, preview, count) for _m, sid, preview, count in got] == [
        ('s2', 'bye', 3)]
    assert pi.header(os.path.join(pihome.home, 'sessions', '--crlf--',
                                  _fname('c1'))).get('id') == 's2'


def test_bom_on_the_first_line_is_stripped_before_the_header_is_read(pihome):
    """pi.py:74-93. The header's id must win over the uuid in the file name,
    which proves the BOM did not turn the header into an unreadable line and
    send _sid to its fallback. transcripts.py:48 is the strip.
    """
    cwd = os.path.join(pihome.tmp, 'bom')
    _session(pihome.home, '--bom--', _fname('fileuuid'),
             [_hdr('real-id', cwd), _user('hi')], bom=True)
    got = pi.scan(_folder(pihome.home, cwd))
    assert [sid for _m, sid, _p, _c in got] == ['real-id']


@pytest.mark.parametrize('id_line', [
    '{"type":"session","cwd":"%s","version":3}',
    '{"type":"session","id":"   ","cwd":"%s","version":3}',
])
def test_a_missing_or_blank_header_id_falls_back_to_the_file_name(pihome, id_line):
    """pi.py:85-93. A header with no usable id answers the uuid half of the
    file name, and the same value is what transcript_path matches on.
    """
    cwd = os.path.join(pihome.tmp, 'noid')
    _session(pihome.home, '--noid--', _fname('uuid-from-name'),
             [id_line % cwd.replace('\\', '\\\\'), _user('x')])
    got = pi.scan(_folder(pihome.home, cwd))
    assert [sid for _m, sid, _p, _c in got] == ['uuid-from-name']
    assert pi.transcript_path(_folder(pihome.home, cwd), 'uuid-from-name') != ''


# ── wrong types in records ───────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/pi.py:197 _turn calls m.get on a '
                          'non-dict message, so one bad record aborts scan; '
                          'transcripts.py:8-9 says a transcript must never raise')
def test_a_string_message_does_not_abort_the_scan(pihome):
    """pi.py:195-200 (_turn) through scan at :159-160. A `"message"` that is a
    string is a malformed record. The reader should skip it and count the rest.
    """
    cwd = os.path.join(pihome.tmp, 'strmsg')
    _session(pihome.home, '--strmsg--', _fname('s'), [
        _hdr('s3', cwd),
        '{"type":"message","message":"just text"}',
        _user('ok'),
    ])
    got = pi.scan(_folder(pihome.home, cwd))
    assert got[0][3] == 1


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/pi.py:183-184 joins a text block '
                          'whose text is not a string, so TypeError aborts scan')
def test_a_numeric_text_block_does_not_abort_the_scan(pihome):
    """pi.py:181-185 (_text). The text field is a number, which the block
    shape does not allow. `b.get('text') or ''` passes it through to join.
    """
    cwd = os.path.join(pihome.tmp, 'numtext')
    _session(pihome.home, '--numtext--', _fname('n'), [
        _hdr('s4', cwd),
        json.dumps({'type': 'message', 'message': {'role': 'user', 'content': [
            {'type': 'text', 'text': 5}]}}),
    ])
    got = pi.scan(_folder(pihome.home, cwd))
    assert got[0][3] == 1


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/pi.py:181 iterates content that is '
                          'neither a string nor a list, so TypeError aborts scan')
def test_content_that_is_neither_string_nor_list_does_not_abort_the_scan(pihome):
    """pi.py:178-185 (_text). `content` is documented as a string or a list of
    typed blocks, and a number is neither.
    """
    cwd = os.path.join(pihome.tmp, 'numcontent')
    _session(pihome.home, '--numcontent--', _fname('k'), [
        _hdr('s5', cwd),
        json.dumps({'type': 'message', 'message': {'role': 'user', 'content': 7}}),
    ])
    got = pi.scan(_folder(pihome.home, cwd))
    assert got[0][3] == 1


@pytest.mark.parametrize('bad', [
    '"5"', 'true', 'NaN', '1.5', '-1', '{"n":1}', '[1]',
], ids=['str', 'bool', 'nan', 'float', 'negative', 'object', 'list'])
def test_a_usage_field_that_is_not_a_plain_count_banks_nothing_and_still_counts_the_turn(bad):
    """pi.py:254-268 (fold). The four counters are banked all or none. A str,
    a bool, NaN (json.loads accepts it), a float, a negative, an object or a
    list must leave usage_by_model empty, while the turn still counts (:242).
    """
    raw = ('{"type":"message","message":{"role":"assistant","model":"m-x",'
           '"usage":{"input":%s,"output":1,"cacheRead":0,"cacheWrite":0}}}' % bad)
    s = _state()
    pi.fold(json.loads(raw), s)
    assert s['usage_by_model'] == {}
    assert s['count'] == 1


def test_a_good_usage_block_after_a_bad_one_is_banked_once():
    """pi.py:254-268. The bad record leaves no partial row, and the next good
    record for the same model banks exactly its own counts.
    """
    s = _state()
    pi.fold(json.loads(_asst(usage={'input': True, 'output': 1,
                                    'cacheRead': 0, 'cacheWrite': 0})), s)
    pi.fold(json.loads(_asst(usage={'input': 4, 'output': 2,
                                    'cacheRead': 0, 'cacheWrite': 0})), s)
    assert s['usage_by_model'] == {'m-a': {'in': 4, 'out': 2,
                                            'cache_read': 0, 'cache_create': 0}}


@pytest.mark.parametrize('ts', [5, None, 'not a date', ['2026']])
def test_a_timestamp_of_the_wrong_type_moves_no_bounds(ts):
    """pi.py:215-221. Only a string that parses moves first_ts and last_ts.
    """
    s = _state()
    pi.fold({'type': 'session', 'cwd': '/x', 'timestamp': ts}, s)
    assert s['first_ts'] is None and s['last_ts'] is None


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/pi.py:99 calls .strip() on a '
                          'non-string cwd, so projects() raises and every other '
                          'project is lost')
def test_a_non_string_cwd_does_not_hide_the_other_projects(pihome):
    """pi.py:96-102 (_cwd_of) through projects at :113. A header whose cwd is a
    number is a bad record in one directory. The sibling directory must still
    be listed.
    """
    good = os.path.join(pihome.tmp, 'good')
    _session(pihome.home, '--bad--', _fname('b1'), [_hdr('b', 5), _user('x')])
    _session(pihome.home, '--good--', _fname('g1'), [_hdr('g', good), _user('y')])
    encs = [e for _m, _p, e in pi.projects(pihome.home)]
    assert paths.encode_component(good) in encs


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/pi.py:88 calls .strip() on a '
                          'non-string header id, so scan raises')
def test_a_non_string_header_id_does_not_abort_the_scan(pihome):
    """pi.py:85-93 (_sid), reached from scan at :161. A numeric id is a malformed
    header. The session should still be listed under its file-name fallback,
    as a truncated header is (pi.py:91-93).
    """
    cwd = os.path.join(pihome.tmp, 'numid')
    _session(pihome.home, '--numid--', _fname('nid-uuid'), [_hdr(123, cwd), _user('x')])
    got = pi.scan(_folder(pihome.home, cwd))
    assert len(got) == 1


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='defect: claude_sessions/pi.py:263 uses a list model as a dict '
                          'key when a usage block follows it, so fold raises TypeError')
def test_a_list_model_with_usage_does_not_raise_in_fold(pihome):
    """pi.py:244-263 (fold). `model` is documented as an id string. A list in
    that field must not crash the fold, since the usage key is the model.
    """
    s = _state()
    raw = ('{"type":"message","message":{"role":"assistant","model":["x"],'
           '"usage":{"input":1,"output":1,"cacheRead":0,"cacheWrite":0}}}')
    pi.fold(json.loads(raw), s)


# ── containment: what the store may and may not point at ─────────────────────

def test_only_wrapped_directories_under_sessions_are_projects(pihome):
    """pi.py:38-52 (_dirs) and 105-120 (projects). A plain file named like a
    wrapper, a directory without the wrapper, and a file inside a wrapper all
    stay out. Only the wrapped directory with a real cwd is a project.
    """
    cwd = os.path.join(pihome.tmp, 'wrapped')
    _session(pihome.home, '--wrapped--', _fname('w'), [_hdr('w', cwd), _user('x')])
    _session(pihome.home, 'unwrapped', _fname('u'), [_hdr('u', cwd + '-other'), _user('x')])
    os.makedirs(os.path.join(pihome.home, 'sessions'), exist_ok=True)
    with open(os.path.join(pihome.home, 'sessions', '--file--'), 'w',
              encoding='utf-8') as f:
        f.write(_hdr('f', cwd + '-file'))
    got = pi.projects(pihome.home)
    assert [enc for _m, _p, enc in got] == [paths.encode_component(cwd)]


def test_a_sidecar_folder_reads_only_the_home_it_sits_in(pihome):
    """pi.py:130-144 (_home_of, _dir_for). The home is derived from the folder,
    so a sidecar folder under home A never returns a session that lives in
    home B, even for the same working directory.
    """
    cwd = os.path.join(pihome.tmp, 'shared')
    other = os.path.join(pihome.tmp, 'other-home')
    _session(other, '--shared--', _fname('oth'), [_hdr('other-sid', cwd), _user('b')])
    _session(pihome.home, '--shared--', _fname('mine'), [_hdr('mine-sid', cwd), _user('a')])
    got = pi.scan(_folder(pihome.home, cwd))
    assert [sid for _m, sid, _p, _c in got] == ['mine-sid']
    assert pi.transcript_path(_folder(pihome.home, cwd), 'other-sid') == ''


@pytest.mark.parametrize('sid', [
    '../outside/x', '..\\outside\\x', '/etc/passwd', 'CON', 'NUL', 'x.jsonl', '',
])
def test_transcript_path_never_turns_an_id_into_a_path(pihome, sid):
    """pi.py:165-172 (transcript_path) matches on the header's id (:170), and
    never joins the caller's string into a path. A separator, a traversal, a
    device name or an empty id must answer '' and open nothing.
    """
    cwd = os.path.join(pihome.tmp, 'trav')
    outside = os.path.join(pihome.tmp, 'outside')
    os.makedirs(outside, exist_ok=True)
    with open(os.path.join(outside, 'x.jsonl'), 'w', encoding='utf-8') as f:
        f.write(_hdr('x', cwd) + '\n')
    _session(pihome.home, '--trav--', _fname('t1'), [_hdr('t1', cwd), _user('z')])
    assert pi.transcript_path(_folder(pihome.home, cwd), sid) == ''


def test_a_header_id_with_separators_resolves_to_a_file_inside_its_own_directory(pihome):
    """pi.py:165-172. An id that contains separators is matched as text, so the
    answer is the real file listed in the session directory, never a path the
    id itself built.
    """
    cwd = os.path.join(pihome.tmp, 'sep')
    p = _session(pihome.home, '--sep--', _fname('s1'), [_hdr('a/../b', cwd), _user('q')])
    got = pi.transcript_path(_folder(pihome.home, cwd), 'a/../b')
    assert os.path.normcase(got) == os.path.normcase(p)


def test_a_device_name_as_header_id_is_listed_and_found_as_plain_text(pihome):
    """pi.py:85-93 and 165-172. A session id that is a Windows device name is
    just a string. The file is listed and found, and nothing is opened by that
    name.
    """
    cwd = os.path.join(pihome.tmp, 'dev')
    p = _session(pihome.home, '--dev--', _fname('d1'), [_hdr('NUL', cwd), _user('q')])
    folder = _folder(pihome.home, cwd)
    assert [sid for _m, sid, _p, _c in pi.scan(folder)] == ['NUL']
    assert os.path.normcase(pi.transcript_path(folder, 'NUL')) == os.path.normcase(p)


# ── option-shaped ids and values reaching argv ───────────────────────────────

@pytest.mark.parametrize('choice, opts, flag, value', [
    ('resume:--help', {}, '--session', '--help'),
    ('resume:-c', {}, '--session', '-c'),
    ('resume-named::-z::name', {}, '--session', '-z'),
    ('fork:--no-session', {}, '--fork', '--no-session'),
    ('new', {'model': '--no-session'}, '--model', '--no-session'),
    ('new', {'name': '-x'}, '-n', '-x'),
    ('new', {'system_prompt_file': '--help'}, '--append-system-prompt', '--help'),
])
def test_an_option_shaped_value_stays_the_argument_of_its_own_flag(pihome, choice, opts, flag, value):
    """pi.py:280-303 (launch_argv). Each value is emitted as the token after
    its flag, once, and never as a separate option. pi.py:284, 286, 288, 290,
    297 and 303 are the pairs. Whether pi's own parser reads a leading dash
    as a value is not verified here; this pins only that archeus emits the
    pair.
    """
    argv = pi.launch_argv(pihome.exe, choice, opts, pihome.home)
    assert argv[argv.index(flag) + 1] == value
    assert argv.count(value) == 1


@pytest.mark.parametrize('effort, kept', [
    ('ultra', False), (['high'], False), (None, False), ('max', True), ('low', True),
])
def test_an_effort_pi_does_not_have_is_dropped_and_a_bad_type_does_not_raise(pihome, effort, kept):
    """pi.py:294-295 with THINKING at :326. An effort outside the levels, or of
    a non-string type, is dropped rather than rounded or raised.
    """
    argv = pi.launch_argv(pihome.exe, 'new', {'effort': effort}, pihome.home)
    assert ('--thinking' in argv) is kept


def test_headless_no_tools_is_the_bare_fence_and_no_read_tools(pihome):
    """pi.py:309-320 (headless_argv). With no_tools the argv carries
    --no-tools and --no-extensions and no --tools list, so no read tool is
    left on.
    """
    argv = pi.headless_argv(pihome.exe, model='openai/gpt-x', no_tools=True)
    assert argv == [pihome.exe, '-p', '--no-session', '--no-tools',
                    '--no-extensions', '--model', 'openai/gpt-x']


# ── config files of the wrong shape ──────────────────────────────────────────

@pytest.mark.parametrize('text', [
    '5', 'null', '"x"', '[]', '{"providers": null}',
    '{"providers": {"p": {"models": "m1"}}}', '{"providers": {"p": "x"}}',
], ids=['number', 'null', 'string', 'array', 'providers-null',
        'models-string', 'provider-string'])
def test_a_models_json_of_the_wrong_shape_declares_nothing(pihome, text):
    """pi.py:357-395. `_model_entries` (:374-379) yields only a dict provider
    with a list of dict models. Every other shape yields no id and no window,
    and does not raise.
    """
    _models_json(pihome.home, text)
    assert pi._declared_models(pihome.home) == []
    assert pi._declared_contexts(pihome.home) == {}


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/pi.py:363-368 opens models.json as '
                          'utf-8, so a BOM stays in the text, json.load raises, and '
                          'the error is swallowed at :366; transcripts.py:48 strips '
                          'the BOM for the same reason')
def test_a_models_json_saved_with_a_bom_still_declares_its_models(pihome):
    """pi.py:357-368. A Windows editor saves UTF-8 with a BOM. The declared
    models should still be read, not silently dropped.
    """
    _models_json(pihome.home, '﻿' + json.dumps(
        {'providers': {'o': {'models': [{'id': 'm1'}]}}}))
    assert pi._declared_models(pihome.home) == ['m1']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/pi.py:363 and :388 open '
                          "os.path.join('', 'models.json'), so an unnamed home reads "
                          './models.json from the working directory; _dirs at :42 '
                          'denies the same input')
def test_an_unnamed_home_reads_no_models_json_from_the_working_directory(pihome, monkeypatch, tmp_path):
    """pi.py:357-368 (_declared_models) reached from models at :351. `_dirs`
    refuses an unnamed home (:41-42), and the declared-models reader must
    refuse it too, not read a models.json that sits beside the process.
    """
    stray = tmp_path / 'cwd'
    stray.mkdir()
    _models_json(str(stray), json.dumps({'providers': {'o': {'models': [{'id': 'stray'}]}}}))
    monkeypatch.chdir(stray)
    assert pi.models('') == []
    assert pi.models(None) == []

def test_a_models_json_saved_with_crlf_declares_its_models(pihome):
    """pi.py:357-368. JSON whitespace includes CR, so CRLF needs no handling.
    """
    _models_json(pihome.home, '{\r\n  "providers": {\r\n    "o": {"models": [{"id": "m1"}]}\r\n  }\r\n}\r\n')
    assert pi._declared_models(pihome.home) == ['m1']


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: claude_sessions/pi.py:651-653 reads auth.json as utf-8 '
                          'with no BOM handling, so a BOM file falls through to '
                          '"missing" at :653 even when it holds a login')
def test_an_auth_json_saved_with_a_bom_counts_as_logged_in(pihome):
    """pi.py:647-653 (auth_state). A login written by a Windows editor with a
    BOM should answer 'ok'.
    """
    _auth_json(pihome.home, '﻿{"anthropic": {"type": "api_key", "key": "k"}}')
    assert pi.auth_state(pihome.home) == 'ok'


@pytest.mark.parametrize('text', ['[]', 'null'])
def test_a_non_object_auth_json_is_not_a_login(pihome, text):
    """pi.py:651-663 (auth_state). An empty list or null is no login, and the
    models.json fallback answers 'missing' when that file is absent.
    """
    _auth_json(pihome.home, text)
    assert pi.auth_state(pihome.home) == 'missing'


def test_catalogue_skips_unreadable_and_non_dict_provider_entries(pihome):
    """pi.py:598-628 (catalogue). One unreadable file, a directory named like a
    provider, a top-level list, a scalar schema field, and a scalar model must
    each be skipped, and the good model kept (:606, :607, :612, :613).
    """
    data_dir = os.path.join(pihome.bin, 'node_modules', '@earendil-works', 'pi-ai',
                            'dist', 'providers', 'data')
    os.makedirs(os.path.join(data_dir, 'dir.json'))
    with open(os.path.join(data_dir, 'broken.json'), 'w', encoding='utf-8') as f:
        f.write('{')
    with open(os.path.join(data_dir, 'list.json'), 'w', encoding='utf-8') as f:
        f.write('[1]')
    with open(os.path.join(data_dir, 'mix.json'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'schema': 2, 'api': {'m-ok': {'name': 'M'}, 'm-bad': 4}}))
    assert [r['id'] for r in pi.catalogue()] == ['mix/m-ok']


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: claude_sessions/pi.py:624 calls .keys() on a '
                          'thinkingLevelMap that is not an object, which raises out of '
                          'catalogue and loses the whole list, not just the one model')
def test_a_model_with_a_non_object_thinking_map_keeps_the_catalogue(pihome):
    """pi.py:617-625 (catalogue). One malformed model in one provider file
    must not empty the catalogue. The model should still be listed with no
    thinking levels.
    """
    data_dir = os.path.join(pihome.bin, 'node_modules', '@earendil-works', 'pi-ai',
                            'dist', 'providers', 'data')
    os.makedirs(data_dir)
    with open(os.path.join(data_dir, 'openai.json'), 'w', encoding='utf-8') as f:
        f.write(json.dumps({'openai-completions': {'gpt-x': {
            'name': 'GPT X', 'contextWindow': 1000, 'thinkingLevelMap': ['high']}}}))
    assert [r['id'] for r in pi.catalogue()] == ['openai/gpt-x']


# ── doctor and the per-home model answer ─────────────────────────────────────

def test_doctor_reads_the_version_and_treats_a_missing_run_as_blank(pihome, monkeypatch):
    """pi.py:666-682 (doctor). A version line is taken from stdout, and a run
    that returns None gives an empty version rather than an error.
    """
    monkeypatch.setattr(proc, 'run', lambda *a, **k: SimpleNamespace(
        stdout='0.85.1\n', stderr='', returncode=0))
    assert pi.doctor(pihome.home)['version'] == '0.85.1'
    monkeypatch.setattr(proc, 'run', lambda *a, **k: None)
    assert pi.doctor(pihome.home)['version'] == ''


@pytest.mark.xfail(strict=True, raises=IndexError,
                   reason='defect: claude_sessions/pi.py:681 takes [0] of the stripped '
                          'stdout, which is empty when pi --version prints only a '
                          'newline, so doctor raises IndexError')
def test_doctor_with_a_blank_version_output_answers_blank(pihome, monkeypatch):
    """pi.py:680-681. `pi --version` that prints only a newline gives no
    version. doctor should answer '' and not raise.
    """
    monkeypatch.setattr(proc, 'run', lambda *a, **k: SimpleNamespace(
        stdout='\n', stderr='', returncode=0))
    assert pi.doctor(pihome.home)['version'] == ''


def test_a_failed_model_discovery_is_retried_only_after_the_ttl(pihome, monkeypatch):
    """pi.py:478-513 (configured) with _FAIL_TTL_S at :418. A failed answer is
    held for the TTL and then asked again. The successful one then stands.
    """
    calls = []
    answers = [SimpleNamespace(returncode=1, stdout='', stderr='boom'),
               SimpleNamespace(returncode=0, stdout=(
                   'provider  model  context\nopenai  gpt-x  1K\n'), stderr='')]

    def run(argv, env=None, timeout=None):
        calls.append(argv)
        return answers.pop(0)
    clock = [1000.0]
    monkeypatch.setattr(proc, 'run', run)
    monkeypatch.setattr(pi, '_now', lambda: clock[0])

    first = pi.configured(pihome.home)
    again = pi.configured(pihome.home)
    assert first['ok'] is False and again['ok'] is False and len(calls) == 1
    clock[0] += pi._FAIL_TTL_S + 1
    later = pi.configured(pihome.home)
    assert later['ok'] is True and len(calls) == 2
    assert [m['id'] for m in later['models']] == ['openai/gpt-x']


def test_the_model_answer_is_kept_per_home(pihome, monkeypatch):
    """pi.py:498-513 (configured). The cache key is the normalised home, so a
    second home never reads the first one's answer, and the first home's
    answer is not spawned again.
    """
    other = os.path.join(pihome.tmp, 'other-pi')
    os.makedirs(other)
    answers = {pihome.home: 'provider  model\na  x\n', other: 'provider  model\nb  y\n'}
    calls = []

    def run(argv, env=None, timeout=None):
        calls.append(env['PI_CODING_AGENT_DIR'])
        return SimpleNamespace(returncode=0, stdout=answers[env['PI_CODING_AGENT_DIR']],
                               stderr='')
    monkeypatch.setattr(proc, 'run', run)
    assert [m['id'] for m in pi.configured(pihome.home)['models']] == ['a/x']
    assert [m['id'] for m in pi.configured(other)['models']] == ['b/y']
    assert [m['id'] for m in pi.configured(pihome.home)['models']] == ['a/x']
    assert calls == [pihome.home, other]


# ── very large files and many sessions read in bounded amounts ───────────────

def test_the_header_read_takes_one_line_of_a_multi_megabyte_session(pihome, opened):
    """pi.py:74-82 (header) with iter_json limit=1 at transcripts.py:21-62.
    The first line is the answer, so a 4 MB session costs one line to read.
    """
    cwd = os.path.join(pihome.tmp, 'big')
    body = [_user('x' * 1000) for _ in range(4000)]
    p = _session(pihome.home, '--big--', _fname('big'), [_hdr('big-sid', cwd)] + body)
    assert pi.header(p).get('id') == 'big-sid'
    read = sum(sum(rec) for path, rec in opened if path == p)
    assert read < 8192


def test_models_reads_at_most_the_25_newest_sessions(pihome, opened):
    """pi.py:335-354 (models) with _MODEL_SCAN at :332. Forty sessions are on
    disk, and only the 25 newest are opened, so the newest model is listed and
    the oldest is not.
    """
    cwd = os.path.join(pihome.tmp, 'many')
    for i in range(40):
        p = _session(pihome.home, '--many--', _fname('m%02d' % i), [
            _hdr('s%d' % i, cwd),
            json.dumps({'type': 'model_change', 'modelId': 'm-%02d' % i})])
        os.utime(p, (1_700_000_000 + i, 1_700_000_000 + i))
    got = pi.models(pihome.home)
    assert got[0] == 'm-39'
    assert 'm-00' not in got
    opened_sessions = [path for path, _rec in opened if path.endswith('.jsonl')]
    assert len(opened_sessions) == pi._MODEL_SCAN


def test_models_reads_no_further_than_the_first_six_lines_of_a_session(pihome):
    """pi.py:343-349 (models), iter_json limit=6 and max_bytes=65536. A model
    change written after line six is outside the bounded read and is not
    listed. The docstring at :329-331 says the change sits a couple of lines in.
    """
    cwd = os.path.join(pihome.tmp, 'late')
    filler = [_user('f') for _ in range(6)]
    _session(pihome.home, '--late--', _fname('late'),
             [_hdr('late', cwd)] + filler + [
                 json.dumps({'type': 'model_change', 'modelId': 'too-late'})])
    assert 'too-late' not in pi.models(pihome.home)
