"""A project's claude-settings.json reaches Claude Code on every launch path, and only from
the account's project folder."""

import os
import subprocess

import pytest

from claude_sessions import config, context_inject, gui_api, harnesses, launch, plan_execute, proc, ui
from claude_sessions.paths import encode_component

SID = '11111111-2222-3333-4444-555555555555'


def _launch(repo, acct, enc, folder, sent):
    opts = dict.fromkeys(('effort', 'model', 'perm', 'name', 'worktree', 'agent', 'prompt',
                          'provider', 'provider_model', 'sandbox'), '')
    return launch.build_launch_command(repo, enc, 'new', dict(opts, cfgdir=acct))[0]


def _plan(repo, acct, enc, folder, sent):
    return plan_execute.build_exec_launch(repo, folder, 'task', '', cfgdir=acct)[0]


def _gui_hand_off(repo, acct, enc, folder, sent):
    gui_api.api_inject_launch(None, {'path': repo, 'enc': enc, 'sid': SID, 'cfgdir': acct,
                                     'target_cfgdir': acct, 'account': 'work'})
    return sent[0]


def _tui_hand_off(repo, acct, enc, folder, sent):
    context_inject.run(repo, folder, 'repo')
    return sent[0]


@pytest.mark.parametrize('path', [_launch, _plan, _gui_hand_off, _tui_hand_off])
@pytest.mark.parametrize('present', [True, False])
def test_every_launch_path_passes_the_projects_settings(monkeypatch, tmp_path, path, present):
    repo, acct = tmp_path / 'repo', tmp_path / 'acct'
    repo.mkdir()
    enc = encode_component(str(repo))
    folder = acct / 'projects' / enc
    folder.mkdir(parents=True)
    (repo / 'claude-settings.json').write_text('{}', encoding='utf-8')     # never read
    if present:
        (folder / 'claude-settings.json').write_text('{}', encoding='utf-8')
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(acct))
    monkeypatch.setattr(config, 'config_dir', str(acct))
    sent = []
    for m in (config, launch):
        monkeypatch.setattr(m, 'get_claude_exe', lambda: 'C:/fake/claude.exe')
    monkeypatch.setattr(config, 'launch_defaults', lambda e: ('', ''))
    monkeypatch.setattr(harnesses, 'of', lambda d=None: harnesses.descriptor('claude'))
    monkeypatch.setattr(gui_api, '_known_repo', lambda p: p)
    monkeypatch.setattr(gui_api, '_cfgdir_ok', lambda c: c == str(acct))
    monkeypatch.setattr(context_inject, '_write_context_file',
                        lambda p, f, s, a: (str(tmp_path / 'ctx.md'), 'T'))
    monkeypatch.setattr(context_inject, 'find_sessions_across_accounts',
                        lambda p: [('acct', 'F', SID, 0, 'pv', 'T')])
    monkeypatch.setattr(context_inject, '_pick_target_account', lambda pf: (str(acct), 'acct'))
    monkeypatch.setattr(ui, 'menu', lambda items, t: items[0][1])
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: None)
    monkeypatch.setattr(ui, '_cls', lambda: None)
    monkeypatch.setattr(proc, 'spawn_terminal',
                        lambda args, **kw: sent.append(args) or (object(), ''))
    monkeypatch.setattr(subprocess, 'call', lambda args, **kw: sent.append(args) or 0)
    args = path(str(repo), str(acct), enc, str(folder), sent)
    if present:
        assert args[args.index('--settings') + 1] == os.path.join(str(folder),
                                                                  'claude-settings.json')
    else:
        assert '--settings' not in args
