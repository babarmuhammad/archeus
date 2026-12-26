"""fyq435 (r56 triage T-9201..9308, OPEN-FREE rows of groups G1, G2, G12, G15, G17, G19).

  G1  hooks.py protect-env-read: matches Read only, a Bash `cat .env` passes
  G2  health.py propose_allowlist: writes Bash(python3:*) and other exec-capable words
  G12 connections.py _read: reads the whole file, no byte cap
  G15 memhub.py setters: load-mutate-save with no lock, two threads lose a key
  G17 archeus/cli/main.py: stdout is reconfigured to utf-8 before the ASCII probe
  G19 memory.py: _module_of and the scan-lock dicts compare raw abspath, Windows case
"""

import io
import json
import os
import re
import sys
import threading
import time

import pytest

from claude_sessions import config as cfg
from claude_sessions import connections, health, hooks, memhub, memory


def _blocks(command, tool_input):
    m = re.search(r'(\w+) "([^"]*)" "([^"]*)"(?: \|\| exit \d+)?$', command)
    field, pattern = m.group(1), m.group(2)
    value = tool_input.get(field)
    return value is not None and re.search(pattern, str(value)) is not None


def test_env_read_guard_also_covers_shell_commands():
    entry = hooks.TEMPLATES['protect-env-read']['entry']
    assert 'Bash' in entry['matcher'].split('|')
    assert all(h['command'].endswith('|| exit 2') for h in entry['hooks'])
    assert any(_blocks(h['command'], {'command': 'cat .env'}) for h in entry['hooks'])


def test_env_read_guard_still_blocks_read_of_env_file():
    entry = hooks.TEMPLATES['protect-env-read']['entry']
    assert any(_blocks(h['command'], {'file_path': 'C:\\repo\\.env'}) for h in entry['hooks'])


def test_allowlist_never_writes_exec_capable_first_words(tmp_path, monkeypatch):
    from claude_sessions import diffview
    monkeypatch.setattr(health, 'frequent_bash_commands',
                        lambda folder: [('python3', 3), ('sh', 3), ('ls', 3)])
    seen = {}
    monkeypatch.setattr(diffview, 'confirm', lambda old, new, title: seen.update(new=new) or True)
    monkeypatch.setattr(cfg, 'write_atomic', lambda p, text: True)
    n, err = health.propose_allowlist(str(tmp_path), str(tmp_path))
    assert (n, err) == (1, '')
    assert json.loads(seen['new'])['permissions']['allow'] == ['Bash(ls:*)']


def test_read_is_capped_for_a_large_source_file(tmp_path):
    big = tmp_path / 'big.py'
    big.write_text('x = 1\n' * (3 * 1024 * 1024 // 6), encoding='utf-8')
    assert len(connections._read(str(big))) < 3 * 1024 * 1024


def test_concurrent_memhub_setters_keep_both_keys(monkeypatch):
    store = {}

    def load():
        snap = json.loads(json.dumps(store))
        time.sleep(0.05)
        return snap

    def save(s):
        store.clear()
        store.update(json.loads(json.dumps(s)))
        return True

    monkeypatch.setattr(cfg, 'load_settings', load)
    monkeypatch.setattr(cfg, 'save_settings', save)
    threads = [threading.Thread(target=memhub.set_memory_rules, args=(True,)),
               threading.Thread(target=memhub.set_auto_memory, args=('enc', True))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert store.get('memory_rules') is True
    assert store['project_defaults']['enc']['auto_memory'] is True


def test_cp1252_stdout_selects_ascii_glyphs(monkeypatch):
    from archeus.cli import main as cli_main
    from archeus.cli.tui.view import Style
    stream = io.TextIOWrapper(io.BytesIO(), encoding='cp1252')
    monkeypatch.setattr(sys, 'stdout', stream)
    monkeypatch.setattr(sys, 'stderr', io.StringIO())
    monkeypatch.delitem(os.environ, 'ARCHEUS_TUI_ASCII', raising=False)
    cli_main._main(['--help'])
    assert Style.detect(os.environ, sys.stdout, False).ascii is True


@pytest.mark.skipif(os.name != 'nt', reason='Windows paths are case-insensitive')
def test_module_of_attributes_a_nested_repo_whose_case_differs(tmp_path):
    project = str(tmp_path / 'proj')
    repo = str(tmp_path / 'proj' / 'Sub')
    f = str(tmp_path / 'proj' / 'sub' / 'm' / 'a.py')
    assert memory._module_of(project, [repo], f) == 'm'

