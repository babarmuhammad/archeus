"""The Claude Code execution adapter (execution-architecture §3; p11-design-gate §9.2).

    claude -p --output-format stream-json --verbose --session-id <uuid>
           [--model m] [--effort e] --max-turns N --settings <exec dir>/res/settings.json
           --setting-sources <opted in> --strict-mcp-config [--mcp-config <exec dir>/res/mcp.json]
           [--disable-slash-commands] [--plugin-dir <dir>]...
           --tools <mapped tools> [--disallowedTools <mcp patterns>]
           [--resume <session uuid>]                    (prompt on stdin)

The settings file installs the Archeus hook (harnesses/hook.py) for this
execution only — as its PreToolUse command, and (P12) as its PreCompact command,
the context-pressure backstop — and never touches the user's settings.json
(ADR-0019). What the account's, the project's and the local settings sources
would load besides is excluded unless opted in, and recorded (ADR-0049, P20 D6:
harnesses/sources.py); the flags are read from the recorded inventory. The
tools the process may call at all are the task's action classes mapped to
Claude Code's names (ADR-0052, P20 slice F: tools.py), beneath the hook. The
account is its home: `CLAUDE_CONFIG_DIR` from the account's `home_ref`, with any API key popped so it cannot shadow the login (the current
product's `config.account_env` rule). An isolated execution never gets the home:
its `CLAUDE_CONFIG_DIR` is its own `ExecPaths.config` (ADR-0053 A2), which
base.spawn creates for the first process and keeps for a resume. Nothing else of
the inherited environment is relocated here, and no login is put there (that is
R3-B's broker). The process I/O contract is the shared one
(base.spawn): the stream is stream-json on stdout, tailed from a file.

Normalisation (`normalise`) maps stream-json lines to the vocabulary Core
reads: assistant, tool, tool_result, usage, result, limit, error, stderr. A
limit is recognised from a `system/api_retry` that carries `usage_limit` (the
process is waiting for the reset; documented only with the retry watchdog on),
else by the current product's `quota.is_limit_error` on a failed result.
"""

import datetime as dt
import os
import re
import uuid
from dataclasses import replace

from claude_sessions import config, proc, quota

from .. import base, sources
from ..calls import claude_models, is_count, is_cost
from . import tools

#: turns per task size (p11-design-gate §18): a bounded agent
MAX_TURNS = {1: 20, 2: 40, 3: 60, 4: 80, 5: 100}
_ERR = {'error_during_execution': 'resource', 'error_max_turns': 'task'}
#: Claude Code's own limit on the hook (seconds). The hook answers `halt` at
#: its own deadline (ARCHEUS_HOOK_WAIT, 60 s) well before this one, because a
#: hook Claude Code times out is not documented to block the call
HOOK_TIMEOUT_S = 120


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else ()


def _plain_arg(value):
    """A value Claude Code takes as a value: text, no NUL, not shaped like an option."""
    return isinstance(value, str) and '\x00' not in value and not value.startswith('-')


def _size(estimate):
    if isinstance(estimate, bool):
        return None
    try:
        return int(estimate)
    except (TypeError, ValueError, OverflowError):
        return None


def _reset(seconds):
    """Unix seconds -> ISO text, or None when it is no time (Core then holds its
    default window)."""
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return None
    try:
        return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).isoformat()
    except (OverflowError, OSError, ValueError):
        return None


def _scan(handle):
    """(last result event, whether a limit event came, newest session id) of the whole
    stream, folded in batches: a long run's stream is never held whole (T-647#2)."""
    path = os.path.join(handle.exec_dir, 'stream.jsonl')
    last, limit, waiting, session, offset = None, False, False, None, 0
    while True:
        raw, end = base.read_stream(path, offset, 500)
        for ev in (ev for r in raw for ev in normalise(r)):
            if ev.get('type') == 'result':
                last = ev
            if ev.get('type') == 'limit':
                waiting, limit = waiting or bool(ev.get('waiting')), limit or not ev.get('waiting')
            elif ev.get('type') == 'result' and not ev.get('is_error'):
                waiting = False             # the wait was over and the run went on
            session = ev.get('session_id') or session
        if end == offset:
            return last, limit or waiting, session
        offset = end


def normalise(raw):
    """One stream-json object -> the normalised events it carries. The stream is the
    child's own stdout, so any field may be of any type."""
    t = raw.get('type')
    if t == 'stderr':
        return [raw]
    out = []
    # a subagent's turn names the tool call that spawned it: its sidechain lane
    # (p21-design-gate D14); the main conversation has none
    lane = raw.get('parent_tool_use_id')
    if t == 'assistant':
        msg = _dict(raw.get('message'))
        for block in map(_dict, _list(msg.get('content'))):
            if block.get('type') == 'text':
                out.append({'type': 'assistant', 'text': block.get('text', ''), 'lane': lane})
            elif block.get('type') == 'tool_use':
                out.append({'type': 'tool', 'name': block.get('name'),
                            'input': block.get('input'), 'id': block.get('id'), 'lane': lane})
        if isinstance(msg.get('usage'), dict):
            out.append({'type': 'usage', 'usage': msg['usage']})
        if isinstance(msg.get('model'), str) and msg['model'] not in ('', '<synthetic>'):
            # the model that answered, as the transcript reports it (SERVED, ADR-0031 §6)
            out.append({'type': 'model', 'model': msg['model']})
    elif t == 'user':
        for block in map(_dict, _list(_dict(raw.get('message')).get('content'))):
            if block.get('type') == 'tool_result':
                out.append({'type': 'tool_result', 'is_error': bool(block.get('is_error')),
                            'tool_use_id': block.get('tool_use_id'), 'lane': lane})
    elif t == 'result':
        text = str(raw.get('result') or '')
        usage = {k: v for k, v in _dict(raw.get('usage')).items()
                 if is_count(v) or (k == 'service_tier' and isinstance(v, str) and len(v) <= 32)}
        if is_cost(raw.get('total_cost_usd')):
            usage['total_cost_usd'] = raw['total_cost_usd']
        if raw.get('is_error') and quota.is_limit_error(text):
            out.append({'type': 'limit', 'window': quota.is_window_limit(text), 'text': text})
        billed = raw.get('modelUsage')
        out.append({'type': 'result', 'summary': text[:PEER_TEXT_READ], 'is_error': bool(raw.get('is_error')),
                    'subtype': raw.get('subtype'),
                    'session_id': raw.get('session_id') if isinstance(raw.get('session_id'), str) else None,
                    'usage': usage,
                    # the models the usage is attributed to (BILLED, ADR-0031 §6)
                    'billed': sorted(k for k in billed if isinstance(k, str))
                    if isinstance(billed, dict) else []})
    elif t == 'system':
        # a retry without `usage_limit` is a throttle or an outage that may well succeed
        if raw.get('subtype') == 'api_retry' and raw.get('error') == 'rate_limit' \
                and isinstance(raw.get('usage_limit'), dict):
            out.append({'type': 'limit', 'window': True, 'waiting': True,
                        'resets_at': _reset(raw['usage_limit'].get('resets_at')),
                        'text': 'usage limit reached: Claude Code is waiting for the reset'})
        out.append({'type': 'system', 'subtype': raw.get('subtype'),
                    'session_id': raw.get('session_id') if isinstance(raw.get('session_id'), str) else None})
    return out


# fyq1592 (Q245): the text read from a result is kept up to one character over the Core text
# cap (entities.Message._MAX_LEN['text'], pinned in test_fyq1592_peer_text_gate.py), so the end
# record sees over-cap text as over the cap. Core cuts the display summary; this file does not.
PEER_TEXT_READ = 10_001


class ClaudeCodeAdapter:
    id = 'claude_code'

    def __init__(self, exe=None):
        self._exe = exe
        self._children = {}
        self._stopped = set()

    def _find(self):
        return self._exe or proc.which('claude')

    def discover(self):
        exe = self._find()
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def capabilities(self, account=None):
        return base.Capabilities(
            frozenset({'code_edit', 'shell', 'web', 'headless', 'interactive', 'resume',
                       'structured_output'}), 'hook', claude_models(),
            structured_output='native', efforts=('low', 'medium', 'high', 'xhigh', 'max'),
            usage_measures=frozenset({'tokens'}))

    def default_account(self):
        """The active Claude config dir, fixed (ADR-0048 D-25.1), with its home,
        so a task's process runs on it rather than on whatever Core inherited."""
        from claude_sessions import config
        return base.default_ref(self.id, config.resolve_config_dir(None))

    def authenticate(self, account):
        from claude_sessions import usage
        ok = bool(usage._creds(account.home_ref))
        return base.AuthStatus(ok, '' if ok else 'no Claude login for %s' % account.account_id)

    def _settings(self, spec):
        # Core-authored spawn configuration: class 2, readable by the execution and
        # never writable by it (PV-20 §7.5, A2)
        path = os.path.join(base.ExecPaths(spec.execution_id).res, 'settings.json')
        hooks = {}
        if not spec.hook_settings:
            # the gate is what 'hook' enforcement reports: no command, no spawn
            raise base.SpawnFailed('no hook command for a hook-enforced spawn')
        if spec.hook_settings and (isinstance(spec.hook_settings, str) or not all(
                isinstance(a, str) for a in spec.hook_settings)):
            raise base.SpawnFailed('hook command must be a list of text parts')
        if spec.hook_settings:
            # the command runs under bash, cmd or pwsh, and no one escaping is right in all
            # three: a part that double quotes cannot carry intact is refused, never mangled
            # into a hook that does not run (a PreToolUse gate that fails open)
            bad = [a for a in spec.hook_settings
                   if re.search(r'["`$%!\r\n\x00]', a) or a.endswith('\\')]
            if bad:
                raise base.SpawnFailed('hook command part cannot be quoted safely: %r' % bad[0])
            cmd = ' '.join('"%s"' % a for a in spec.hook_settings)
            hooks = {'PreToolUse': [{'matcher': '*', 'hooks': [
                {'type': 'command', 'command': cmd, 'timeout': HOOK_TIMEOUT_S}]}],
                     'PreCompact': [{'hooks': [
                         {'type': 'command', 'command': cmd, 'timeout': 30}]}]}
        doc = {'hooks': hooks}
        flags = (spec.inventory or {}).get('flags') or sources.DEFAULT_FLAGS
        if 'project' not in flags['setting_sources']:
            # the vendor ties AGENTS.md to this setting and nowhere to --setting-sources; its
            # older id, which every version that reads AGENTS.md knows
            doc['pluginConfigs'] = {'agents-md@builtin': {
                'options': {'instructionFiles': 'claude-md'}}}
        if spec.broker is not None:
            # PV-20 (PV20-08 §1): a brokered process reaches nothing but its bridge, so
            # Claude Code's own pre-flight fetch to the provider is switched off
            doc['skipWebFetchPreflight'] = True
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if not config.write_json_atomic(path, doc, indent=None):
            raise base.SpawnWriteFailed('could not write %s' % path)
        return path

    def argv(self, spec, session):
        if spec.resume_ref and not _plain_arg(session):
            raise base.ResumeRefused('the session ref is not a plain value: Claude Code would '
                                     'read it as an option')
        if (spec.model and not _plain_arg(spec.model)) \
                or (spec.effort and not _plain_arg(spec.effort)):
            raise base.SpawnFailed('a model or effort is not a plain value: Claude Code would '
                                   'read it as an option')
        exe = self._find()
        refused = proc._cmd_value_refused([exe, '--model', spec.model or '',
                                           '--effort', spec.effort or ''])
        if refused:
            raise base.SpawnFailed(refused)
        a = [exe, '-p', '--output-format', 'stream-json', '--verbose',
             '--max-turns', str(MAX_TURNS.get(_size(spec.task_contract.get('estimate', 3)), 60)),
             '--settings', self._settings(spec)]
        a += sources.flag_argv((spec.inventory or {}).get('flags') or sources.DEFAULT_FLAGS,
                               home=self._home(spec),
                               workdir=spec.workdir,
                               exec_dir=base.ExecPaths(spec.execution_id).res)
        a += tools.tool_argv(spec.task_contract.get('action_classes') or (), spec.inventory)
        a += ['--resume', session] if spec.resume_ref else ['--session-id', session]
        if spec.model:
            a += ['--model', spec.model]
        if spec.effort:
            a += ['--effort', spec.effort]
        return a

    def inventory(self, spec, *, isolated=False):
        """What this execution's settings sources load and what becomes of it
        (ADR-0049): taken before the spawn, recorded by Core, read by argv."""
        return sources.take(self._home(spec), spec.workdir, spec.opt_ins, isolated=isolated,
                            pins=spec.opt_pins)

    @staticmethod
    def _home(spec):
        home = spec.account.home_ref if spec.account else None
        return os.path.expanduser(home) if home else None

    def _env(self, spec):
        env = dict(spec.env)
        home = spec.account.home_ref if spec.account else None
        if spec.isolation is not None:
            env['CLAUDE_CONFIG_DIR'] = base.ExecPaths(spec.execution_id).config
            return env      # built from nothing: a credential removal could only drop the broker's token
        if home:
            env['CLAUDE_CONFIG_DIR'] = os.path.expanduser(home)
        env.update(dict.fromkeys(('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN',
                                  'CLAUDE_CODE_OAUTH_TOKEN')))
        # its own memory is a source nobody reviewed (ADR-0049); an isolated one's folder
        # is new each time and holds none
        env['CLAUDE_CODE_DISABLE_AUTO_MEMORY'] = '1'
        return env

    def start(self, spec):
        from claude_sessions.sessions import HEADLESS_MARK
        if self._find() is None:
            raise base.SpawnFailed('no claude binary found')
        base.check_spawnable(spec)
        session = spec.resume_ref or str(uuid.uuid4())
        spec = replace(spec, env=self._env(spec), prompt=spec.prompt + '\n\n' + HEADLESS_MARK)
        handle, child = base.spawn(spec, self.argv(spec, session))
        self._children[spec.execution_id] = child
        self._stopped.discard(spec.execution_id)
        return handle

    def resume(self, spec, state):
        session = (state or {}).get('session')
        if not session:
            raise base.SpawnFailed('no Claude session to resume')
        return self.start(replace(spec, resume_ref=session,
                                  prompt='Continue the task from where you stopped.'))

    def send(self, handle, message):
        raise NotImplementedError('a headless execution reads its prompt from stdin')

    def pause(self, handle):
        return base.PauseResult(halted=False)       # the PAUSE flag, at the next tool call

    def status(self, handle):
        child = self._children.get(handle.execution_id)
        if child is not None and child.pid == handle.pid:
            code = child.poll()
            return base.ProcStatus('running' if code is None else 'exited', code)
        if handle.create_time is not None and \
                proc.process_create_time(handle.pid) == handle.create_time:
            return base.ProcStatus('running')
        try:
            ended = base.read_json(os.path.join(handle.exec_dir, 'ended'))
        except (OSError, ValueError):                  # unreadable exit record (corrupt, or not a
            return base.ProcStatus('exited', None)     # file): no readable exit; the manager's
                                                       # grace then charges it LOST (fyq1575)
        if ended is not None and not isinstance(ended, dict):
            return base.ProcStatus('exited', None)
        ended = ended or {}
        code = ended.get('exit_code')
        # a refused start never ran (its stream is not its own) and a reconciled tombstone is
        # no exit; an {exit_code: None} end of a process that may have run reads its own
        # stream's result (test_g24 no-code; T-2766 F5 reverted in review, fyq1583b)
        if code is None and 'error' not in ended and ended.get('reconciled') is not True:
            res = _scan(handle)[0]
            if res:
                code = 1 if res.get('is_error') else 0
        return base.ProcStatus('exited', code)

    def inspect(self, handle, offset=0):
        raw, offset = base.read_stream(os.path.join(handle.exec_dir, 'stream.jsonl'), offset,
                                       max_bytes=base.READ_BUDGET)
        return base.Snapshot(tuple(ev for r in raw for ev in normalise(r)), offset)

    def stop(self, handle, *, grace_s=0.0):
        if not proc.kill_pid_tree(handle.pid, handle.create_time):
            if proc.process_create_time(handle.pid) is not None:
                raise base.StopRefused('pid %d is not the process this execution started'
                                       % handle.pid)
            return
        self._stopped.add(handle.execution_id)

    def collect_result(self, handle):
        st = self.status(handle)
        last, limit, newest = _scan(handle)
        last = last or {}
        session = last.get('session_id') or newest
        failure = None
        if limit:
            failure = 'limit'
        elif last.get('is_error'):
            subtype = last.get('subtype')
            failure = _ERR.get(subtype if isinstance(subtype, str) else None, 'task')
        halted = os.path.exists(base.halted_path(handle.exec_dir))
        reason = 'killed' if handle.execution_id in self._stopped else (
            'ok' if st.exit_code == 0 and not last.get('is_error') else 'error')
        return base.ExecutionResult(
            exit_reason=reason, exit_code=st.exit_code, reported_summary=last.get('summary', ''),
            usage=last.get('usage') or {}, usage_total=bool(last), session_ref=session,
            transcript_path=os.path.join(handle.exec_dir, 'stream.jsonl'), failure=failure,
            halted=halted, adapter_state={'session': session} if session else None)

