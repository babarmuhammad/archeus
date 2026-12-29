"""fyq320 (r53 triage T-9017 #6, T-9018 F4, F8, F9): small guards in the hooks.

  1 hooks.py:223-237 the protect-env-read and protect-secret-write templates are
    case-sensitive, so `.ENV` passes on the case-insensitive Windows file system, and the
    write template lacks the SSH key and certificate names.
  2 logbash_hook.py:77 the payload cwd picks the folder that receives bash-log.txt with
    no check that it exists, and store.workdir creates it.
  3 memdirty_hook.py:63 record() accepts `..` segments, so the dirty log names paths
    outside the project.
  4 memrules.py:122 render_rule writes the entity name raw, so a newline in a model-made
    name starts a new line in a committed rule file.
"""

import io
import json
import os
import re
import sys
from types import SimpleNamespace

import pytest

from claude_sessions import guard_hook, hooks, logbash_hook, memdirty_hook, memrules


@pytest.fixture
def guard_streams(monkeypatch):
    streams = SimpleNamespace(argv=['guard_hook.py'], stdin=io.StringIO(''),
                              stdout=io.StringIO(), stderr=io.StringIO())
    monkeypatch.setattr(guard_hook, 'sys', streams)
    return streams


def _template(name):
    # "<python>" "<guard_hook.py>" <field> "<pattern>" "<message>"
    command = hooks.TEMPLATES[name]['entry']['hooks'][0]['command']
    return re.findall(r'"([^"]*)"', command)[2]


def _guard_on(streams, pattern, field, value):
    streams.argv = ['guard_hook.py', field, pattern, 'blocked']
    raw = json.dumps({'tool_input': {field: value}}).encode('utf-8')
    streams.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    return guard_hook.main()


@pytest.mark.parametrize('path', ['C:\\repo\\.ENV', 'C:\\repo\\.env'])
def test_the_env_read_guard_blocks_any_letter_case(guard_streams, path):
    assert _guard_on(guard_streams, _template('protect-env-read'), 'file_path', path) == 2


@pytest.mark.parametrize('path', [
    'C:\\home\\.ssh\\id_ed25519', '/srv/keys/id_ecdsa', 'C:\\certs\\site.PFX',
    'C:\\certs\\site.key',
])
def test_the_secret_write_guard_names_ssh_keys_and_certificates(guard_streams, path):
    assert _guard_on(guard_streams, _template('protect-secret-write'), 'file_path', path) == 2


def test_the_secret_write_guard_does_not_block_a_plain_name_with_key_in_it(guard_streams):
    assert _guard_on(guard_streams, _template('protect-secret-write'), 'file_path',
                     'docs/keys.json') == 0


def test_logbash_does_not_create_a_folder_for_a_missing_cwd(monkeypatch, tmp_path):
    missing = tmp_path / 'not-a-project'
    payload = {'cwd': str(missing), 'tool_name': 'Bash', 'tool_input': {'command': 'ls'}}
    monkeypatch.setattr(sys, 'stdin', io.StringIO(json.dumps(payload)))
    logbash_hook.main([])
    assert not missing.exists()


def test_the_dirty_log_refuses_a_path_that_climbs_out_of_the_project(monkeypatch, tmp_path):
    log = tmp_path / 'dirty.log'
    monkeypatch.setattr(memdirty_hook, 'dirty_log_path', lambda cwd: str(log))
    memdirty_hook.record(str(tmp_path / 'proj'), '../../x')
    memdirty_hook.record(str(tmp_path / 'proj'), 'src/a.py')
    assert log.read_text(encoding='utf-8').splitlines() == [
        os.path.abspath(os.path.join(str(tmp_path / 'proj'), 'src', 'a.py'))]


@pytest.mark.parametrize('tool_input, want', [('del' + ' /s x', 2), (['del' + ' /s x'], 2), (7, 0)])
def test_a_tool_input_that_is_not_an_object_is_scanned_as_text_not_waved_through(
        guard_streams, tool_input, want):
    guard_streams.argv = ['guard_hook.py', 'command', 'del /s', 'blocked']
    raw = json.dumps({'tool_input': tool_input}).encode('utf-8')
    guard_streams.stdin = io.TextIOWrapper(io.BytesIO(raw), encoding='utf-8')
    assert guard_hook.main() == want


def test_a_newline_in_an_entity_name_does_not_start_a_rule_line():
    entities = [{'name': 'thing\n## injected', 'type': 'Module', 'files': ['pkg/a.py']}]
    text = memrules.render_rule('repo', 'pkg', 'summary', entities, [])
    assert '\n## injected' not in text
    assert sum(1 for line in text.splitlines() if line.startswith('- ')) == 1
