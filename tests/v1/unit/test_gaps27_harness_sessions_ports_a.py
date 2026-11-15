"""T-1975: edge probes for `archeus/harnesses/sessions.py` (session discovery and
reading) and `archeus/core/ports.py` (own-call preference and the stub helpers).

Real adapters are called on tmp_path fixtures only. Every home and environment
variable that could reach the user's profile is pointed into tmp_path first, and
no process is spawned and no socket is opened. The strict xfails name the source
line they lean on; the rest pin correct edge behaviour.
"""

import json
import os
import sys
from types import SimpleNamespace

import pytest

from archeus.core import ports
from archeus.core.domain import entities, ids
from archeus.harnesses.sessions import ClaudeCodeSessions, FakeSessions, PiSessions
from claude_sessions import paths, pi


@pytest.fixture(autouse=True)
def _sealed_homes(tmp_path, monkeypatch):
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)


@pytest.fixture
def claude_cfg(tmp_path):
    cfg = tmp_path / 'claude-cfg'
    cwd = tmp_path / 'work'
    cwd.mkdir()
    folder = cfg / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True)
    return cfg, cwd, folder


@pytest.fixture
def pi_home(tmp_path, monkeypatch):
    monkeypatch.setattr(pi, '_dir_for', lambda folder: folder if os.path.isdir(folder) else '')
    cwd = tmp_path / 'work'
    cwd.mkdir()
    home = tmp_path / 'pi-home'
    folder = home / 'projects' / paths.encode_component(str(cwd))
    folder.mkdir(parents=True)
    return str(home), str(cwd), folder


@pytest.fixture
def settings(monkeypatch):
    s = {}
    monkeypatch.setitem(sys.modules, 'claude_sessions.config',
                        SimpleNamespace(load_settings=lambda: s))
    return s


def _claude_line(role, text):
    return json.dumps({'message': {'role': role, 'content': text}}).encode('utf-8') + b'\n'


def _pi_message(role, text):
    return json.dumps({'type': 'message',
                       'message': {'role': role, 'content': text}}).encode('utf-8') + b'\n'


def _pi_header(sid):
    return json.dumps({'type': 'session', 'id': sid, 'cwd': '/w'}).encode('utf-8') + b'\n'


def _symlink_or_skip(link, target):
    try:
        os.symlink(str(target), str(link))
    except (OSError, NotImplementedError):
        pytest.skip('this platform cannot make a symlink here')


# ── Claude Code reader ──────────────────────────────────────────────────────

def test_claude_turns_of_a_missing_or_empty_transcript_are_empty(tmp_path):
    empty = tmp_path / 'empty.jsonl'
    empty.write_bytes(b'')
    a = ClaudeCodeSessions()
    assert a.turns(str(tmp_path / 'gone.jsonl'), 10) == []
    assert a.turns(str(empty), 10) == []


def test_claude_turns_keep_the_complete_lines_of_a_transcript_cut_mid_line(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(_claude_line('user', 'first') + _claude_line('assistant', 'second')
                  + b'{"message": {"role": "user", "cont')
    assert ClaudeCodeSessions().turns(str(p), 10) == [('user', 'first'),
                                                     ('assistant', 'second')]


def test_claude_turns_read_past_a_byte_order_mark(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'\xef\xbb\xbf' + _claude_line('user', 'hello') + _claude_line('assistant', 'ok'))
    assert ClaudeCodeSessions().turns(str(p), 10) == [('user', 'hello'), ('assistant', 'ok')]


def test_claude_turns_skip_lines_that_are_json_but_not_objects(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'[1, 2]\nnull\n42\n"text"\n' + _claude_line('user', 'kept'))
    assert ClaudeCodeSessions().turns(str(p), 10) == [('user', 'kept')]


def test_claude_turns_keep_the_text_of_a_line_that_is_not_utf8(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(_claude_line('user', 'x') + b'{"message": {"role": "user", "content": "caf\xe9 ok"}}\n')
    got = ClaudeCodeSessions().turns(str(p), 10)
    assert len(got) == 2
    assert got[1][0] == 'user' and got[1][1].startswith('caf') and got[1][1].endswith('ok')


def test_claude_turns_return_a_two_megabyte_line_whole(tmp_path):
    big = 'x' * 2_000_000
    p = tmp_path / 's.jsonl'
    p.write_bytes(_claude_line('user', big))
    assert ClaudeCodeSessions().turns(str(p), 10) == [('user', big)]


def test_claude_locate_refuses_refs_that_are_not_plain_names(claude_cfg):
    cfg, cwd, folder = claude_cfg
    (folder / 'ok.jsonl').write_bytes(_claude_line('user', 'x'))
    a = ClaudeCodeSessions()
    for ref in ['../ok', 'sub/ok', '..']:
        assert a.locate(ref, str(cfg), str(cwd)) is None, ref


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sessions.py:169 ClaudeCodeSessions.locate: a ref with an embedded NUL "
    "reaches base._inside (base.py:481), whose os.path.realpath raises ValueError instead of "
    "answering None as every other refused ref does"))
def test_claude_locate_answers_none_for_a_ref_with_a_nul_byte(claude_cfg):
    cfg, cwd, folder = claude_cfg
    (folder / 'ok.jsonl').write_bytes(_claude_line('user', 'x'))
    assert ClaudeCodeSessions().locate('ok\x00', str(cfg), str(cwd)) is None


def test_claude_locate_finds_a_plain_ref_inside_its_folder(claude_cfg):
    cfg, cwd, folder = claude_cfg
    (folder / 'ok.jsonl').write_bytes(_claude_line('user', 'x'))
    got = ClaudeCodeSessions().locate('ok', str(cfg), str(cwd))
    assert got is not None and got.transcript_path.endswith('ok.jsonl')


def test_claude_locate_answers_none_for_an_empty_working_directory(claude_cfg):
    cfg, _cwd, _folder = claude_cfg
    (cfg / 'projects' / 'ok.jsonl').write_bytes(_claude_line('user', 'x'))
    assert ClaudeCodeSessions().locate('ok', str(cfg), '') is None


def test_claude_locate_does_not_follow_a_transcript_link_out_of_the_projects_root(
        claude_cfg, tmp_path):
    cfg, cwd, folder = claude_cfg
    outside = tmp_path / 'outside.jsonl'
    outside.write_bytes(_claude_line('user', 'secret'))
    _symlink_or_skip(folder / 'linked.jsonl', outside)
    assert ClaudeCodeSessions().locate('linked', str(cfg), str(cwd)) is None


# ── pi reader ───────────────────────────────────────────────────────────────

def test_pi_turns_of_a_missing_transcript_are_empty(tmp_path):
    assert PiSessions().turns(str(tmp_path / 'gone.jsonl'), 10) == []


def test_pi_turns_skip_a_truncated_line_and_read_past_a_byte_order_mark(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'\xef\xbb\xbf' + _pi_header('sid-1') + _pi_message('user', 'hi')
                  + b'{"type": "message", "message": {"role": "assi')
    assert PiSessions().turns(str(p), 10) == [('user', 'hi')]


def test_pi_turns_ignore_bare_strings_and_arrays_that_mention_message(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(b'["message"]\n"message"\n' + _pi_message('user', 'kept'))
    assert PiSessions().turns(str(p), 10) == [('user', 'kept')]


def test_pi_find_reads_a_bom_prefixed_header(pi_home):
    home, cwd, folder = pi_home
    (folder / 'session-x.jsonl').write_bytes(b'\xef\xbb\xbf' + _pi_header('bom-1'))
    assert PiSessions().find(home, cwd, 0) == 'bom-1'


def test_pi_find_takes_the_id_from_the_file_name_when_the_header_is_truncated(pi_home):
    home, cwd, folder = pi_home
    (folder / 'ts_abc-9.jsonl').write_bytes(b'{"type": "sess')
    assert PiSessions().find(home, cwd, 0) == 'abc-9'


def test_pi_find_falls_back_to_the_file_name_when_the_header_id_is_not_text(pi_home):
    home, cwd, folder = pi_home
    (folder / 'session-x.jsonl').write_bytes(
        json.dumps({'type': 'session', 'id': 7, 'cwd': '/w'}).encode() + b'\n')
    assert PiSessions().find(home, cwd, 0) == 'session-x'


def test_pi_duplicate_header_ids_resolve_to_the_newest_file(pi_home):
    home, cwd, folder = pi_home
    old, new = folder / 'session-old.jsonl', folder / 'session-new.jsonl'
    old.write_bytes(_pi_header('dup'))
    new.write_bytes(_pi_header('dup'))
    os.utime(str(old), (1_000_000, 1_000_000))
    os.utime(str(new), (2_000_000, 2_000_000))
    got = PiSessions().locate('dup', home, cwd)
    assert got is not None and got.transcript_path.endswith('session-new.jsonl')


def test_pi_find_names_nothing_when_two_sessions_are_newer_than_since(pi_home):
    home, cwd, folder = pi_home
    (folder / 'session-a.jsonl').write_bytes(_pi_header('a'))
    (folder / 'session-b.jsonl').write_bytes(_pi_header('b'))
    assert PiSessions().find(home, cwd, 0) is None


@pytest.mark.parametrize('since, expected', [(float('inf'), None), (-1, 'only-1')],
                         ids=['inf', 'negative'])
def test_pi_find_compares_an_infinite_or_negative_since_as_a_number(pi_home, since, expected):
    home, cwd, folder = pi_home
    (folder / 'session-only.jsonl').write_bytes(_pi_header('only-1'))
    assert PiSessions().find(home, cwd, since) == expected


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sessions.py:248-249 PiSessions.turns: a message line whose "
    "'message' is a string or array calls .get on it and raises AttributeError, "
    "so one such line aborts the whole read; ClaudeCodeSessions._message "
    "(claude_sessions/transcript.py) skips non-dict messages"))
def test_pi_turns_skip_a_message_line_whose_message_is_not_an_object(tmp_path):
    p = tmp_path / 's.jsonl'
    p.write_bytes(_pi_message('user', 'before')
                  + b'{"type": "message", "message": "plain text"}\n'
                  + _pi_message('assistant', 'after'))
    assert PiSessions().turns(str(p), 10) == [('user', 'before'), ('assistant', 'after')]


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sessions.py:259 PiSessions.find returns the header id unchecked; "
    "_plain_ref (sessions.py:33) refuses separator and '..' refs for the other adapters, "
    "so a pi session named '../x' is handed on as a provider ref"))
def test_pi_find_never_names_a_session_whose_id_is_not_a_plain_name(pi_home):
    home, cwd, folder = pi_home
    (folder / 'session-x.jsonl').write_bytes(_pi_header('../escape'))
    assert PiSessions().find(home, cwd, 0) is None


# ── fake sessions ───────────────────────────────────────────────────────────

def test_fake_turns_skip_non_object_lines_and_a_truncated_tail(archeus_home):
    fake = FakeSessions()
    path = fake.write('r', [('user', 'a')])
    with open(path, 'ab') as f:
        f.write(b'[1]\nnull\n{"role": "assistant", "text": "b"}\n{"role": "us')
    assert fake.turns(path, 10) == [('user', 'a'), ('assistant', 'b')]


def test_fake_turns_keep_the_text_of_a_line_that_is_not_utf8(archeus_home):
    fake = FakeSessions()
    path = fake.write('r', [('user', 'a')])
    with open(path, 'ab') as f:
        f.write(b'{"role": "user", "text": "caf\xe9"}\n')
    got = fake.turns(path, 10)
    assert got[0] == ('user', 'a') and got[1][1].startswith('caf')


def test_fake_turns_honour_a_limit_beyond_the_file_and_a_zero_limit(archeus_home):
    fake = FakeSessions()
    path = fake.write('r', [('user', 'a'), ('assistant', 'b')])
    assert fake.turns(path, 0) == []
    assert fake.turns(path, 99) == [('user', 'a'), ('assistant', 'b')]


def test_fake_locate_refuses_a_ref_with_a_nul_byte_or_a_separator(archeus_home):
    fake = FakeSessions()
    fake.write('ok', [])
    assert fake.locate('ok\x00', None, None) is None
    assert fake.locate('sub/ok', None, None) is None


@pytest.mark.xfail(strict=True, reason=(
    "archeus/harnesses/sessions.py:125 FakeSessions.turns: json.loads rejects the "
    "leading UTF-8 byte-order mark (ValueError, then skipped), so a BOM-prefixed "
    "first turn is silently dropped; the real readers strip the BOM first"))
def test_fake_turns_keep_the_first_turn_of_a_bom_prefixed_file(archeus_home):
    fake = FakeSessions()
    path = fake.path('bom')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf{"role": "user", "text": "first"}\n'
                b'{"role": "assistant", "text": "second"}\n')
    assert fake.turns(path, 10) == [('user', 'first'), ('assistant', 'second')]


# ── ports ───────────────────────────────────────────────────────────────────

def test_a_pi_model_is_dropped_for_claude_code_when_no_claude_model_is_set():
    p = ports.OwnCallPreference(harness='pi', model='spark/qwen3.8')
    assert p.model_for('claude_code') is None
    assert p.model_for('pi') == 'spark/qwen3.8'


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/ports.py:208-209 OwnCallPreference.model_for: when claude_code is the "
    "chosen harness its `model` (in that harness's vocabulary, per the class docstring) "
    "is ignored and only claude_model is returned, here None"))
def test_the_chosen_claude_code_harness_takes_its_own_model():
    p = ports.OwnCallPreference(harness='claude_code', model='sonnet')
    assert p.model_for('claude_code') == 'sonnet'


def test_a_legacy_read_with_no_keys_is_no_choice(settings):
    got = ports.LegacyOwnCallPreference().get()
    assert (got.harness, got.model, got.claude_model) == (None, None, None)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/core/ports.py:227 LegacyOwnCallPreference.get: a non-text headless_harness "
    "value in settings raises AttributeError from .strip() instead of reading as no choice"))
def test_a_non_text_headless_harness_setting_is_no_choice(settings):
    settings.update(headless_harness=5)
    assert ports.LegacyOwnCallPreference().get().harness is None


def test_own_call_preference_is_a_value_and_hashes_as_one():
    assert ports.OwnCallPreference('pi', 'm', 'c') == ports.OwnCallPreference('pi', 'm', 'c')
    assert {ports.OwnCallPreference('pi'): 1}[ports.OwnCallPreference('pi')] == 1


def test_scripted_brain_copies_its_script_and_answers_each_schema_once():
    script = {'plan.v1': [{'a': 1}]}
    brain = ports.ScriptedBrain(script)
    script['plan.v1'].append({'b': 2})
    assert brain.call('plan.v1', 'p') == {'a': 1}
    with pytest.raises(LookupError):
        brain.call('plan.v1', 'p')


def test_fixed_plan_brain_hands_out_a_fresh_copy_and_answers_plan_only():
    plan = {'steps': [1]}
    brain = ports.FixedPlanBrain(plan)
    got = brain.call('plan.v1', 'p')
    got['steps'].append(2)
    assert brain.call('plan.v1', 'p') == {'steps': [1]}
    assert plan == {'steps': [1]}
    with pytest.raises(LookupError):
        brain.call('intent.v1', 'p')


def test_scripted_review_accepts_a_mission_it_has_no_verdict_for():
    mission_id = ids.new_id('mission')
    got = ports.ScriptedReview().review(SimpleNamespace(id=mission_id))
    assert isinstance(got, entities.Review)
    assert (got.mission_id, got.verdict, got.state) == (mission_id, 'accept', 'ACCEPTED')
