"""Qwen review T-1929 follow-ups: the findings and notes still REAL on tip bd353a4c.

Each test pins the premise of one finding, with the file:line it touches in its
name or docstring. Seams are monkeypatched: no real claude process, no network,
no real settings or cache (settings_file, dead_path, the models cache and the
events log all point into tmp_path or are replaced).

Findings 2 (note_limit gate) is ALREADY FIXED and is kept as a passing guard.
Finding 2 (reset fallback write) is NOT A DEFECT: reset is the clear-everything
action, so the {} write is the requested outcome.
"""
import builtins
import json
import os
import time

import pytest

from claude_sessions import agents
from claude_sessions import claude_md as cm
from claude_sessions import config as _c
from claude_sessions import events
from claude_sessions import gateway
from claude_sessions import harnesses
from claude_sessions import models
from claude_sessions import omniroute
from claude_sessions import quota
from claude_sessions import session_menu
from claude_sessions import store
from claude_sessions import versions
from claude_sessions import workspace

ABSURD_UNTIL = 32503651200.0


@pytest.fixture
def latch(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(quota, '_latch', (0.0, {}))
    monkeypatch.setattr(quota, '_observed', {})
    monkeypatch.setattr(quota, '_window_observed', {})
    monkeypatch.setattr(store, 'temp_root', lambda: str(tmp_path))
    return quota


def _write_latch(entries):
    with open(quota.latch_file(), 'w', encoding='utf-8') as f:
        json.dump(entries, f)


def test_an_absurd_latch_expiry_is_not_a_limit(latch, tmp_path):
    """quota.py:_latch_get: the relative cap min(until, now+TTL) made an absurd
    expiry block the account on every read, forever."""
    key = latch._key(str(tmp_path / 'acct'))
    _write_latch({key: {'until': ABSURD_UNTIL, 'window': True}})
    assert latch._latch_get(key) == (0.0, False)


def test_note_limit_sweeps_an_absurd_latch_instead_of_keeping_it(latch, tmp_path):
    """quota.py:note_limit prune: an absurd expiry was kept by `until > now`, so
    the entry outlived every write."""
    bad = latch._key(str(tmp_path / 'bad'))
    good = latch._key(str(tmp_path / 'good'))
    _write_latch({bad: {'until': ABSURD_UNTIL, 'window': True}})
    assert latch.note_limit(str(tmp_path / 'good'), window=False) is True
    with open(latch.latch_file(), encoding='utf-8') as f:
        saved = json.load(f)
    assert bad not in saved
    assert good in saved


def test_note_limit_refuses_to_overwrite_a_latch_file_it_cannot_read(latch, tmp_path):
    """quota.py:note_limit guard (ALREADY FIXED): jsonstore.load registers an
    OSError in jsonstore.unreadable, and note_limit checks that set before it
    writes, so the other accounts' latches survive."""
    other = latch._key(str(tmp_path / 'other'))
    path = latch.latch_file()
    entry = {other: {'until': time.time() + 600, 'window': True}}
    _write_latch(entry)
    real_open = builtins.open

    def locked(file, *a, **k):
        if isinstance(file, str) and os.path.abspath(file) == os.path.abspath(path):
            raise PermissionError(13, 'locked')
        return real_open(file, *a, **k)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(builtins, 'open', locked)
        assert latch.note_limit(str(tmp_path / 'acct')) is False
    with open(path, encoding='utf-8') as f:
        assert json.load(f) == entry


def test_a_malformed_gateway_target_is_a_refusal_not_an_exception():
    """gateway.py:target_error: urlsplit raises ValueError for an unbalanced IPv6
    bracket, and the validator is the one caller that did not catch it. The
    refusal must not echo the URL, which can carry userinfo."""
    why = gateway.target_error('http://svc:SYNTH-PASS-001@[::1')
    assert why
    assert 'SYNTH-PASS-001' not in why


def _lib_agent(tmp_path, name, data=b'---\nname: x\n---\nbody\n'):
    lib = tmp_path / 'lib'
    lib.mkdir(exist_ok=True)
    src = lib / ('%s.md' % name)
    src.write_bytes(data)
    return str(src)


@pytest.fixture
def sync(monkeypatch, tmp_path):
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(agents, 'write_routing_block', lambda p: None)
    monkeypatch.setattr(agents, 'write_agent_index', lambda p: None)
    project = tmp_path / 'proj'
    project.mkdir()
    return project


def test_a_refused_managed_copy_counts_as_a_collision_and_leaves_the_manifest(
        sync, monkeypatch, tmp_path):
    """agents.py:sync_project_agents: an _own_file refusal fell through with
    neither written nor collided, so the manifest kept naming a file archeus
    did not write and the sync count ignored it."""
    srcs = {'cat/helper': _lib_agent(tmp_path, 'helper'),
            'cat/other': _lib_agent(tmp_path, 'other')}
    monkeypatch.setattr(agents, 'find_library_agent', lambda ref: srcs.get(ref))
    dest = sync / '.claude' / 'agents'
    dest.mkdir(parents=True)
    (dest / 'helper.md').write_text('old', encoding='utf-8')
    (dest / agents._MANIFEST).write_text(json.dumps(['helper.md']), encoding='utf-8')
    monkeypatch.setattr(agents, '_own_file',
                        lambda path, root: os.path.basename(path) != 'helper.md')
    n = agents.sync_project_agents(str(sync), ['cat/helper', 'cat/other'], routed=False)
    assert n == 1
    with open(dest / agents._MANIFEST, encoding='utf-8') as f:
        assert json.load(f) == ['other.md']


def test_a_routed_agent_with_a_non_utf8_byte_is_still_written(sync, monkeypatch, tmp_path):
    """agents.py:sync_project_agents routed read: a stray byte in a library agent
    raised UnicodeDecodeError and the file was claimed but never written."""
    src = _lib_agent(tmp_path, 'helper', data=b'---\nmodel: x\nname: h\n---\nbody \xff end\n')
    monkeypatch.setattr(agents, 'find_library_agent', lambda ref: src)
    n = agents.sync_project_agents(str(sync), ['cat/helper'], routed=True)
    assert n == 1
    assert (sync / '.claude' / 'agents' / 'helper.md').exists()


def test_a_memory_digest_ending_inside_a_fence_leaves_the_section_closed(monkeypatch):
    """claude_md.py:write_memory_block: an unclosed fence in the digest hid the
    memory END marker from _markers for every later refresh; the body needs the
    same closing fence the README excerpt gets."""
    seen = []
    monkeypatch.setattr(cm._harnesses, 'instructions_files', lambda: ['CLAUDE.md'])
    monkeypatch.setattr(cm, 'upsert_block',
                        lambda proj, start, end, section, filename=None:
                        seen.append(section) or (True, '', ''))
    cm.write_memory_block('unused', '# digest\n```python\nx = 1')
    assert seen
    assert cm._open_fence(seen[0].split('\n')) is None


def test_a_commit_message_with_a_fence_line_cannot_leave_a_fence_open(monkeypatch, tmp_path):
    """claude_md.py:_build_autogen_block: a commit subject that is a bare ``` line
    closed the log fence early, and the module's own closer then opened a fresh
    one over everything after it."""
    repo = tmp_path / 'repo'
    repo.mkdir()
    (repo / 'README.md').write_text('# Hi\n', encoding='utf-8')
    log = 'abc1234 first\n```\nabc1235 second'
    monkeypatch.setattr(cm, 'read_extra_paths', lambda p: [])
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [str(repo)])
    monkeypatch.setattr(cm, '_git',
                        lambda args, cwd: log if args[0] == 'log' else '')
    block = cm._build_autogen_block(str(tmp_path), None, commits=7)
    assert cm._open_fence(block.split('\n')) is None


@pytest.mark.parametrize('sid', ['', '.'])
def test_move_refuses_a_sid_that_is_not_a_session_id(tmp_path, sid):
    """session_menu.py:_move_session: the delete path refuses these sids first;
    the move path joined them to the project folder and moved that folder."""
    src = tmp_path / 'live'
    dst = tmp_path / 'archived'
    src.mkdir()
    (src / 'keep.txt').write_text('x', encoding='utf-8')
    errors = session_menu._move_session(str(src), str(dst), sid)
    assert errors
    assert (src / 'keep.txt').exists()


def test_an_unreadable_dead_cache_records_an_event_before_dropping_results(
        monkeypatch, tmp_path):
    """omniroute.py:save_dead: a refused read returned silently, so a whole probe
    run vanished with no event."""
    p = tmp_path / 'omniroute-dead.json'
    p.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(p))
    recorded = []
    monkeypatch.setattr(events, 'record',
                        lambda src, msg, **kw: recorded.append((src, msg)) or True)
    real_open = builtins.open

    def locked(file, *a, **k):
        if isinstance(file, str) and os.path.abspath(file) == os.path.abspath(str(p)):
            raise PermissionError(13, 'locked')
        return real_open(file, *a, **k)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(builtins, 'open', locked)
        omniroute.save_dead([{'id': 'm1', 'ok': True}])
    assert recorded and recorded[0][0] == 'omniroute'


def test_save_dead_writes_through_the_atomic_writer(monkeypatch, tmp_path):
    """omniroute.py:save_dead: the cache was rewritten with a plain open(p, 'w'),
    so a reader landing mid-write saw a parse failure and wrote {} back."""
    p = tmp_path / 'omniroute-dead.json'
    monkeypatch.setattr(omniroute, 'dead_path', lambda: str(p))
    calls = []
    monkeypatch.setattr(_c, 'write_json_atomic',
                        lambda path, obj, indent=2, mode=None: calls.append((path, obj)) or True)
    omniroute.save_dead([{'id': 'm1', 'ok': True}])
    assert calls and calls[0][0] == str(p)
    assert 'm1' in calls[0][1]


def test_a_model_entry_with_a_non_string_id_is_dropped():
    """omniroute.py:_entries (note N2): a numeric or list id reached
    classify_models' mid.startswith and raised."""
    d = {'data': [{'id': 123, 'owned_by': 'ollama'}, {'id': ['x']}, {'id': 'ok/m'}]}
    assert [m['id'] for m in omniroute._entries(d)] == ['ok/m']


@pytest.mark.parametrize('value', ['OFF', ' off ', 'Off'])
def test_auto_update_off_in_any_case_or_padding_makes_no_request(monkeypatch, tmp_path, value):
    """models.py:fetch (note N3): a hand-typed 'OFF' fell through to the catalogue
    request."""
    monkeypatch.setattr(_c, 'load_settings', lambda: {'auto_update': value})
    monkeypatch.setattr(models, '_cache_path', lambda: str(tmp_path / 'cache.json'))
    monkeypatch.setattr(models, '_token', lambda: 'tok')
    called = []

    def refuse(*a, **k):
        called.append(a)
        raise OSError('no network in tests')

    monkeypatch.setattr(models.urllib.request, 'urlopen', refuse)
    models.fetch(refresh=True)
    assert called == []


def test_a_sha_in_upper_case_matches_its_lower_case_prefix():
    """versions.py:_is_sha (note N4): uppercase hex was refused, so a current
    plugin read as outdated."""
    assert versions._same_version('ABCDEF0123', 'abcdef0123' + '4' * 30) is True
    assert versions._same_version('abcdef0123' + '4' * 30, 'ABCDEF0123') is True


@pytest.mark.parametrize('value', [1, True, 2.5])
def test_a_non_list_harnesses_disabled_value_disables_nothing(monkeypatch, value):
    """harnesses.py:disabled (note N1): an int or bool setting raised TypeError
    out of the comprehension."""
    monkeypatch.setattr(_c, 'load_settings', lambda: {'harnesses_disabled': value})
    assert harnesses.disabled() == set()


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='owner question, not a fixture mistake: workspace.py:217 files an uncomparable '
           'schema_version as _newer. tests/v1/unit/test_gaps27_cs_workspace_a.py:162-166 '
           '(test_string_schema_version_is_not_overwritten_by_update) pins that a string '
           'schema_version "2" is not overwritten by update, so the fix cannot be applied '
           'without flipping that test')
@pytest.mark.parametrize('version', ['2', None, [1]])
def test_an_uncomparable_schema_version_is_migrated_not_filed_as_newer(
        tmp_path, monkeypatch, version):
    """workspace.py:load_manifest (note N5): a non-numeric schema_version was
    filed with a newer archeus, so update_manifest refused it for ever."""
    p = tmp_path / 'manifest.json'
    p.write_text(json.dumps({'schema_version': version, 'keep': 'me'}), encoding='utf-8')
    monkeypatch.setattr(workspace, '_candidate_paths', lambda project_path, proj_folder=None: [str(p)])
    m = workspace.load_manifest('unused')
    assert not m.get('_newer')
    assert m['schema_version'] == workspace.SCHEMA_VERSION
    assert m['keep'] == 'me'
