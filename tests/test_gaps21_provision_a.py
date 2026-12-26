"""T-1675: gap probes for claude_sessions/provision.py at worktree tip pv20-fxe3.

Probes: report() on a clean state and on a state with work, the three main()
gates (no --yes, --dry-run, --yes and the clean exit), the statusline apply step
where it is asked for and where it is not, and diff() over real hand-edited
settings.json and CLAUDE.md files.

Already pinned, not repeated: diff() per-account sets and union
(test_gaps6_claude_sessions_provision_a.py), apply() review gate, kinds filter, hook
save, agent OSError, skill and claude_md results (test_gaps6_claude_sessions_provision_b.py),
non-mapping hooks and duplicate hook keys (test_gaps12_provision_a.py).

Seams: hooks.account_dirs, plugins.installed/known_marketplaces and
statusline.is_installed are faked; provision.diff and provision.apply are faked
for the main() tests; statusline.install is faked. Every file lives under tmp_path.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import hooks, plugins, statusline, provision as p  # noqa: E402


def _row(name, **missing):
    m = {'marketplaces': [], 'plugins': [], 'hooks': [], 'agents': [], 'skills': [],
         'statusline': False, 'claude_md': False}
    m.update(missing)
    todo = sum(len(v) if isinstance(v, list) else int(bool(v)) for v in m.values())
    have = {'marketplaces': 1, 'plugins': 0, 'hooks': 0, 'agents': 0, 'skills': 0,
            'statusline': False, 'claude_md': False}
    return {'name': name, 'dir': name, 'have': have, 'missing': m, 'todo': todo}


def _diff(*rows):
    return {'accounts': list(rows), 'clean': not any(r['todo'] for r in rows),
            'plugin_sources': {}}


def _no_apply(*a, **k):
    raise AssertionError('apply ran')


def test_report_of_a_clean_state_is_the_table_and_one_line():
    lines = p.report(_diff(_row('default'), _row('work')))
    assert lines[0].split() == ['account', 'plugins', 'mkts', 'hooks', 'stline',
                                'agents', 'skills', 'CLAUDE.md']
    assert lines[-1] == '  Every account already has everything. Nothing to do.'
    assert not any('to add' in line for line in lines)


def test_report_prints_every_hook_command_in_full():
    """T-9019.F2: --yes applies hooks right after this report, so the report
    must show each hook's whole command text, not a 40-character cut."""
    cmd = 'python -m tool --flag ' + 'x' * 200 + ' END'
    lines = p.report(_diff(_row('work', hooks=['Stop ' + cmd])))
    assert cmd in '\n'.join(lines)


def test_report_lists_only_accounts_with_work_and_names_each_kind():
    lines = p.report(_diff(
        _row('default'),
        _row('work', marketplaces=['m'], plugins=['p@m'], hooks=['Stop run'],
             agents=['a.md'], skills=['s'], statusline=True, claude_md=True)))
    stripped = [' '.join(line.split()) for line in lines]
    assert 'work — 7 to add' in stripped
    assert not any(line.startswith('default') and 'to add' in line for line in stripped)
    assert 'plugins: p@m' in stripped
    assert 'statusline: install' in stripped
    assert 'CLAUDE.md: copy global instructions' in stripped


def test_main_without_yes_shows_the_plan_and_applies_nothing(monkeypatch, capsys):
    monkeypatch.setattr(p, 'diff', lambda: _diff(_row('work', plugins=['p@m'])))
    monkeypatch.setattr(p, 'apply', _no_apply)
    assert p.main([]) == 0
    out = capsys.readouterr().out
    assert 'work — 1 to add' in out
    assert 'Re-run with --yes' in out


def test_dry_run_with_yes_still_applies_nothing(monkeypatch, capsys):
    monkeypatch.setattr(p, 'diff', lambda: _diff(_row('work', plugins=['p@m'])))
    monkeypatch.setattr(p, 'apply', _no_apply)
    assert p.main(['--yes', '--dry-run']) == 0
    out = capsys.readouterr().out
    assert 'Re-run with --yes' not in out
    assert '  OK ' not in out and '  ERR ' not in out


def test_main_yes_prints_one_ok_or_err_line_per_step(monkeypatch, capsys):
    monkeypatch.setattr(p, 'diff', lambda: _diff(_row('work', plugins=['p@m'],
                                                       agents=['a.md'])))
    seen = {}

    def fake_apply(d=None, kinds=None, review=None, progress=None):
        seen['d'] = d
        return [('work', 'plugins', 'p@m: boom', False),
                ('work', 'agents', 'a.md', True)]
    monkeypatch.setattr(p, 'apply', fake_apply)
    assert p.main(['--yes']) == 1         # one step failed
    assert seen['d']['accounts'][0]['name'] == 'work'
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith('  ERR work') and line.endswith('p@m: boom') for line in lines)
    assert any(line.startswith('  OK  work') and line.endswith('a.md') for line in lines)


def test_main_on_a_clean_state_returns_zero_without_apply(monkeypatch, capsys):
    monkeypatch.setattr(p, 'diff', lambda: _diff(_row('default'), _row('work')))
    monkeypatch.setattr(p, 'apply', _no_apply)
    assert p.main(['--yes']) == 0
    assert 'Nothing to do' in capsys.readouterr().out


def test_statusline_is_installed_only_where_missing_and_only_when_asked(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [])
    installs = []

    def install(cfgdir=None):
        installs.append(cfgdir)
        return True, 'statusline ok'
    monkeypatch.setattr(statusline, 'install', install)
    a, b = str(tmp_path / 'a'), str(tmp_path / 'b')
    d = {'accounts': [dict(_row('a', statusline=True), dir=a),
                      dict(_row('b'), dir=b)],
         'clean': False, 'plugin_sources': {}}
    assert p.apply(d, kinds=('agents',)) == []
    assert installs == []
    done = p.apply(d)
    assert installs == [a]
    assert done == [('a', 'statusline', 'statusline ok', True)]


def test_diff_reads_hand_edited_files_and_counts_a_blank_claude_md_as_missing(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    a, b = tmp_path / 'a', tmp_path / 'b'
    a.mkdir()
    b.mkdir()
    (a / 'settings.json').write_text(json.dumps({'hooks': 'junk'}), encoding='utf-8')
    (a / 'CLAUDE.md').write_text('   \n\n', encoding='utf-8')
    (b / 'settings.json').write_text(json.dumps({'hooks': {'Stop': [
        {'hooks': [{'type': 'command', 'command': 'run-it'}]}]}}), encoding='utf-8')
    (b / 'CLAUDE.md').write_text('# rules\n', encoding='utf-8')
    monkeypatch.setattr(hooks, 'account_dirs', lambda: [('a', str(a)), ('b', str(b))])
    monkeypatch.setattr(plugins, 'installed', lambda cfg_dir=None: [])
    monkeypatch.setattr(plugins, 'known_marketplaces', lambda cfg_dir=None: [])
    monkeypatch.setattr(statusline, 'is_installed', lambda cfgdir=None: False)
    d = p.diff()
    ra, rb = d['accounts']
    assert ra['have']['claude_md'] is False and ra['missing']['claude_md'] is True
    assert rb['have']['claude_md'] is True and rb['missing']['claude_md'] is False
    assert len(ra['missing']['hooks']) == 1 and ra['missing']['hooks'][0].startswith('Stop ')
    assert rb['missing']['hooks'] == []
    assert ra['todo'] == 2 and d['clean'] is False
