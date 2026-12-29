"""T-1289: claude_sessions/context_inject.py lines 103-197 at 6bbd3b44.

Selected candidates, not measured coverage. Probes ranked denial/fail-closed
first, then boundaries, then error paths:

1. 122 source menu Cancel stops before the target picker, write, env and spawn
   -> test_source_menu_cancel_stops_before_the_target_picker
2. 130 target Cancel makes no context write and no CLI lookup or spawn (both harness branches)
   -> test_target_cancel_writes_nothing_and_looks_up_no_cli
3. 135 a failed context write blocks both launch branches
   -> test_context_write_failure_blocks_both_launch_branches
4. 148 alternate builder gets the chosen target, choice 'new', inert pointer; RuntimeError gives False
   -> test_alternate_builder_gets_the_chosen_target_and_an_inert_pointer
5. 167 claude branch pins the target home (passing) and scrubs the API key shadow (strict xfail)
   -> test_claude_branch_pins_the_target_home / test_claude_branch_scrubs_the_api_key_shadow
6. 168 extra PATH and add-dirs come from the target folder
   -> test_extra_path_and_add_dirs_come_from_the_target_folder
7. 180 a failed system-prompt merge refuses the launch
   -> test_system_prompt_merge_failure_refuses_the_launch
8. 194 claude branch spawn failure must not report launched (strict xfail)
   -> test_claude_branch_spawn_failure_is_not_a_launch
9. 156 alternate branch spawn failure must not report success (strict xfail); argv, cwd, env exact
   -> test_alternate_spawn_failure_is_not_a_launch / test_alternate_argv_cwd_env_are_exact
10. 183 model and permission come from project policy; dash-led add-dir values are refused (strict xfail)
   -> test_model_and_permission_come_from_project_policy / test_dash_led_add_dir_is_refused

Closest existing tests (tests/test_context_inject.py; test_p05_seams.py has no
context_inject spawn case):
test_inject_launches_under_chosen_target_account and
test_injected_session_launches_in_the_default_permission_mode cover the happy
launch; test_unreadable_base_prompt_refuses_the_inject_launch covers a read
failure of the base prompt (probe 7 covers the write side);
test_missing_executable_on_a_non_claude_target_names_the_real_failure covers
the RuntimeError (probe 4) for a missing executable only. None assert a spawn
failure's return value or the dash-led add-dir value.

Seams faked: ui.menu, ui.flash, ui._cls; sessions functions; harnesses.instances
and of; _write_context_file; main.build_launch_command; subprocess.call;
system_prompt.merged_system_prompt; config.get_claude_exe and launch_defaults.
"""

import glob
import os
import subprocess
from types import SimpleNamespace

import pytest

from claude_sessions import config as config_mod
from claude_sessions import context_inject as ci
from claude_sessions import harnesses, main, store, system_prompt, ui
from claude_sessions import sessions as sessions_mod
from claude_sessions.paths import encode_component

SID = 'aaaa0000-0000-0000-0000-000000000000'
EXE = os.path.join('C:', 'bin', 'claude.exe')
BODY = 'SECRET-BODY-TEXT'


def _world(monkeypatch, tmp_path, target_harness='claude'):
    cfg = {n: str(tmp_path / (n + '-cfg')) for n in ('src', 'tgt')}
    proj = str(tmp_path / 'proj')
    os.makedirs(proj)
    enc = encode_component(proj)
    folders = {n: os.path.join(cfg[n], 'projects', enc) for n in cfg}
    for f in folders.values():
        os.makedirs(f)

    monkeypatch.setattr(harnesses, 'instances',
                        lambda: [('src', cfg['src'], 'claude'), ('tgt', cfg['tgt'], 'claude')])
    monkeypatch.setattr(harnesses, 'of',
                        lambda cfgdir=None: {**harnesses.descriptor('claude'),
                                             'id': target_harness if cfgdir == cfg['tgt'] else 'claude'})
    monkeypatch.setattr(sessions_mod, 'account_folders_for',
                        lambda e: [(n, folders[n]) for n in cfg])
    monkeypatch.setattr(sessions_mod, 'scan_sessions', lambda folder: [(100, SID, 'p', 1)])
    monkeypatch.setattr(sessions_mod, 'load_name', lambda folder, sid: 'Alpha')
    monkeypatch.setattr(sessions_mod, 'get_session_title', lambda path: None)
    monkeypatch.setattr(sessions_mod, 'load_add_dirs', lambda folder: [])
    monkeypatch.setattr(sessions_mod, 'read_extra_paths', lambda folder: [])
    monkeypatch.setattr(config_mod, 'get_claude_exe', lambda: EXE)
    monkeypatch.setattr(config_mod, 'launch_defaults', lambda enc='': (None, None))
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', lambda sp, p, out: out)
    monkeypatch.setattr(ui, '_cls', lambda: None)
    flashes = []
    monkeypatch.setattr(ui, 'flash', lambda msg, **k: flashes.append((msg, k)))
    monkeypatch.setattr(ui, 'menu', _menu_queue([0, ('tgt', cfg['tgt'])]))

    spawned = []
    monkeypatch.setattr(subprocess, 'call',
                        lambda args, **k: spawned.append((args, k)) or 0)
    built = []
    monkeypatch.setattr(main, 'build_launch_command',
                        lambda *a, **k: built.append((a, k)) or (['codex', 'run'], {'X': '1'}, None))
    written = []

    def write(project_path, folder, sid, acct):
        written.append((folder, sid, acct))
        ctx = os.path.join(project_path, 'injected-context-stub.md')
        os.makedirs(os.path.dirname(ctx), exist_ok=True)
        with open(ctx, 'w', encoding='utf-8') as f:
            f.write(BODY)
        return ctx, 'Alpha'
    monkeypatch.setattr(ci, '_write_context_file', write)
    return SimpleNamespace(cfg=cfg, proj=proj, enc=enc, folders=folders, spawned=spawned,
                           built=built, written=written, flashes=flashes)


def _menu_queue(answers):
    queue = list(answers)

    def menu(items, title, *a, **k):
        if not queue:
            raise AssertionError('unexpected menu: ' + title)
        return queue.pop(0)
    return menu


def _pop_menus(monkeypatch, answers):
    monkeypatch.setattr(ui, 'menu', _menu_queue(answers))


def _run(w):
    return ci.run(w.proj, w.folders['src'], 'proj')


# ── the cancel paths write nothing and spawn nothing ──

def test_source_menu_cancel_stops_before_the_target_picker(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    _pop_menus(monkeypatch, [None])
    monkeypatch.setattr(ci, '_pick_target_account',
                        lambda *a: pytest.fail('target picker after source cancel'))
    assert _run(w) is False
    assert w.written == [] and w.spawned == [] and w.built == []


@pytest.mark.parametrize('target_harness', ['claude', 'codex'])
def test_target_cancel_writes_nothing_and_looks_up_no_cli(monkeypatch, tmp_path, target_harness):
    w = _world(monkeypatch, tmp_path, target_harness)
    _pop_menus(monkeypatch, [0, None])
    lookups = []
    monkeypatch.setattr(config_mod, 'get_claude_exe', lambda: lookups.append('exe') or EXE)
    monkeypatch.setattr(main, 'build_launch_command',
                        lambda *a, **k: lookups.append('build') or (['x'], {}, None))
    assert _run(w) is False
    assert w.written == [] and lookups == [] and w.spawned == []
    assert not glob.glob(os.path.join(w.proj, store.WORKDIR, 'injected-context-*.md'))


@pytest.mark.parametrize('target_harness', ['claude', 'codex'])
@pytest.mark.xfail(strict=True, reason='OWNER: run() catches the context write OSError and flashes it (context_inject.py:173-176, since 135169f9) instead of raising; these tests expect the raise. Recommend keeping the flash and asserting no launch plus the flash message.')
def test_context_write_failure_blocks_both_launch_branches(monkeypatch, tmp_path, target_harness):
    w = _world(monkeypatch, tmp_path, target_harness)
    _pop_menus(monkeypatch, [0, ('tgt', w.cfg['tgt'])])

    def broken(*a, **k):
        raise OSError('disk full')
    monkeypatch.setattr(ci, '_write_context_file', broken)
    with pytest.raises(OSError):
        _run(w)
    assert w.spawned == [] and w.built == []


# ── the alternate harness: explicit target, inert pointer, exact spawn ──

def test_alternate_builder_gets_the_chosen_target_and_an_inert_pointer(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path, target_harness='codex')
    assert _run(w) is True
    (args, kw), = w.built
    assert args[0] == w.proj and args[1] == w.enc and args[2] == 'new'
    opts = args[3]
    assert opts['cfgdir'] == w.cfg['tgt']
    assert 'injected-context-stub.md' in opts['prompt'] and BODY not in opts['prompt']
    assert kw == {}


def test_alternate_argv_cwd_env_are_exact(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path, target_harness='codex')
    assert _run(w) is True
    assert w.spawned == [(['codex', 'run'], {'cwd': w.proj, 'env': {'X': '1'}})]


def test_alternate_builder_runtime_error_is_a_refusal_without_spawn(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path, target_harness='codex')

    def refuse(*a, **k):
        raise RuntimeError('no codex binary')
    monkeypatch.setattr(main, 'build_launch_command', refuse)
    assert _run(w) is False
    assert w.spawned == []
    assert w.flashes and w.flashes[0][0] == 'no codex binary'


def test_alternate_spawn_failure_is_not_a_launch(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path, target_harness='codex')

    def boom(args, **k):
        raise OSError('spawn failed')
    monkeypatch.setattr(subprocess, 'call', boom)
    assert _run(w) is False


# ── the claude branch: env pin, extra PATH, prompt merge, spawn ──

def test_claude_branch_pins_the_target_home(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', w.cfg['src'])
    assert _run(w) is True
    (args, kw), = w.spawned
    assert kw['env']['CLAUDE_CONFIG_DIR'] == w.cfg['tgt']
    assert kw['cwd'] == w.proj and '--append-system-prompt-file' in args


def test_claude_branch_scrubs_the_api_key_shadow(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'synthetic-key-value')
    _run(w)
    (args, kw), = w.spawned
    assert 'ANTHROPIC_API_KEY' not in kw['env']


def test_extra_path_and_add_dirs_come_from_the_target_folder(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    seen = {'extra': [], 'dirs': []}

    def extra(folder):
        seen['extra'].append(folder)
        return ['EXTRA-BIN']

    def dirs(folder):
        seen['dirs'].append(folder)
        return []
    monkeypatch.setattr(sessions_mod, 'read_extra_paths', extra)
    monkeypatch.setattr(sessions_mod, 'load_add_dirs', dirs)
    assert _run(w) is True
    tgt_folder = store.project_folder(w.cfg['tgt'], w.enc)
    assert seen == {'extra': [tgt_folder], 'dirs': [tgt_folder]}
    (args, kw), = w.spawned
    assert kw['env']['PATH'].startswith('EXTRA-BIN' + os.pathsep)


def test_system_prompt_merge_failure_refuses_the_launch(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)

    def no_write(sp, pointer, out):
        raise OSError('merged prompt not writable')
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', no_write)
    assert _run(w) is False
    assert w.spawned == []
    assert len(w.flashes) == 1 and w.flashes[0][1].get('ok') is False


def test_claude_branch_spawn_failure_is_not_a_launch(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)

    def boom(args, **k):
        raise OSError('spawn failed')
    monkeypatch.setattr(subprocess, 'call', boom)
    assert _run(w) is False


def test_model_and_permission_come_from_project_policy(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    monkeypatch.setattr(config_mod, 'launch_defaults', lambda enc='': ('m-test', 'plan'))
    assert _run(w) is True
    (args, kw), = w.spawned
    assert args[args.index('--model') + 1] == 'm-test'
    assert args[args.index('--permission-mode') + 1] == 'plan'
    assert args[0] == EXE


def test_dash_led_add_dir_is_refused(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    os.makedirs('-x-dir')
    os.makedirs('plain-dir')
    monkeypatch.setattr(sessions_mod, 'load_add_dirs', lambda folder: ['-x-dir', 'plain-dir'])
    _run(w)
    (args, kw), = w.spawned
    assert '-x-dir' not in args


def test_alternate_spawn_failure_argv_does_not_use_a_shell(monkeypatch, tmp_path):
    w = _world(monkeypatch, tmp_path, target_harness='codex')
    _run(w)
    (args, kw), = w.spawned
    assert kw.get('shell') is None


BUILT_ARGV = ['codex-test-bin', 'exec', '--ask-for-approval', 'never']


CLAUDE_HOME_ENV = harnesses.descriptor('claude')['home_env']


SHADOW_KEY = harnesses.descriptor('claude')['env_pops'][0]


SHADOW_VALUE = 'synthetic-shadow-key-not-a-real-secret'


AMBIENT_PATH = os.path.join('C:', 'synth', 'bin')


SRC_PICK = 0


TITLES = {'INJECT CONTEXT FROM SESSION': 'menu:source',
          'LAUNCH NEW SESSION UNDER WHICH ACCOUNT?': 'menu:target'}


def _target_pick(w):
    """The menu payload _pick_target_account hands back: (name, home) for 'tgt'."""
    return ('tgt', w.homes['tgt'])


def _run_under_target(w):
    """Source session 0, launch under the 'tgt' account — the happy path's two answers."""
    return _run_r53(w, [SRC_PICK, _target_pick(w)])


def _ctx_files(w):
    return glob.glob(os.path.join(w.proj, store.WORKDIR, 'injected-context-*.md'))


def _seed_stale_context(w, name='injected-context-000-OLD.md'):
    """A previous injection the new session has not read yet — the file a silent reuse
    would hand the next launch instead of the one that just failed to be written."""
    ctx_dir = os.path.join(w.proj, store.WORKDIR)
    os.makedirs(ctx_dir, exist_ok=True)
    stale = os.path.join(ctx_dir, name)
    with open(stale, 'w', encoding='utf-8') as handle:
        handle.write('STALE')
    return stale


@pytest.mark.parametrize('target_id', ['claude', 'codex'])
def test_target_account_cancel_writes_nothing_and_looks_up_no_cli(monkeypatch, tmp_path,
                                                                   target_id):
    """Catches: deleting 140-141, or moving the target folder / context write above
    them — on either launch branch, which is why both ids are run."""
    w = _world_r53(monkeypatch, tmp_path, target_id=target_id)
    assert _run_r53(w, [SRC_PICK, None]) is False
    assert [title for title, _items in w.menus] == ['INJECT CONTEXT FROM SESSION',
                                                    'LAUNCH NEW SESSION UNDER WHICH ACCOUNT?']
    assert w.menus[1][1][-1] == ('Cancel', None)
    # every entry must carry ITS OWN home as the payload, and the account in use today
    # must be the one ENTER picks: a label/payload shift here launches somebody else's
    # account while the screen shows the name the user chose
    assert [label for label, _p in w.menus[1][1]][0].startswith('[cur]  ')
    assert [p for _l, p in w.menus[1][1]] == [('cur', w.homes['cur']),
                                             ('src', w.homes['src']),
                                             ('tgt', w.homes['tgt']), None]
    assert w.written == [] and w.ctx_paths == [] and _ctx_files(w) == []
    assert w.folders_built == [] and w.of_calls == []
    assert w.exe_lookups == [] and w.env_for == [] and w.merged == []
    assert w.built == [] and w.spawned == [] and w.cls == []
    # the chosen account's home keeps exactly the shape the fixture gave it: no new
    # entry beside `projects`, and nothing written inside its project folder
    assert os.listdir(w.homes['tgt']) == ['projects']
    assert os.listdir(w.folders['tgt']) == []


@pytest.mark.parametrize('target_id', ['claude', 'codex'])
@pytest.mark.xfail(strict=True, reason='OWNER: run() catches the context write OSError and flashes it (context_inject.py:173-176, since 135169f9) instead of raising; these tests expect the raise. Recommend keeping the flash and asserting no launch plus the flash message.')
def test_a_failed_context_write_launches_nothing_and_reuses_no_stale_context(
        monkeypatch, tmp_path, target_id):
    """Catches: a try/except around 145 that lets run() launch on with the pointer of
    an earlier injection still sitting in the project's work directory."""
    w = _world_r53(monkeypatch, tmp_path, target_id=target_id)
    stale = _seed_stale_context(w)
    w.write_raises = OSError(28, 'no space left on device')
    with pytest.raises(OSError):
        _run_under_target(w)
    assert w.written == [] and w.ctx_paths == []
    assert w.spawned == [] and w.built == [] and w.merged == []
    assert w.env_for == [] and w.exe_lookups == [] and w.cls == []
    assert not [b for b in w.built if stale in b[3].get('prompt', '')]
    assert not [m for m in w.merged if stale in m[1]]
    assert os.path.isfile(stale)                  # nothing of the old session was eaten


def test_the_alternate_builder_is_asked_for_the_chosen_target_only(monkeypatch, tmp_path):
    """Catches: 148 deciding the harness from the source or current home, 158 passing
    anything but the chosen cfgdir, or the transcript body leaking into the argv."""
    w = _world_r53(monkeypatch, tmp_path, target_id='codex')
    assert _run_under_target(w) is True
    assert w.of_calls == [w.homes['tgt']]
    (path, encoded, choice, opts), = w.built
    assert (path, encoded, choice) == (w.proj, w.enc, 'new')
    assert set(opts) == {'cfgdir', 'prompt'}
    assert opts['cfgdir'] == w.homes['tgt']
    assert opts['cfgdir'] not in (w.homes['src'], w.homes['cur'])
    pointer = opts['prompt']
    assert w.ctx_paths[0].replace(os.sep, '/') in pointer   # the file, not its contents
    assert BODY_r53 not in pointer
    assert 'src' in pointer and 'Alpha' in pointer          # provenance of the source
    (args, kw), = w.spawned
    assert args == BUILT_ARGV and kw['cwd'] == w.proj
    assert kw['env'] == {'CODEX_HOME': w.homes['tgt']}
    # a Codex launch does not consult the Claude Code executable, its env builder,
    # the Claude prompt merger or the project's Claude-only path additions
    assert w.exe_lookups == [] and w.env_for == [] and w.merged == []
    assert w.extra_reads == [] and w.add_dir_reads == []


def test_the_alternate_builder_refusal_is_a_false_without_a_spawn_or_a_screen_clear(
        monkeypatch, tmp_path):
    """Catches: dropping the 159-161 handler, or returning True after the flash."""
    w = _world_r53(monkeypatch, tmp_path, target_id='codex')
    w.build_raises = RuntimeError('codex not found')
    assert _run_under_target(w) is False
    assert w.flashes == [('codex not found', False, 1.8)]
    assert w.spawned == [] and w.cls == []


@pytest.mark.parametrize('target_id,steps', [
    ('claude', ['menu:source', 'menu:target', 'folder', 'write', 'of', 'exe',
                'account_env', 'extras', 'defaults', 'merge', 'add_dirs', 'cls', 'spawn']),
    ('codex', ['menu:source', 'menu:target', 'folder', 'write', 'of', 'build', 'cls',
               'spawn']),
])
def test_the_launch_steps_happen_in_that_order(monkeypatch, tmp_path, target_id, steps):
    """Catches: the context file being written before the account is chosen, the harness
    branch being taken before the target is known, the screen being cleared or the CLI
    spawned before the merged prompt exists, and any Claude-only lookup creeping into the
    other harness's branch."""
    w = _world_r53(monkeypatch, tmp_path, target_id=target_id)
    w.model, w.perm = 'm-test', 'plan'
    assert _run_under_target(w) is True
    assert w.order == steps


def test_the_claude_child_env_is_built_from_the_target_home_only(monkeypatch, tmp_path):
    """Catches: 177 being handed the source or current home, or the env it returns
    being replaced on the way to 213."""
    w = _world_r53(monkeypatch, tmp_path)
    assert _run_under_target(w) is True
    assert w.env_for == [w.homes['tgt']]
    (args, kw), = w.spawned
    assert kw['env'][CLAUDE_HOME_ENV] == w.homes['tgt']
    assert kw['env']['PATH'] == AMBIENT_PATH      # untouched when nothing adds a PATH
    assert args[0] == w.exe and kw['cwd'] == w.proj


@pytest.mark.xfail(strict=True, reason=(
    'context_inject.py:177 hands account_env() back to subprocess.call unchanged and '
    'applies no env_pops of its own, so a key inherited in the parent environment that '
    'shadows the chosen account login reaches the child. The stripping lives only '
    'inside config.account_env (config.py:1025-1046); nothing on this call site checks '
    'the hand-off, which is what the account isolation contract between the picker and '
    'the spawn needs.'))
def test_the_claude_child_env_carries_no_auth_shadow(monkeypatch, tmp_path):
    """Catches: 177 forwarding a raw environment copy to the child."""
    w = _world_r53(monkeypatch, tmp_path)
    w.ambient = {'PATH': AMBIENT_PATH, SHADOW_KEY: SHADOW_VALUE}
    assert _run_under_target(w) is True
    (_args, kw), = w.spawned
    assert SHADOW_KEY not in kw['env']


def test_extra_path_the_base_prompt_and_add_dirs_come_from_the_target_folder(
        monkeypatch, tmp_path):
    """Catches: 178/188/205 being handed `proj_folder` or the source session's folder
    instead of the chosen account's, 180 dropping the extras, and 205 granting a
    directory that does not exist."""
    w = _world_r53(monkeypatch, tmp_path)
    target_folder = os.path.join(w.homes['tgt'], 'projects', w.enc)
    extra_a = os.path.join(w.proj, 'extra-bin')
    extra_b = os.path.join(w.proj, 'extra-bin-2')
    grants = os.path.join(w.proj, 'granted')
    os.makedirs(grants, exist_ok=True)
    missing = os.path.join(w.proj, 'gone')
    w.extra_paths = [extra_a, extra_b]
    w.add_dirs = [grants, missing]
    assert _run_under_target(w) is True
    assert w.extra_reads == [target_folder] and w.add_dir_reads == [target_folder]
    assert w.folders_built == [w.homes['tgt']]
    assert w.merged[0][0] == os.path.join(target_folder, 'system-prompt.txt')
    (args, kw), = w.spawned
    assert kw['env']['PATH'].startswith(extra_a)
    assert extra_b in kw['env']['PATH'].split(os.pathsep)
    assert kw['env']['PATH'].endswith(AMBIENT_PATH)
    assert args[args.index('--add-dir') + 1:] == [os.path.abspath(grants)]


@pytest.mark.parametrize('boom', [PermissionError(13, 'base prompt denied'),
                                  OSError(28, 'merged prompt not writable')],
                         ids=['read', 'write'])
def test_a_failed_prompt_merge_refuses_the_launch(monkeypatch, tmp_path, boom):
    """Catches: deleting the 192-194 handler, or flashing without returning False —
    the launched session would silently run with no merged prompt at all."""
    w = _world_r53(monkeypatch, tmp_path)
    w.merge_raises = boom
    assert _run_under_target(w) is False
    assert w.spawned == [] and w.cls == []
    msg, ok, secs = w.flashes[0]
    assert msg.startswith('Cannot read the base system prompt')
    assert boom.strerror in msg and ok is False and secs == 3


def test_the_launch_names_the_merged_file_the_writer_was_asked_to_create(
        monkeypatch, tmp_path):
    """Catches: 196 launching the target account's own system-prompt.txt instead of the
    merged file, i.e. the pointer never reaching the new session. The merge returns a
    path on success, so this pins the path it was given rather than a Boolean."""
    w = _world_r53(monkeypatch, tmp_path)
    assert _run_under_target(w) is True
    sp_file, pointer, out_path = w.merged[0]
    assert out_path == store.workfile(w.proj, 'context-system-prompt.txt')
    assert sp_file != out_path
    assert w.ctx_paths[0].replace(os.sep, '/') in pointer
    (args, _kw), = w.spawned
    assert args[:3] == [w.exe, '--append-system-prompt-file', out_path]
    assert os.path.isfile(out_path)


def test_a_claude_spawn_that_raises_is_not_reported_as_a_launch(monkeypatch, tmp_path):
    """Catches: the 214-216 handler losing its `return False`, so a spawn that never
    started is still reported to the caller as a session."""
    w = _world_r53(monkeypatch, tmp_path)
    w.spawn_raises = OSError(5, 'spawn refused')
    assert _run_under_target(w) is False
    assert len(w.spawned) == 1                    # it tried, once, and did not retry


@pytest.mark.xfail(strict=True, reason=(
    'context_inject.py:212-217 discards subprocess.call\'s return code and falls through '
    'to `return True` at 217, so a claude.exe that the OS rejects, rejects its argv or '
    'exits immediately is reported to the caller as a launched session. The exception '
    'handler catches only a spawn that raised, never one that failed.'))
def test_a_nonzero_exit_from_the_claude_cli_is_not_reported_as_a_launch(monkeypatch,
                                                                        tmp_path):
    """Catches: 213's exit code being ignored before the 217 `return True`."""
    w = _world_r53(monkeypatch, tmp_path)
    w.rc = 9009
    assert _run_under_target(w) is False


def test_the_alternate_spawn_is_exact_argv_cwd_env_and_uses_no_shell(monkeypatch,
                                                                     tmp_path):
    """Catches: 166 gaining a `shell=` kwarg, the cwd drifting off the project, or the
    builder's env being rebuilt from the current account on the way."""
    w = _world_r53(monkeypatch, tmp_path, target_id='codex')
    assert _run_under_target(w) is True
    (args, kw), = w.spawned
    assert sorted(kw) == ['cwd', 'env']           # no shell, no stdin, nothing else
    assert all(isinstance(a, str) for a in args) and args == BUILT_ARGV
    assert ' && ' not in ' '.join(args)           # never one command string for a shell
    assert kw['cwd'] == w.proj and kw['env'] == {'CODEX_HOME': w.homes['tgt']}


def test_an_alternate_spawn_that_raises_is_not_reported_as_a_launch(monkeypatch,
                                                                    tmp_path):
    """Catches: the 167-169 handler losing its `return False`."""
    w = _world_r53(monkeypatch, tmp_path, target_id='codex')
    w.spawn_raises = OSError(2, 'harness binary vanished')
    assert _run_under_target(w) is False
    assert len(w.spawned) == 1


@pytest.mark.xfail(strict=True, reason=(
    'context_inject.py:165-170 ignores the exit code of the harness CLI subprocess.call '
    'started and returns True at 170 whatever it returned, so a Codex/pi launch that '
    'fails on its first read of the pointer file is reported as a session that started; '
    'the same ignored code the Claude branch carries at 213-217.'))
def test_a_nonzero_exit_from_the_alternate_cli_is_not_reported_as_a_launch(monkeypatch,
                                                                           tmp_path):
    """Catches: 166's exit code being ignored before the 170 `return True`."""
    w = _world_r53(monkeypatch, tmp_path, target_id='codex')
    w.rc = 78
    assert _run_under_target(w) is False


@pytest.mark.parametrize('model, perm, expected', [
    ('m-test', 'plan', ['--model', 'm-test', '--permission-mode', 'plan']),
    (None, 'plan', ['--permission-mode', 'plan']),
    ('m-test', None, ['--model', 'm-test']),
    (None, None, []),
])
def test_model_and_permission_are_read_for_the_encoded_project(monkeypatch, tmp_path,
                                                              model, perm, expected):
    """Catches: 182 asking for the defaults of another encoding, or 198-201 emitting a
    flag whose policy value is empty (which launches the CLI on its own defaults)."""
    w = _world_r53(monkeypatch, tmp_path)
    w.model, w.perm = model, perm
    assert _run_under_target(w) is True
    assert w.defaults == [w.enc]
    (args, _kw), = w.spawned
    for flag, value in zip(expected[::2], expected[1::2]):
        assert args[args.index(flag) + 1] == value
    for flag in ('--model', '--permission-mode'):
        if flag not in expected:
            assert flag not in args


@pytest.mark.parametrize('model, perm, names', [
    ('-c', None, 'model'),
    (None, '--dangerously-skip-permissions', 'permission mode'),
])
def test_a_dash_led_model_or_permission_is_refused_before_any_spawn(monkeypatch, tmp_path,
                                                                    model, perm, names):
    """Catches: launch._value being dropped from 198/201, or the 202-204 handler losing
    its return — a settings value that reads as a Claude Code option would otherwise be
    handed to the child with nothing on screen saying why the session never came up."""
    w = _world_r53(monkeypatch, tmp_path)
    w.model, w.perm = model, perm
    assert _run_under_target(w) is False
    assert w.spawned == [] and w.cls == []
    msg, ok, secs = w.flashes[0]
    assert msg.startswith(names) and '"-"' in msg
    assert ok is False and secs == 3


def test_a_dash_led_relative_add_dir_can_only_reach_argv_as_an_absolute_path(
        monkeypatch, tmp_path):
    """Catches: os.path.abspath being dropped at 205 (the entry then lands straight
    after --add-dir and Claude Code reads it as another option) and the isdir filter
    being dropped with it (a directory the project does not have granted to the child)."""
    w = _world_r53(monkeypatch, tmp_path)
    monkeypatch.chdir(tmp_path)
    for name in ('-x-dir', 'plain-dir'):
        os.makedirs(name, exist_ok=True)
    w.add_dirs = ['-x-dir', 'plain-dir', 'never-existed']
    assert _run_under_target(w) is True
    (args, _kw), = w.spawned
    values = args[args.index('--add-dir') + 1:]
    assert values == [os.path.abspath('-x-dir'), os.path.abspath('plain-dir')]
    assert not [v for v in values if v.startswith('-')]
    assert all(os.path.isabs(v) and os.path.isdir(v) for v in values)


EXE_r53 = os.path.join('C:', 'synth', 'claude-test.exe')


BODY_r53 = 'FULL-TRANSCRIPT-BODY_r53-MUST-STAY-IN-THE-FILE'


def _world_r53(monkeypatch, tmp_path, target_id='claude'):
    """Every seam run() touches, with three DISTINCT accounts.

    `cur` is the account the screen was opened from, `src` owns the session being read,
    `tgt` is the one the user chooses to launch under. Any confusion between them —
    source home used as the target, the current account answering for the chosen one —
    is visible because the three paths never coincide.
    """
    homes = {n: str(tmp_path / (n + '-home')) for n in ('cur', 'src', 'tgt')}
    for d in homes.values():
        os.makedirs(d, exist_ok=True)
    proj = str(tmp_path / 'proj')
    os.makedirs(proj, exist_ok=True)
    enc = encode_component(proj)
    folders = {n: os.path.join(homes[n], 'projects', enc) for n in homes}
    for f in folders.values():
        os.makedirs(f, exist_ok=True)

    w = SimpleNamespace(
        homes=homes, proj=proj, enc=enc, folders=folders, target_id=target_id,
        menus=[], order=[], flashes=[], cls=[], written=[], ctx_paths=[], built=[],
        spawned=[],
        merged=[], extra_reads=[], add_dir_reads=[], exe_lookups=[], env_for=[],
        defaults=[], of_calls=[], folders_built=[], answers=[],
        candidates=[('src', folders['src'], SID, 100, 'preview', 'Alpha')],
        add_dirs=[], extra_paths=[], ambient={'PATH': AMBIENT_PATH},
        model=None, perm=None, exe=EXE_r53, rc=0,
        spawn_raises=None, merge_raises=None, write_raises=None, build_raises=None)

    def menu(items, title, *a, **k):
        w.menus.append((title, list(items)))
        w.order.append(TITLES.get(title, title))
        if not w.answers:
            raise AssertionError('unexpected menu: ' + title)
        return w.answers.pop(0)
    monkeypatch.setattr(ui, 'menu', menu)
    monkeypatch.setattr(ui, 'flash',
                        lambda msg, ok=True, secs=0.8: w.flashes.append((msg, ok, secs)))
    monkeypatch.setattr(ui, '_cls', lambda: (w.cls.append(1), w.order.append('cls'))[0])

    monkeypatch.setattr(harnesses, 'instances',
                        lambda: [(n, homes[n], 'claude') for n in ('cur', 'src', 'tgt')])

    def of(cfgdir=None):
        w.of_calls.append(cfgdir)
        w.order.append('of')
        return {'id': target_id if cfgdir == homes['tgt'] else 'claude'}
    monkeypatch.setattr(harnesses, 'of', of)

    real_project_folder = store.project_folder

    def project_folder(cfgdir, project_enc):
        w.folders_built.append(cfgdir)
        w.order.append('folder')
        return real_project_folder(cfgdir, project_enc)
    monkeypatch.setattr(store, 'project_folder', project_folder)

    monkeypatch.setattr(ci, 'find_sessions_across_accounts',
                        lambda project_path: list(w.candidates))

    def write_context(project_path, folder, sid, acct_name):
        if w.write_raises:
            raise w.write_raises
        w.written.append((project_path, folder, sid, acct_name))
        w.order.append('write')
        ctx_dir = os.path.join(project_path, store.WORKDIR)
        os.makedirs(ctx_dir, exist_ok=True)
        ctx = os.path.join(ctx_dir, 'injected-context-%03d.md' % len(w.written))
        with open(ctx, 'w', encoding='utf-8') as handle:
            handle.write(BODY_r53)
        w.ctx_paths.append(ctx)
        return ctx, 'Alpha'
    monkeypatch.setattr(ci, '_write_context_file', write_context)

    monkeypatch.setattr(config_mod, 'get_claude_exe',
                        lambda: (w.exe_lookups.append(1), w.order.append('exe'), w.exe)[2])
    monkeypatch.setattr(config_mod, 'launch_defaults',
                        lambda encoded='': (
                            w.defaults.append(encoded), w.order.append('defaults'),
                            (w.model, w.perm))[2])

    def account_env(cfgdir=None, harness=None):
        # a SYNTHETIC ambient environment, never os.environ: the card forbids reading
        # the real environment, and this is the only place the child env comes from.
        w.env_for.append(cfgdir)
        w.order.append('account_env')
        env = dict(w.ambient)
        env[CLAUDE_HOME_ENV] = cfgdir
        return env
    monkeypatch.setattr(config_mod, 'account_env', account_env)

    monkeypatch.setattr(sessions_mod, 'read_extra_paths',
                        lambda folder: (w.extra_reads.append(folder), w.order.append('extras'),
                                        list(w.extra_paths))[2])
    monkeypatch.setattr(sessions_mod, 'load_add_dirs',
                        lambda folder: (w.add_dir_reads.append(folder),
                                        w.order.append('add_dirs'), list(w.add_dirs))[2])

    def build_launch_command(path, encoded, choice, opts):
        if w.build_raises:
            raise w.build_raises
        w.built.append((path, encoded, choice, dict(opts)))
        w.order.append('build')
        return list(BUILT_ARGV), {'CODEX_HOME': homes['tgt']}, None
    monkeypatch.setattr(main, 'build_launch_command', build_launch_command)

    def merged_system_prompt(sp_file, pointer, out_path):
        w.merged.append((sp_file, pointer, out_path))
        w.order.append('merge')
        if w.merge_raises:
            raise w.merge_raises
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as handle:
            handle.write('MERGED BASE\n\n' + pointer)
        return out_path
    monkeypatch.setattr(system_prompt, 'merged_system_prompt', merged_system_prompt)

    def call(args, **kw):
        w.spawned.append((list(args), dict(kw)))
        w.order.append('spawn')
        if w.spawn_raises:
            raise w.spawn_raises
        return w.rc
    monkeypatch.setattr(subprocess, 'call', call)
    return w


def _run_r53(w, answers):
    w.answers.extend(answers)
    return ci.run(w.proj, w.folders['cur'], 'proj')
