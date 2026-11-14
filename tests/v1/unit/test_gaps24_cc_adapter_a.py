"""T-1737: round-27 gap probes for `archeus/harnesses/claude_code/adapter.py`.

Each probe names the source line it leans on. Branches already pinned by
`test_gaps_harnesses_claude_code_adapter.py`, `test_pins_harnesses_claude_code_adapter.py`
and `test_fix_claude_code_adapter.py` are not repeated here.

P01 adapter.py:156-174, 177-190  a provider key value reaches neither argv nor the settings file
P02 adapter.py:177-185, 217      the prompt text never appears in argv (it goes to the prompt file)
P03 adapter.py:177-190, 199-201  the account home appears in env only, never in argv
P04 adapter.py:204-207           an isolated execution with no account still gets its own config dir
P05 adapter.py:159, 178          `--settings` names a file inside the execution's own res directory
P06 adapter.py:203-204, 217      `_env` copies spec.env; the caller's spec is not mutated by start
P07 adapter.py:131-132, 177      STRICT XFAIL: no claude binary must refuse with SpawnFailed
P08 adapter.py:69, 268           STRICT XFAIL: a truthy non-string session id must not become session_ref
P09 adapter.py:162               STRICT XFAIL: the hook command must split back into its own argv
P10 adapter.py:67-68, 79-80      a stderr-typed object on stdout never classifies the end of a run

The strict xfails are real source defects, checked as the brief asks: the source
path was read end to end (P07: `start` -> `base.spawn` catches only OSError around
the launch, so a None argv[0] goes on to the process layer; P08: `or` falls through
only on falsy ids, so `collect_result` and `resume` carry whatever type the child
sent; P09: the command is built by `'"%s"' % a` with no escaping), the fakes sit at
the same seams the existing tests use (`base.proc.spawn_detached`,
`base.proc.process_create_time`, `base.proc.kill_pid_tree`, and `cc.proc.which`
for P07), and nothing in `tests/` pins the defective behaviour.
"""

import json
import os
import shlex

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base
from archeus.harnesses.claude_code import adapter as cc

PID = 424242
CREATED = 1712345678.5
SECRET = 'sk-probe-secret-7731'
PROMPT = 'PROMPT-SENTINEL-4419 do the thing'


class FakeChild:
    def __init__(self, pid):
        self.pid = pid
        self.code = None

    def poll(self):
        return self.code


class Launcher:
    def __init__(self):
        self.alive = {PID: CREATED}
        self.rows = []

    def _record(self, kind, argv, cwd, env):
        self.rows.append({'kind': kind, 'argv': [str(a) for a in argv], 'cwd': cwd,
                          'env': dict(env)})
        return FakeChild(PID), None

    def detached(self, argv, *, cwd, env, **kw):
        return self._record('detached', argv, cwd, env)

    def launch(self, argv, *, cwd, env, paths):
        return self._record('isolated', argv, cwd, env)

    def create_time(self, pid):
        try:
            return self.alive.get(int(pid))
        except (TypeError, ValueError):
            return None

    def kill(self, pid, create_time):
        return False

    @property
    def last(self):
        return self.rows[-1]


@pytest.fixture
def launch(monkeypatch):
    fake = Launcher()
    monkeypatch.setattr(base.proc, 'spawn_detached', fake.detached)
    monkeypatch.setattr(base.proc, 'process_create_time', fake.create_time)
    monkeypatch.setattr(base.proc, 'kill_pid_tree', fake.kill)
    return fake


def _spec(tmp_path, **kw):
    home = kw.pop('home', None) or str(tmp_path / 'account-home')
    os.makedirs(home, exist_ok=True)
    kw.setdefault('account', base.AccountRef('claude_code:test', home))
    kw.setdefault('task_contract', {'action_classes': [], 'estimate': 3})
    kw.setdefault('prompt', PROMPT)
    return base.ExecutionSpec(execution_id=ids.new_id('execution'),
                              workdir=str(tmp_path), **kw)


def _flag(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


def _exec_dir(tmp_path, name, *lines, ended=None):
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    if lines:
        (d / 'stream.jsonl').write_bytes(
            b''.join(json.dumps(x).encode('utf-8') + b'\n' for x in lines))
    if ended is not None:
        (d / 'ended').write_text(json.dumps(ended), encoding='utf-8')
    return str(d)


def _handle(exec_dir):
    return base.ProcessHandle(ids.new_id('execution'), 2 ** 22 + 7, 'gone', exec_dir)


def _result(**kw):
    raw = {'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'done'}
    raw.update(kw)
    return raw


def test_p01_a_provider_key_value_reaches_neither_argv_nor_the_settings_file(tmp_path, launch):
    spec = _spec(tmp_path, env={'ANTHROPIC_API_KEY': SECRET,
                                'CLAUDE_CODE_OAUTH_TOKEN': SECRET + '-oauth'},
                 hook_settings=('/opt/hooks/python', 'hook.py'))
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    row = launch.last
    assert SECRET not in ' '.join(row['argv'])
    with open(_flag(row['argv'], '--settings'), encoding='utf-8') as f:
        assert SECRET not in f.read()
    assert SECRET not in row['env'].values()


def test_p02_the_prompt_text_never_reaches_argv_and_lives_in_the_prompt_file(tmp_path, launch):
    spec = _spec(tmp_path)
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    assert all('PROMPT-SENTINEL' not in a for a in launch.last['argv'])
    with open(base.ExecPaths(spec.execution_id).prompt, encoding='utf-8') as f:
        assert f.read().startswith(PROMPT)


def test_p03_the_account_home_reaches_the_child_only_through_its_environment(tmp_path, launch):
    spec = _spec(tmp_path)
    home = spec.account.home_ref
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    row = launch.last
    assert all(home not in a for a in row['argv'])
    assert row['env']['CLAUDE_CONFIG_DIR'] == os.path.expanduser(home)


def test_p04_an_isolated_execution_with_no_account_gets_its_own_config_dir(tmp_path, launch):
    spec = _spec(tmp_path, account=None, isolation=launch)
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    assert launch.last['kind'] == 'isolated'
    assert launch.last['env']['CLAUDE_CONFIG_DIR'] == base.ExecPaths(spec.execution_id).config


def test_p05_the_settings_argument_names_a_file_inside_the_executions_own_res_dir(tmp_path, launch):
    spec = _spec(tmp_path, hook_settings=('/opt/hooks/python', 'hook.py'))
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    settings = _flag(launch.last['argv'], '--settings')
    res = base.ExecPaths(spec.execution_id).res
    assert os.path.normpath(os.path.dirname(settings)) == os.path.normpath(res)
    assert os.path.isfile(settings)


def test_p06_start_does_not_mutate_the_callers_spec_env(tmp_path, launch):
    spec = _spec(tmp_path, env={'ANTHROPIC_API_KEY': SECRET, 'KEEP': 'yes'})
    before = dict(spec.env)
    cc.ClaudeCodeAdapter(exe='claude').start(spec)
    assert spec.env == before
    assert 'CLAUDE_CONFIG_DIR' not in spec.env


@pytest.mark.xfail(strict=True, reason=(
    "adapter.py:131-132 and 177: with no claude binary `_find()` is None and argv[0] "
    "is None; start() hands that to the process layer (base.py _start catches only "
    "OSError, so the Popen TypeError escapes) instead of refusing with SpawnFailed"))
def test_p07_no_claude_binary_refuses_with_spawn_failed_and_starts_nothing(
        tmp_path, launch, monkeypatch):
    monkeypatch.setattr(cc.proc, 'which', lambda name: None)
    with pytest.raises(base.SpawnFailed):
        cc.ClaudeCodeAdapter().start(_spec(tmp_path))
    assert launch.rows == []


@pytest.mark.xfail(strict=True, reason=(
    "adapter.py:69 and 268: `last.get('session_id') or newest` falls through only on a "
    "falsy id, so a truthy non-string session (a number here) becomes session_ref and "
    "adapter_state, and resume() then puts it into the --resume argv (adapter.py:185)"))
def test_p08_a_truthy_non_string_session_id_is_never_reported_as_a_session(tmp_path, launch):
    d = _exec_dir(tmp_path, 'exec-p08',
                  {'type': 'system', 'subtype': 'init', 'session_id': 5},
                  _result(), ended={'exit_code': 0})
    got = cc.ClaudeCodeAdapter(exe='claude').collect_result(_handle(d))
    assert got.session_ref is None or isinstance(got.session_ref, str)


@pytest.mark.xfail(strict=True, reason=(
    "adapter.py:162: each hook part is wrapped as '\"%s\"' with no escaping, so a '\"' in "
    "a part ends the quoting early and the command no longer splits back into its argv; "
    "the hook then fails to start and tool calls go ungated (the failure mode g12 names)"))
def test_p09_the_hook_command_splits_back_into_exactly_its_own_argv(tmp_path, launch):
    args = ('/opt/hooks/python', '/opt/a"b"c/hook.py')
    spec = _spec(tmp_path, hook_settings=args)
    path = cc.ClaudeCodeAdapter(exe='claude')._settings(spec)
    with open(path, encoding='utf-8') as f:
        doc = json.load(f)
    (pre,) = doc['hooks']['PreToolUse']
    assert shlex.split(pre['hooks'][0]['command']) == list(args)


def test_p10_a_stderr_typed_object_on_stdout_never_decides_how_the_run_ended(tmp_path, launch):
    d = _exec_dir(tmp_path, 'exec-p10',
                  {'type': 'stderr', 'text': 'x', 'is_error': True,
                   'result': "You've hit your session limit"},
                  ended={'exit_code': 1})
    got = cc.ClaudeCodeAdapter(exe='claude').collect_result(_handle(d))
    assert got.failure is None
    assert got.usage_total is False
    assert got.exit_reason == 'error'
