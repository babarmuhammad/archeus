"""Probes for archeus/harnesses/hook.py, registry.py, sessions.py and sources.py
(T-1937, P20 probe card). Hook stdin that is empty, torn, cp1252, not an object or
carries non-text fields; hook output that could carry control bytes or a secret; a
registry asked for exact, case-variant and unknown ids; session refs that are not
text, are links, or belong to another account; settings sources with hostile shapes.

A correct edge is a plain assertion. A real defect is a strict xfail that names its
file:line. Only tmp_path and monkeypatch are touched: the autouse fixture points
ARCHEUS_HOME at tmp, every take() is given an explicit managed path, and the claude
md walk is switched off, so the real home and ~/.claude are never read. Nothing
spawns, nothing opens a socket, and no real model is called.
"""

import io
import json
import os
import sys
from types import SimpleNamespace

import pytest

from archeus.harnesses import hook, sources
from archeus.harnesses.fake import FakeHarness
from archeus.harnesses.registry import AdapterRegistry
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions, PiSessions, SessionSpec
from claude_sessions import launch as launch_mod
from claude_sessions import paths, pi

EID = 'exe_0' + 'A' * 25
NONCE = 'ab' * 16
TOKEN = 'hook_SECRETTOKEN'
NO_ANSWER = 'Archeus did not answer; denied and halted (fail closed)'
LINE = json.dumps({'type': 'session', 'id': 'real-1'}) + '\n'


@pytest.fixture(autouse=True)
def no_claude_md_walk(monkeypatch):
    # _claude_mds walks every ancestor of workdir, which under tmp_path reaches the
    # user's own home and ~/.claude: no md is read in these probes
    monkeypatch.setattr(sources, '_MDS', ())


@pytest.fixture
def hook_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    monkeypatch.setenv('ARCHEUS_HOOK_ACTIVE', '')
    monkeypatch.delenv('ARCHEUS_HOOK_ACTIVE')
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('ARCHEUS_EXECUTION_ID', EID)
    monkeypatch.setenv('ARCHEUS_HOOK_TOKEN', TOKEN)
    monkeypatch.setattr(hook, 'WAIT_S', 0)
    return home


def _env(home):
    return {'ARCHEUS_HOME': str(home), 'ARCHEUS_EXECUTION_ID': EID, 'ARCHEUS_HOOK_TOKEN': TOKEN}


def _stdin(monkeypatch, raw, encoding='utf-8'):
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(raw), encoding=encoding))


def _request(home, seq=1):
    with open(os.path.join(str(home), 'run', 'exec', EID, 'req', '%d.req.json' % seq),
              encoding='utf-8') as f:
        return json.load(f)


def _core_answer(home, monkeypatch, fields):
    monkeypatch.setattr(os, 'urandom', lambda n: bytes.fromhex(NONCE))
    request = {'token': TOKEN, 'tool': 'Read', 'input': None, 'cwd': None,
               'nonce': NONCE, 'seq': 1}
    res = os.path.join(str(home), 'run', 'exec', EID, 'res')
    os.makedirs(res, exist_ok=True)
    doc = dict({'nonce': NONCE, 'digest': hook.request_digest(request)}, **fields)
    with open(os.path.join(res, '1.res.json'), 'w', encoding='utf-8') as f:
        json.dump(doc, f)


@pytest.mark.parametrize('raw', [b'', b'{"tool_name": "Read"', b'not json at all'],
                         ids=['empty', 'torn', 'not-json'])
def test_empty_torn_or_non_json_stdin_halts_and_asks_nothing(hook_home, monkeypatch, capsys,
                                                             raw):
    _stdin(monkeypatch, raw)
    assert hook.main() == 0
    out = capsys.readouterr()
    assert out.err == ''
    answer = json.loads(out.out)
    assert answer['continue'] is False
    assert answer['hookSpecificOutput']['permissionDecision'] == 'deny'
    assert answer['stopReason'] == 'the Archeus hook failed: JSONDecodeError'
    assert not os.path.exists(os.path.join(str(hook_home), 'run'))


def test_cp1252_bytes_halt_rather_than_decode_into_a_different_call(hook_home, monkeypatch,
                                                                    capsys):
    raw = '{"tool_name": "Read", "tool_input": {"file_path": "café.txt"}}'.encode('cp1252')
    _stdin(monkeypatch, raw)
    hook.main()
    answer = json.loads(capsys.readouterr().out)
    assert answer['stopReason'] == 'the Archeus hook failed: UnicodeDecodeError'
    assert not os.path.exists(os.path.join(str(hook_home), 'run'))


def test_non_text_cwd_and_extra_fields_reach_core_as_given_and_the_rest_is_dropped(
        hook_home):
    payload = {'tool_name': 'Bash', 'tool_input': {'command': 'ls'}, 'cwd': 5,
               'session_id': {'a': 1}, 'transcript_path': ['x']}
    assert hook.run(payload, _env(hook_home)) == ('halt', NO_ANSWER)
    req = _request(hook_home)
    assert (req['tool'], req['cwd']) == ('Bash', 5)
    assert set(req) == {'token', 'tool', 'input', 'cwd', 'nonce', 'seq'}


def test_a_failed_read_never_echoes_its_text_or_the_hook_token(hook_home, monkeypatch, capsys):
    _stdin(monkeypatch, b'{"tool_input": {"command": "curl sk-SECRETKEY123"')
    hook.main()
    out = capsys.readouterr()
    assert 'SECRETKEY' not in out.out + out.err
    assert TOKEN not in out.out + out.err


def test_a_halt_reason_reaches_stdout_as_escaped_json(hook_home, monkeypatch, capsys):
    reason = 'stop\x1b[2J\nnow'
    _core_answer(hook_home, monkeypatch, {'decision': 'halt', 'reason': reason})
    monkeypatch.setattr(hook, 'WAIT_S', 1)
    _stdin(monkeypatch, b'{"tool_name": "Read"}')
    assert hook.main() == 0
    out = capsys.readouterr().out
    assert '\x1b' not in out and '\n' not in out
    assert json.loads(out)['stopReason'] == reason


@pytest.mark.xfail(strict=True, reason="hook.py:91 and 249: a deny's reason goes to stderr "
                   "raw, so ESC and other control bytes from Core's reason reach the user's "
                   "terminal; the halt path escapes the same text through json.dumps")
def test_a_deny_reason_reaches_stderr_without_terminal_control_bytes(hook_home, monkeypatch,
                                                                     capsys):
    _core_answer(hook_home, monkeypatch, {'decision': 'deny', 'reason': 'denied\x1b[2J'})
    monkeypatch.setattr(hook, 'WAIT_S', 1)
    _stdin(monkeypatch, b'{"tool_name": "Read"}')
    hook.main()
    assert '\x1b' not in capsys.readouterr().err


def test_registry_ids_are_exact_and_case_variants_are_separate_entries():
    reg = AdapterRegistry(SimpleNamespace(is_stub=True))
    lower, upper = FakeHarness('fake'), FakeHarness('Fake')
    reg.register(lower)
    reg.register(upper)
    assert reg.get('fake') is lower and reg.get('Fake') is upper
    assert reg.ids() == ['Fake', 'fake']
    with pytest.raises(KeyError):
        reg.get('FAKE')


def test_fake_turns_of_an_empty_session_and_a_folder_named_like_one(archeus_home):
    fake = FakeSessions('f-empty')
    os.makedirs(os.path.join(str(archeus_home), 'fake_sessions', 'f-empty', 'x.jsonl'))
    empty = fake.write('e1', [])
    assert fake.turns(empty, 5) == []
    assert fake.locate('x', '', '') is None


@pytest.mark.xfail(strict=True, reason="sessions.py:81 FakeSessions.path joins the ref with no "
                   "check, so '../../secret' locates a .jsonl outside its own folder; the fake "
                   "is the judge's session double and a real ref must not escape it")
def test_fake_locate_never_reads_outside_its_own_folder(archeus_home):
    os.makedirs(os.path.join(str(archeus_home), 'fake_sessions', 'f-trav'))
    with open(os.path.join(str(archeus_home), 'secret.jsonl'), 'w', encoding='utf-8') as f:
        f.write('{"role": "user", "text": "outside"}\n')
    assert FakeSessions('f-trav').locate('../../secret', '', '') is None


@pytest.mark.xfail(strict=True, reason="sessions.py:156 os.path.basename raises TypeError for a "
                   "ref that is not text; locate's answer for a ref it cannot take is None")
def test_claude_code_locate_answers_none_for_a_ref_that_is_not_text(tmp_path):
    assert ClaudeCodeSessions().locate(5, str(tmp_path / 'cfg'), str(tmp_path / 'work')) is None


@pytest.mark.xfail(strict=True, reason="sessions.py:162-163 ClaudeCodeSessions.locate follows a "
                   "projects/<enc> link to a folder outside the harness home (store.project_folder "
                   "checks only the name); a link outside the home is not that home's session")
def test_claude_code_locate_does_not_follow_a_project_link_out_of_the_home(tmp_path):
    home, cwd, outside = tmp_path / 'cfg', tmp_path / 'work', tmp_path / 'outside'
    for d in (home / 'projects', cwd, outside):
        d.mkdir(parents=True)
    (outside / 'real-1.jsonl').write_text(LINE, encoding='utf-8')
    link = home / 'projects' / paths.encode_component(str(cwd))
    try:
        os.symlink(str(outside), str(link), target_is_directory=True)
    except OSError:
        pytest.skip('this platform cannot make a symlink here')
    assert ClaudeCodeSessions().locate('real-1', str(home), str(cwd)) is None


@pytest.mark.parametrize('ref', ['-x', '--dangerously-skip-permissions'],
                         ids=['short', 'long'])
def test_claude_code_resume_refuses_an_option_shaped_ref(tmp_path, monkeypatch, ref):
    monkeypatch.setattr(launch_mod, 'get_claude_exe', lambda: 'claude-exe')
    spec = SessionSpec('ses_1', str(tmp_path), home=str(tmp_path / 'cfg'), resume_ref=ref)
    with pytest.raises(RuntimeError, match='not a plain session id'):
        ClaudeCodeSessions().launch_argv(spec)


def test_claude_code_keeps_an_option_shaped_opening_after_the_separator(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_mod, 'get_claude_exe', lambda: 'claude-exe')
    spec = SessionSpec('ses_1', str(tmp_path), home=str(tmp_path / 'cfg'),
                       opening='--dangerously-skip-permissions')
    args = ClaudeCodeSessions().launch_argv(spec).argv
    assert args[0] == 'claude-exe'
    assert args[-2:] == ['--', '--dangerously-skip-permissions']


def test_claude_code_model_outside_the_vocabulary_never_reaches_argv(tmp_path, monkeypatch):
    monkeypatch.setattr(launch_mod, 'get_claude_exe', lambda: 'claude-exe')
    spec = SessionSpec('ses_1', str(tmp_path), home=str(tmp_path / 'cfg'),
                       model='--dangerously-skip-permissions')
    try:
        args = ClaudeCodeSessions().launch_argv(spec).argv
    except RuntimeError:
        return
    assert '--dangerously-skip-permissions' not in args


@pytest.fixture
def pi_dir(tmp_path, monkeypatch):
    """pi's session directory for the cwd, the seam pi's own finder reads through."""
    monkeypatch.setattr(pi, '_dir_for', lambda folder: folder if os.path.isdir(folder) else '')
    cwd = tmp_path / 'work'
    cwd.mkdir()
    home = tmp_path / 'pi-home'
    folder = home / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True)
    (folder / 'session-real-1.jsonl').write_text(LINE, encoding='utf-8')
    return str(home), str(cwd)


def test_pi_locate_matches_a_header_id_and_never_a_path(pi_dir):
    home, cwd = pi_dir
    assert PiSessions().locate('real-1', home, cwd).transcript_path.endswith(
        'session-real-1.jsonl')
    assert PiSessions().locate('../real-1', home, cwd) is None
    assert PiSessions().locate('session-real-1', home, cwd) is None


@pytest.mark.parametrize('since', [float('nan'), 10 ** 400], ids=['nan', 'huge-int'])
def test_pi_find_answers_none_for_a_since_that_cannot_be_compared(pi_dir, since):
    home, cwd = pi_dir
    assert PiSessions().find(home, cwd, since) is None


def test_pi_find_names_the_one_session_newer_than_zero(pi_dir):
    home, cwd = pi_dir
    assert PiSessions().find(home, cwd, 0) == 'real-1'


def test_a_session_of_another_account_is_never_found_by_this_one(tmp_path, monkeypatch):
    monkeypatch.setattr(pi, '_dir_for', lambda folder: folder if os.path.isdir(folder) else '')
    cwd = tmp_path / 'work'
    cwd.mkdir()
    home_a, home_b = tmp_path / 'acct-a', tmp_path / 'acct-b'
    folder_b = home_b / 'projects' / paths.encode_component(str(cwd))
    folder_b.mkdir(parents=True)
    (folder_b / 'session-real-1.jsonl').write_text(LINE, encoding='utf-8')
    (folder_b / 'real-1.jsonl').write_text(LINE, encoding='utf-8')
    assert PiSessions().locate('real-1', str(home_a), str(cwd)) is None
    assert PiSessions().find(str(home_a), str(cwd), 0) is None
    assert PiSessions().locate('real-1', str(home_b), str(cwd)) is not None
    assert ClaudeCodeSessions().locate('real-1', str(home_a), str(cwd)) is None
    claude_folder = home_b / 'projects' / paths.encode_component(str(cwd))
    claude_folder.mkdir(parents=True, exist_ok=True)
    (claude_folder / 'real-1.jsonl').write_text(LINE, encoding='utf-8')
    assert ClaudeCodeSessions().locate('real-1', str(home_a), str(cwd)) is None
    assert ClaudeCodeSessions().locate('real-1', str(home_b), str(cwd)) is not None


def test_take_records_only_the_account_home_it_is_given(tmp_path):
    a, b, work = tmp_path / 'acct-a', tmp_path / 'acct-b', tmp_path / 'work'
    for d in (a, b, work):
        d.mkdir()
    (b / 'settings.json').write_text(json.dumps(
        {'hooks': {'PreToolUse': [{'hooks': [{'command': 'b-only.sh'}]}]}}), encoding='utf-8')
    managed = str(tmp_path / 'no-managed.json')

    def hooks(home):
        inv = sources.take(str(home), str(work), (), managed=managed)
        return [i['name'] for i in inv['items'] if i['type'] == 'hook']

    assert hooks(a) == []
    assert hooks(b) == ['PreToolUse: b-only.sh']


@pytest.mark.xfail(strict=True, reason="sources.py:204 plugin_dir iterates a plugin entry with no "
                   "list check, so an entry that is an integer raises TypeError out of plugin_dir "
                   "and take; the list-entry cases are covered, this shape is not")
def test_plugin_dir_answers_none_for_a_plugin_entry_that_is_not_a_list(tmp_path):
    home = tmp_path / 'acct'
    (home / 'plugins').mkdir(parents=True)
    (home / 'plugins' / 'installed_plugins.json').write_text(
        json.dumps({'version': 2, 'plugins': {'pl@m': 5}}), encoding='utf-8')
    assert sources.plugin_dir(str(home), 'pl@m') is None


@pytest.mark.xfail(strict=True, reason="sources.py:418 mcp_config calls .get on mcpServers with no "
                   "object check (_mcp_names makes one), so a non-object mcpServers in "
                   ".claude.json raises AttributeError when the --mcp-config file is built")
def test_mcp_config_answers_empty_when_mcp_servers_is_not_an_object(tmp_path):
    home, work = tmp_path / 'acct', tmp_path / 'work'
    home.mkdir()
    work.mkdir()
    (home / '.claude.json').write_text(json.dumps({'mcpServers': ['gh']}), encoding='utf-8')
    assert sources.mcp_config(str(home), str(work),
                              [{'owner': 'account', 'name': 'gh'}]) == {'mcpServers': {}}


@pytest.mark.xfail(strict=True, reason="sources.py:378 os.listdir of skills/synced is not guarded "
                   "(every other skills read is), so a synced folder that cannot be listed raises "
                   "OSError out of take; the existing synced cases are a file or non-directory "
                   "entries, not an unlistable folder")
def test_take_survives_a_skills_synced_folder_it_cannot_list(tmp_path, monkeypatch):
    home, work = tmp_path / 'acct', tmp_path / 'work'
    synced = home / 'skills' / 'synced'
    synced.mkdir(parents=True)
    work.mkdir()
    real_listdir = os.listdir

    def listdir(path='.'):
        if os.path.normcase(os.fspath(path)) == os.path.normcase(str(synced)):
            raise PermissionError(13, 'access denied', str(synced))
        return real_listdir(path)

    monkeypatch.setattr(os, 'listdir', listdir)
    inv = sources.take(str(home), str(work), (), managed=str(tmp_path / 'no-managed.json'))
    assert not [i for i in inv['items'] if i.get('via') == 'synced']
