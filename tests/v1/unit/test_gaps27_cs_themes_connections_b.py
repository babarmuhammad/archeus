"""T-2153 (P20): probes for claude_sessions/themes.py and claude_sessions/connections.py
branches the existing tests do not pin (see the grep of tests/ for both modules: the
hex/escape refusal, unknown theme names, malformed palettes, cache record shapes, memory
record shapes, the HTML script-tag and title escaping, the atomic graph writer and the
browser fallback are already covered and are not repeated here).

Status key: `pass` = plain pin of correct behaviour; `open` = strict xfail, a real defect.

Probes (file:line at worktree tip pv20-fym8):
1. themes.py:52-54 `_rgb` ignores an alpha channel: '#7df8' reads as '#7df'. pass
2. themes.py:47-54 `_rgb` accepts a 0x-prefixed value: '#0x1fff' parses as hex and is
   quantised silently. open (latent: no settings path reaches _rgb today, palettes are authored)
3. themes.py:510-511 visible_palettes() omits exactly the hidden palettes. pass
4. themes.py:842-870 every palette names a skin that exists in SKINS. pass
5. connections.py:1143 connections_screen prints a top-repo label through render.trunc, which
   keeps escape codes; a directory name carrying ESC reaches the terminal frame. open
   (POSIX only: Windows file names cannot carry ESC)
6. connections.py:1209-1210 the 'a' ask pager receives the model answer as raw lines, no
   sanitising on the way; ESC in the answer reaches the terminal. open
7. connections.py:1014-1017 _script_json escapes '</' and U+2028/2029 but not '<!--'; a label
   containing '<!--<script>' puts '<!--' into the inline script. open (low: the page still runs,
   the template's closing tags are swallowed into the script text; no script breakout)
8. connections.py:365-369 build_hierarchy serves a cache whose meta has a matching signature
   without checking nodes or counts; connections_screen then indexes graph['meta']['counts']. open
9. connections.py:1109 open_graph on the non-startfile branch hands 'file://' + raw path to
   webbrowser: '#' in the path starts a fragment and the page is not opened. open
   (POSIX/macOS only; Windows takes os.startfile)
10. connections.py:956-967 build_memory_hierarchy keeps an entity whose summary is a list and
    whose name is None, labelled by its id. pass
11. connections.py:1126-1143 top_repos falls back to root children when there are no depth-1
    repo nodes, sorted by files. pass

Not probed here, reported only: duplicate entity names (connections.py:922 name2id keeps the last
entity, so a relation binds to whichever came last; design question for the owner); a lesson whose
id equals an entity id replaces the entity node (connections.py:946 add() overwrites silently;
ids are prefixed by the writer so reachability is low); memory summaries are written into the
graph HTML and TUI pager without redaction (the stored memory graph is itself unredacted at this
tip, the page only reproduces it).

Every root sits under tmp_path with HOME, USERPROFILE and CLAUDE_CONFIG_DIR pointed there. No
subprocess, no network, no real home or account directory, no real claude process.
"""

import json
import os
import urllib.parse

import pytest

from claude_sessions import config, connections, memory as mem, render, store as _store
from claude_sessions import themes
from claude_sessions import agents as _ag
from claude_sessions import ui
from claude_sessions import memory


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / '.claude'))
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    monkeypatch.setattr(config, 'config_dir', str(cfg))
    monkeypatch.setattr(connections, '_discover_repos', lambda root, pf: [])
    monkeypatch.setattr(_ag, 'suggest_agents', lambda *a, **k: [])


@pytest.fixture
def proj(tmp_path):
    root = tmp_path / 'proj'
    root.mkdir()
    (root / 'a.py').write_text('x = 1\n', encoding='utf-8')
    return str(root)


def _minimal_graph(label='root'):
    return {
        'nodes': [{'id': 'root:', 'label': label, 'parent': None, 'type': 'root',
                   'own_files': 0, 'total_files': 0, 'repo': 'root', 'depth': 0, 'rank': 0}],
        'dep_edges': [],
        'meta': {'project_name': 'p', 'counts': {}, 'languages': []},
    }


# ── themes.py ────────────────────────────────────────────────

def test_hex_alpha_short_form_reads_as_its_rgb_part():
    """themes.py:52-54 and 49-50: the alpha nibble of #rgba is dropped, so the colour
    is the same as the 3-digit form."""
    assert themes.hex_to_x256('#7df8') == themes.hex_to_x256('#7df')


@pytest.mark.xfail(strict=True, reason="themes.py:52-54 _rgb: int(h, 16) accepts a '0x' prefix, "
                   "so '#0x1fff' is read as a colour instead of refused (latent: palettes are authored)")
def test_hex_to_x256_refuses_a_0x_prefixed_value():
    with pytest.raises(ValueError):
        themes.hex_to_x256('#0x1fff')


def test_visible_palettes_omits_exactly_the_hidden_ones():
    visible = themes.visible_palettes()
    assert 'default' in visible
    assert set(themes.HIDDEN_PALETTES).isdisjoint(visible)
    assert set(visible) | set(themes.HIDDEN_PALETTES) == set(themes.PALETTES)


def test_every_palette_names_a_skin_that_exists():
    assert all(themes.PALETTES[n]['skin'] in themes.SKINS for n in themes.PALETTES)


# ── connections.py ───────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason="connections.py:1143 connections_screen prints a repo label "
                   "through render.trunc, which keeps escape codes; a directory name with ESC "
                   "reaches the terminal frame (POSIX only)")
def test_connections_screen_top_repo_label_has_no_raw_escape(monkeypatch):
    label = 'evil\x1b[2Jx'
    graph = _minimal_graph()
    graph['nodes'].append({'id': 'dir:x', 'label': label, 'parent': 'root:', 'type': 'repo',
                           'own_files': 0, 'total_files': 3, 'repo': label, 'depth': 1, 'rank': 0})
    graph['meta']['counts'] = {'files': 3}
    frames = []
    monkeypatch.setattr(connections, 'build_hierarchy', lambda *a, **k: graph)
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append('\n'.join(lines)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc',))
    connections.connections_screen('/unused', None, 'proj')
    assert frames
    assert '\x1b[2J' not in ''.join(frames)


@pytest.mark.xfail(strict=True, reason="connections.py:1209-1210 the ask pager gets the model answer "
                   "as raw lines; ESC in the answer reaches the terminal")
def test_ask_answer_control_sequence_is_not_shown_raw(monkeypatch):
    events = iter([('char', 'a'), ('esc',)])
    shown = []
    monkeypatch.setattr(ui, 'wait_event', lambda: next(events))
    monkeypatch.setattr(ui, 'text_input', lambda prompt, default='': 'question')
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, **k: shown.extend(lines))
    monkeypatch.setattr(render, 'render_frame', lambda lines: None)
    monkeypatch.setattr(memory, 'ask_memory',
                        lambda p, f, q: 'answer\x1b]0;title\x07 tail')
    monkeypatch.setattr(connections, 'build_hierarchy', lambda *a, **k: _minimal_graph())
    connections.connections_screen('/unused', None, 'proj')
    assert shown
    assert all('\x1b' not in line for line in shown)


@pytest.mark.xfail(strict=True, reason="connections.py:1014-1017 _script_json does not escape '<!--'; "
                   "'<!--<script>' in a label puts the comment opener into the inline script "
                   "(low: no breakout, but the page's closing tags are swallowed)")
def test_render_html_does_not_put_a_comment_opener_into_the_script():
    baseline = connections.render_html(_minimal_graph('plain')).count('<!--')
    html = connections.render_html(_minimal_graph('<!--<script>'))
    assert html.count('<!--') == baseline


@pytest.mark.xfail(strict=True, reason="connections.py:365-369 build_hierarchy returns a cached graph "
                   "whose meta signature matches without checking nodes or counts; the screen then "
                   "indexes graph['meta']['counts'] and fails")
def test_cache_with_matching_signature_but_no_counts_is_not_served(proj):
    built = connections.build_hierarchy(proj)
    sig = built['meta']['signature']
    cache = _store.workfile(proj, connections._CACHE_NAME)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump({'meta': {'signature': sig}}, f)
    served = connections.build_hierarchy(proj)
    assert 'nodes' in served
    assert 'counts' in served['meta']


@pytest.mark.xfail(strict=True, reason="connections.py:1109 open_graph non-startfile branch builds "
                   "'file://' + raw path; a '#' in the directory starts a URL fragment and the "
                   "browser opens the wrong file (POSIX/macOS only)")
def test_open_graph_posix_url_keeps_the_whole_path(tmp_path, monkeypatch):
    monkeypatch.delattr(os, 'startfile', raising=False)
    d = tmp_path / 'p#1'
    d.mkdir()
    f = d / 'connections-graph.html'
    f.write_text('<!doctype html>', encoding='utf-8')
    opened = []
    monkeypatch.setattr('webbrowser.open', lambda url, *a, **k: opened.append(url) or True)
    ok, err = connections.open_graph(str(f))
    assert ok and not err
    assert urllib.parse.urlsplit(opened[0]).fragment == ''


def test_memory_entity_with_list_summary_and_no_name_keeps_its_node(proj):
    doc = {'entities': [{'id': 'entity:a', 'type': 'component', 'repo': 'r', 'module': 'm',
                         'summary': ['not', 'text'], 'name': None}],
           'relations': [], 'pending_units': 0}
    p = os.path.join(proj, mem.MEM_SUBDIR, mem.GRAPH_NAME)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(doc, f)
    g = connections.build_memory_hierarchy(proj)
    node = next(n for n in g['nodes'] if n['id'] == 'entity:a')
    assert node['label'] == 'entity:a'


def test_top_repos_falls_back_to_root_children_when_no_repo_nodes():
    g = _minimal_graph()
    g['nodes'] += [
        {'id': 'dir:big', 'label': 'big', 'parent': 'root:', 'type': 'dir',
         'total_files': 9, 'rank': 0, 'depth': 1},
        {'id': 'dir:small', 'label': 'small', 'parent': 'root:', 'type': 'dir',
         'total_files': 2, 'rank': 0, 'depth': 1},
    ]
    assert [n['id'] for n in connections.top_repos(g, 8)] == ['dir:big', 'dir:small']
