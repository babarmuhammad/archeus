"""T-9461 F2 · `claude_sessions/status_hook.py:36-40` — `_cfgdir` matched the transcript's
grandparent component case-sensitively against `'projects'`, so a transcript folder the
filesystem spells `Projects` (legal on Windows, where NTFS and Claude Code resolve that
component case-blindly) was reported to the fallback config dir instead of the account's own.
Probes 1, 2 and 5 are RED before the fix and green after; probes 3, 4 and 6 are green on both
sides. The fallback arm is the default account's own folder, so a case miss does not lose the
state, it hands it to a different account. The `_payload` rig is copied from
tests/test_hooks_status.py:19-21 (copied, never imported), with `spell=` added so a probe can
ask for `'Projects'`; tests/conftest.py:36 pops CLAUDE_CONFIG_DIR at import, so the variable
is absent unless a probe sets it, and every probe that can reach the fallback pins HOME."""

import os

import pytest

from claude_sessions import status_hook


def _payload(cfg, event, sid='abc-123', spell='projects', **extra):
    return {'hook_event_name': event, 'session_id': sid,
            'transcript_path': os.path.join(str(cfg), spell, 'enc', sid + '.jsonl'), **extra}


def test_the_account_folder_is_derived_whatever_its_spelling_is(tmp_path, monkeypatch):
    # THE defect probe: a `Projects`-spelled transcript folder must still derive its own
    # account dir; the decoy env makes any fallback a visibly different string. RED today.
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'decoy'))
    acct = tmp_path / 'acct'
    tp = os.path.join(str(acct), 'Projects', 'enc', 'abc-123.jsonl')
    assert status_hook._cfgdir({'transcript_path': tp}) == str(acct)


def test_a_capitalised_transcript_does_not_report_the_session_into_the_home_folder(tmp_path, monkeypatch):
    # The consequence through the public surface: the state file must land under the
    # account's own config dir, and must NOT be created under the pinned HOME's
    # `.claude` (the fallback arm is the default account's own folder). RED today on
    # both halves. HOME is pinned first: no test ever reads or writes a real ~/.claude.
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    acct = tmp_path / 'acct'
    status_hook.handle({'hook_event_name': 'UserPromptSubmit', 'session_id': 'abc-123',
                        'transcript_path': os.path.join(str(acct), 'Projects', 'enc', 'abc-123.jsonl')})
    assert status_hook.read_all(str(acct)) == {'abc-123': 'working'}
    assert not (tmp_path / 'home' / '.claude').exists()


def test_a_lowercase_projects_folder_still_derives(tmp_path, monkeypatch):
    # GREEN control, green before and after: the derivation outranks the fallback whenever
    # the shape matches, so the fix is not "prefer the env". tests/test_hooks_status.py:24-35's
    # shape reached directly.
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'decoy'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    acct = tmp_path / 'acct'
    tp = os.path.join(str(acct), 'projects', 'enc', 'abc-123.jsonl')
    assert status_hook._cfgdir({'transcript_path': tp}) == str(acct)


def test_a_transcript_that_is_not_under_a_projects_folder_falls_back_to_the_env(tmp_path, monkeypatch):
    # GREEN control on the other arm: a non-`projects` grandparent keeps falling back to
    # the env. With probe 3 this pins that the fallback's priority is not what this card is about.
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    acct = tmp_path / 'acct'
    tp = os.path.join(str(acct), 'sessions', 'enc', 'abc-123.jsonl')
    assert status_hook._cfgdir({'transcript_path': tp}) == str(tmp_path / 'cfg')


@pytest.mark.parametrize('spell,derived', [
    ('Projects', True), ('PROJECTS', True), ('pRoJeCtS', True),      # RED today
    ('project', False), ('projects-backup', False)])                 # near misses keep falling back
def test_the_match_is_the_folder_name_and_not_a_string_the_operator_chose(tmp_path, monkeypatch, spell, derived):
    # Width pin: every casing of the folder name derives, and a near miss (`project`,
    # `projects-backup`) keeps falling back to the decoy env, so the fix cannot be
    # "case-insensitively contains `project`".
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'decoy'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    acct = tmp_path / 'acct'
    tp = os.path.join(str(acct), spell, 'enc', 'abc-123.jsonl')
    assert status_hook._cfgdir({'transcript_path': tp}) == (str(acct) if derived else str(tmp_path / 'decoy'))


def test_a_relative_or_missing_transcript_never_derives_the_working_directory(tmp_path, monkeypatch):
    # GREEN control on the `isinstance`/`is_absolute` guards at :38: relative, None, empty
    # and a missing key all answer the fallback (env pinned so the answer is a temp path),
    # never a path derived from the working directory. The guard tests/test_hooks_status.py:167-173
    # exists for, reached here without copying that file's rig.
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'cfg'))
    monkeypatch.setenv('HOME', str(tmp_path / 'home'))
    monkeypatch.chdir(tmp_path)
    for data in ({'transcript_path': 'projects/enc/abc-123.jsonl'},
                 {'transcript_path': None},
                 {'transcript_path': ''},
                 {}):
        assert status_hook._cfgdir(data) == str(tmp_path / 'cfg'), data
