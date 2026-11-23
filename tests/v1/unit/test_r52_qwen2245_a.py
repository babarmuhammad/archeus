"""R52 T-2245 Qwen findings: strict xfail probes for the ones that hold in the code.

F3 (decisions accumulator) is already probed in test_r52_t2240_a.py (owner question 328).
Each probe states the behaviour the finding says is right. A probe flips to a plain test
when its guard lands; the ones kept xfail are owner decisions.
"""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, ROOT)

from archeus.core.application import resources as RS   # noqa: E402
from archeus.core.execution import canonical as C      # noqa: E402
from archeus.node import mxc_schema as ms              # noqa: E402
from claude_sessions import config                     # noqa: E402
from claude_sessions import conventions, ctxaudit, gui, hooks, mcp, store, workspace  # noqa: E402

_cfg = config


# ── F4: a corrupt working copy must not hide a healthy mirror (load_memory reads it so) ──

def test_f4_corrupt_working_copy_does_not_hide_the_mirror(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    proj = tmp_path / 'proj'
    folder = os.path.join(store.projects_root(str(cfg)), 'E1')
    mirror = store.workfile(folder, 'memory', 'graph.json')
    work = store.workfile(str(proj), 'memory', 'graph.json')
    for p in (mirror, work):
        os.makedirs(os.path.dirname(p))
    with open(work, 'w', encoding='utf-8') as f:
        f.write('{"entities": [')
    with open(mirror, 'w', encoding='utf-8') as f:
        f.write('{"entities": [{"type": "lesson", "summary": "x"}]}')
    monkeypatch.setattr(gui, 'list_projects', lambda: [{'encoded': 'E1', 'path': str(proj)}])
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(cfg))])
    assert [k for k, *_ in conventions._iter_project_graphs()] == ['E1']


# ── F5 (owner): a quoted git subcommand keeps only the exec label, not destructive ──

@pytest.mark.parametrize('command', [
    "git 'clean' -fdx ../../sibling",
    'git "push" --force origin main',
    "git 'reset' --hard",
])
def test_f5_quoted_git_destructive_subcommand_keeps_the_destructive_class(tmp_path, command):
    (acts, held), _ = C.canonicalise_hook('Bash', command,
                                          {'workdir': str(tmp_path), 'branch': None})
    assert any(a.action_class == 'destructive' for a in acts), [a.action_class for a in acts]


def test_f5_quoted_git_clean_keeps_the_destructive_class(tmp_path):
    (acts, held), _ = C.canonicalise_hook('Bash', '"git" clean -fd',
                                          {'workdir': str(tmp_path), 'branch': None})
    assert any(a.action_class == 'destructive' for a in acts), [a.action_class for a in acts]


@pytest.mark.xfail(strict=True, reason="Q357 residue: a quote inside the subcommand word makes the "
                   "scanner hold the line, and the held label falls back to exec")
def test_f5_quote_inside_the_git_subcommand_word_keeps_the_destructive_class(tmp_path):
    cmd = 'git c' + '"l"' + 'ean -fd'
    (acts, held), _ = C.canonicalise_hook('Bash', cmd, {'workdir': str(tmp_path), 'branch': None})
    assert any(a.action_class == 'destructive' for a in acts), [a.action_class for a in acts]


# ── F8: an unchanged reading without resets_at is a no-op, not a KeyError ──

def test_f8_unchanged_reading_without_resets_at_is_a_no_op(monkeypatch):
    monkeypatch.setattr(RS, 'latest_usage', lambda conn, acc: {
        'windows': {'5h': 12.0}, 'resets_at': {}, 'observed_at': 100.0, 'source': 'usage_api'})
    inserted = []

    class _Tx:
        conn = None

        def insert(self, entity, actor=None):
            inserted.append(entity)

        def append(self, event):
            return event

    RS.observe(_Tx(), actor='a', readings={'acc_1': {
        'windows': {'5h': 12.0}, 'observed_at': 100.0, 'source': 'usage_api'}})
    assert inserted == []


# ── F10: schema patterns and bounds are checked at registration ──

def test_f10_invalid_pattern_is_refused_at_registration():
    with pytest.raises(ms.SchemaError):
        ms.validator({'type': 'string', 'pattern': '('})


def test_f10_unsatisfiable_item_bounds_are_refused_at_registration():
    with pytest.raises(ms.SchemaError):
        ms.validator({'type': 'array', 'minItems': 5, 'maxItems': 1})


def test_f10_negative_bound_message_says_non_negative():
    with pytest.raises(ms.SchemaError, match='non-negative integer'):
        ms.validator({'type': 'string', 'maxLength': -1})


# ── F12 (owner): an uncapped session list (cap 0) gets no warning on the audit screen ──

@pytest.fixture
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / '.claude'))
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus'))
    monkeypatch.setattr(hooks, '_load', lambda cfgdir=None: {})
    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [])
    monkeypatch.setattr(mcp, '_mcp_ready', False, raising=False)
    monkeypatch.setattr(_cfg, 'all_config_dirs', lambda: [])


def test_f12_uncapped_session_list_is_flagged(tmp_path, _isolated):
    proj = tmp_path / 'proj'
    proj.mkdir()
    text = ('# Notes\n' + _cfg._SESSIONS_START + '\n'
            + ''.join('- topic %d\n' % i for i in range(3)) + _cfg._SESSIONS_END + '\n')
    (proj / 'CLAUDE.md').write_text(text, encoding='utf-8')
    row = [i for i in ctxaudit.audit_items(str(proj), str(tmp_path / 'folder'),
                                           settings={'claude_md_sessions_cap': 0})
           if 'session topics' in i['label']][0]
    assert row['warnings'], 'no warning for 3 uncapped session entries'
