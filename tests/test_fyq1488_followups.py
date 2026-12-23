"""fyq1488: three follow-ups left by the P24 cards.

(1) denygen.merge_deny refuses a project settings file that is a link, resolves outside the
    project or is oversized, the same way health.propose_allowlist does, and leaves it untouched.
(2) memory._snapshot_if_shrinking records graph.json as the restore reader (diffview._read_exact)
    reads it, BOM included, so restore compares equal.
(3) Control.tsx states the opt-in sentences the TUI resources screen already carries.
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

from claude_sessions import denygen, diffview, health, memory

ROOT = Path(__file__).resolve().parent.parent
RULE = 'Read(node_modules/**)'


@pytest.fixture
def proj(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    (tmp_path / 'outside').mkdir()
    (tmp_path / 'proj' / '.claude').mkdir(parents=True)
    return tmp_path / 'proj', tmp_path / 'outside'


def _junction(link, target):
    try:
        os.symlink(str(target), str(link), target_is_directory=True)
    except (OSError, NotImplementedError):
        if subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                          capture_output=True).returncode != 0:
            pytest.skip('host allows neither directory symlinks nor junctions')


def test_merge_deny_refuses_a_settings_dir_junctioned_outside_the_project(proj):
    p, outside = proj
    foreign = {'permissions': {'deny': ['Read(secret)']}}
    (outside / 'settings.json').write_text(json.dumps(foreign), encoding='utf-8')
    (p / '.claude').rmdir()
    _junction(p / '.claude', outside)

    assert denygen.merge_deny(str(p), [RULE]) is None
    assert json.loads((outside / 'settings.json').read_text(encoding='utf-8')) == foreign


def test_merge_deny_refuses_a_settings_file_link(proj, monkeypatch):
    p, outside = proj
    foreign = {'permissions': {'deny': ['Read(secret)']}}
    target = outside / 'settings.json'
    target.write_text(json.dumps(foreign), encoding='utf-8')
    sp = p / '.claude' / 'settings.json'
    try:
        os.symlink(str(target), str(sp))
    except (OSError, NotImplementedError):
        # no symlink privilege on this host: stub islink for this one path only
        real = os.path.islink
        want = os.path.normcase(os.path.abspath(str(sp)))
        monkeypatch.setattr(os.path, 'islink',
                            lambda q: os.path.normcase(os.path.abspath(q)) == want or real(q))

    assert denygen.merge_deny(str(p), [RULE]) is None
    assert json.loads(target.read_text(encoding='utf-8')) == foreign


def test_merge_deny_refuses_an_oversized_settings_file(proj):
    p, _ = proj
    sp = p / '.claude' / 'settings.json'
    text = json.dumps({'permissions': {'deny': []}, 'pad': 'x' * (health.MAX_SETTINGS_BYTES + 1)})
    sp.write_text(text, encoding='utf-8')

    assert denygen.merge_deny(str(p), [RULE]) is None
    assert sp.read_text(encoding='utf-8') == text


def test_merge_deny_still_merges_a_plain_settings_file(proj):
    p, _ = proj
    sp = p / '.claude' / 'settings.json'
    sp.write_text(json.dumps({'keep': 1, 'permissions': {'deny': ['Read(a)']}}), encoding='utf-8')

    assert denygen.merge_deny(str(p), ['Read(a)', RULE]) == (1, 1)
    data = json.loads(sp.read_text(encoding='utf-8'))
    assert data['keep'] == 1
    assert data['permissions']['deny'] == ['Read(a)', RULE]


@pytest.mark.parametrize('encode', [
    lambda s: b'\xef\xbb\xbf' + s.encode('utf-8'),
    lambda s: s.encode('utf-16'),
], ids=['utf8-bom', 'utf16-bom'])
def test_shrink_snapshot_of_a_bom_graph_is_the_text_restore_compares(tmp_path, monkeypatch, encode):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    p = tmp_path / 'proj'
    graph = p / memory.MEM_SUBDIR / memory.GRAPH_NAME
    graph.parent.mkdir(parents=True)
    body = {'entities': [{'repo': 'r', 'name': 'a'}, {'repo': 'r', 'name': 'b'}], 'relations': []}
    graph.write_bytes(encode(json.dumps(body)))
    live = diffview._read_exact(str(graph))
    recorded = []
    monkeypatch.setattr(diffview, 'record',
                        lambda pp, fo, key, old, new: recorded.append((key, old)))

    memory.save_memory(str(p), None, {'entities': [{'repo': 'r', 'name': 'a'}], 'relations': []})

    assert recorded, 'a shrinking save took no snapshot'
    key, old = recorded[0]
    assert key == 'memory_graph'
    assert old == live


def test_control_opt_in_sentences_match_the_tui_resources_text():
    spa = (ROOT / 'clients/app/src/surfaces/Loadables.tsx').read_text(encoding='utf-8')
    tui = (ROOT / 'archeus/cli/tui/screens.py').read_text(encoding='utf-8')
    recorded = ('An opt-in is a recorded owner decision; what an execution loads is decided '
                'when it runs.')
    isolated = ('An isolated execution never admits an MCP server, and loads an account or plugin '
                'source only once it is materialised, whatever the opt-in says.')
    assert recorded in spa
    assert isolated in spa
    assert 'An opt-in is a recorded owner decision' in tui
    assert 'An isolated execution never admits an MCP server' in tui
