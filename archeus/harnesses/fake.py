"""The fake harness adapter (execution-architecture §3: `fake`).

A real subprocess — `fake_agent.py` driven by a scenario — under the same
process I/O contract as every real adapter, so the registry, stream tailing and
reconciliation paths are exercised from the first phase. The scenario is the
task contract's `fake_scenario` list (see fake_agent.py for the step format).

It needs no account, no network and no model: fake/scripted calls are the one
model-call class that is unrestricted (plan §31.4).

`FakeCaller` is the scripted half for Archeus's own calls (ADR-0022): an
in-process adapter answering `call()` from a script per purpose, declaring
`native` or `prompted` structured output, `headless` or not, installed or not,
under any id — so a second or third harness is a constructor argument, never a
domain change (testing-strategy §6).
"""

import json
import os
from dataclasses import replace

from claude_sessions import llmcall, proc

from . import base, sources
from .claude_code import tools as cc_tools

AGENT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fake_agent.py')



#: the model a fake harness offers unless told otherwise: a known `large`
#: tier, so every tier requirement is met (P10)
FAKE_MODEL = base.ModelInfo('fake-model', 'large', 200000)


def _this_process(events, pid=None):
    """Everything from the last `started` of THIS pid: the stream is appended to by every
    process of the execution, so the last `started` of any pid is not enough.
    A resumed run that died before it emitted its own `started` has no events of its own
    here — not the previous process's `exit`, not its `result` — and an exit code of None
    is what lets the LOST grace apply. `pid` left out folds at the last `started` of any
    pid (the pinned T-9350 F1 case); both callers pass the handle's pid."""
    starts = [i for i, e in enumerate(events) if e.get('type') == 'started']
    mine = [i for i in starts if pid is None or events[i].get('pid') == pid]
    # fyq1582: a stream whose `started` events carry no pid at all (an untagged run) has no
    # tagged start to match; its last `started` is then this process's. A stream with any
    # tagged start keeps the rule above: a start of another pid is not ours.
    if not mine and pid is not None and not any(events[i].get('pid') is not None for i in starts):
        mine = starts[-1:]
    last = mine[-1] if mine else len(events)
    return events[last:]


def _fake_catalogue(models):
    out = []
    for m in models:
        mid, window = (m, None) if isinstance(m, str) else (m.id, m.context_window)
        out.append({'id': mid, 'name': mid, 'family': None, 'provider': None,
                    'context_window': window, 'efforts': [], 'source': 'bundled',
                    'observed_at': None})
    return out


class FakeHarness:
    """`id`, `capabilities`, `models`, `enforcement` and `efforts` are
    constructor arguments, so a second fake harness for routing is an instance,
    never a new class: the registry's gate and the provider-terms exemption
    both decide "fake" by class identity."""
    id = 'fake'

    def __init__(self, id=None, *, capabilities=('code_edit', 'shell', 'structured_output',
                                                  'headless', 'resume'),
                 models=(FAKE_MODEL,), enforcement='hook', efforts=(),
                 usage_measures=('tokens',), sources=False, tools=False):
        if id is not None:
            self.id = id
        self._caps, self._models = frozenset(capabilities), tuple(models)
        self._enforcement, self._efforts = enforcement, tuple(efforts)
        self._measures = frozenset(usage_measures)
        # P20 (ADR-0049): stand in for Claude Code's settings sources too — the
        # same inventory and flags, the flags passed to the agent, which echoes
        # them in its `started` event
        self._sources = sources
        # P20 slice F (ADR-0052): and for its tool removal — the same --tools and
        # --disallowedTools, which the agent honours as Claude Code does. Its own
        # switch: a scenario that scripts a tool its task does not hold is
        # testing the hook beneath, which removal would never let it reach
        self._tools = tools
        self._children = {}     # execution_id -> Popen, for exit codes of what we started
        self._stopped = set()

    def discover(self):
        return base.HarnessInfo(self.id, True, '1', proc.python_exe())

    def capabilities(self, account):
        return base.Capabilities(self._caps, self._enforcement, self._models,
                                 efforts=self._efforts, usage_measures=self._measures)

    def model_catalogue(self):
        return _fake_catalogue(self._models)

    def known_models(self, home_ref=None):
        return [r['id'] for r in self.model_catalogue()], None

    def default_account(self):
        return base.AccountRef('fake:%s' % self.id)

    def authenticate(self, account):
        return base.AuthStatus(True, 'fake accounts need no login')

    def inventory(self, spec, *, isolated=False):
        if not self._sources:
            return None
        home = spec.account.home_ref if spec.account else None
        return sources.take(home, spec.workdir, spec.opt_ins, isolated=isolated,
                            pins=spec.opt_pins)

    def start(self, spec, step=0):
        base.check_spawnable(spec)
        steps = list(spec.task_contract.get('fake_scenario', ()))
        if spec.task_contract.get('continuation'):
            # a continuation after a hand-off (p12-design-gate D18): a step marked
            # `fresh_only` (the pressure that caused the hand-off) is not repeated
            steps = [x for x in steps if not x.get('fresh_only')]
        # a step marked `attempt: n` runs only in the task's n-th attempt (P13:
        # a first attempt that fails and a second that is right)
        steps = [x for x in steps if x.get('attempt') in (None, spec.attempt)]
        # a step marked `resumed` runs only in a process that was (True) or was not
        # (False) given an earlier session to resume (ADR-0055)
        steps = [x for x in steps if x.get('resumed') in (None, bool(spec.resume_ref))]
        argv = [proc.python_exe(), AGENT, json.dumps(steps), str(int(step))]
        if self._sources:
            argv += sources.flag_argv((spec.inventory or {}).get('flags') or
                                      sources.DEFAULT_FLAGS,
                                      home=spec.account.home_ref if spec.account else None,
                                      workdir=spec.workdir,
                                      exec_dir=base.ExecPaths(spec.execution_id).res)
        if self._tools:
            argv += cc_tools.tool_argv(spec.task_contract.get('action_classes') or (),
                                       spec.inventory)
        if spec.hook_settings:
            spec = replace(spec, env=dict(spec.env, ARCHEUS_HOOK_CMD=json.dumps(
                list(spec.hook_settings))))
        handle, child = base.spawn(spec, argv)
        self._children[spec.execution_id] = child
        self._stopped.discard(spec.execution_id)
        return handle

    def send(self, handle, message):
        raise NotImplementedError('the fake harness is non-interactive: its input is the '
                                  'stdin file')

    def pause(self, handle):
        # cooperative: the PAUSE flag is read by the hook at the next tool call
        return base.PauseResult(halted=False)

    def resume(self, spec, state):
        """Run the scenario again from the step the last process halted at."""
        return self.start(spec, step=(state or {}).get('step', 0))

    def status(self, handle):
        child = self._children.get(handle.execution_id)
        if child is not None and child.pid == handle.pid:
            code = child.poll()
            return base.ProcStatus('running' if code is None else 'exited', code)
        # not ours (a restarted Core): the pid only counts if it is still the
        # process that was created at the recorded time
        alive = (handle.create_time is not None
                 and proc.process_create_time(handle.pid) == handle.create_time)
        if alive:
            return base.ProcStatus('running')
        try:
            ended = base.read_json(os.path.join(handle.exec_dir, 'ended'))
        except (OSError, ValueError):                     # corrupt exit record: no readable exit
            return base.ProcStatus('exited', None)     # (as claude_code/adapter.py status)
        if ended is not None and not isinstance(ended, dict):
            return base.ProcStatus('exited', None)
        ended = ended or {}
        code = ended.get('exit_code')
        if code is None and 'error' not in ended:     # a refused start never ran: its stream is not its own
            code = next((e.get('code') for e in reversed(_this_process(self._whole(handle), handle.pid))
                         if e.get('type') == 'exit'), None)
        return base.ProcStatus('exited', code)

    def inspect(self, handle, offset=0):
        events, offset = base.read_stream(os.path.join(handle.exec_dir, 'stream.jsonl'),
                                          offset, max_bytes=base.READ_BUDGET)
        return base.Snapshot(tuple(events), offset)

    def _whole(self, handle):
        # the terminal facts (exit, result) can sit past one tick's budget: fold to the end
        events, offset = [], 0
        while True:
            snap = self.inspect(handle, offset)
            if snap.offset == offset:
                return events
            events += snap.events
            offset = snap.offset

    def stop(self, handle, *, grace_s=0.0):
        # no hook to halt at a tool boundary, so stop is the registry kill
        if not proc.kill_pid_tree(handle.pid, handle.create_time):
            if proc.process_create_time(handle.pid) is not None:
                raise base.StopRefused('pid %d is not the process this execution started'
                                       % handle.pid)
            return                                  # already gone
        self._stopped.add(handle.execution_id)
        child = self._children.get(handle.execution_id)
        if child is not None:
            try:
                child.wait(timeout=10)
            except Exception:
                pass

    def collect_result(self, handle):
        st = self.status(handle)
        if st.state == 'running':
            raise RuntimeError('execution %s is still running' % handle.execution_id)
        events = _this_process(self._whole(handle), handle.pid)
        results = [e for e in events if e.get('type') == 'result']
        usage = [e['usage'] for e in events if isinstance(e.get('usage'), dict)]
        failure = None
        for e in events:
            if e.get('type') == 'limit':
                failure = 'limit'
            elif e.get('type') == 'error' and e.get('error') == 'rate_limit':
                failure = 'limit'         # how Claude Code words a limit (p12-design-gate D18)
            elif (e.get('type') == 'error' and failure != 'limit'
                  and e.get('kind') in ('resource', 'auth', 'task')):
                # g26 (the real adapter's own pin): a limit owns the end whatever a
                # later kind says, or Core rotates and spends another account's headroom
                # on the same refusal. Ordering between the kinds is left as it was.
                failure = e['kind']
        halt = next((e for e in reversed(events) if e.get('type') == 'halted'), None)
        halted = os.path.exists(base.halted_path(handle.exec_dir))
        if handle.execution_id in self._stopped:
            reason = 'killed'
        else:
            reason = 'ok' if st.exit_code == 0 else 'error'
        return base.ExecutionResult(
            exit_reason=reason, exit_code=st.exit_code,
            reported_summary=results[-1].get('summary', '') if results else '',
            usage=usage[-1] if usage else {}, usage_total=bool(results),
            transcript_path=os.path.join(handle.exec_dir, 'stream.jsonl'),
            failure=failure, halted=halted,
            adapter_state=_state(events, halt))


def _state(events, halt):
    """A resume's state: the session a `session` event named, the step a halt left."""
    out = {'session': e['session_id'] for e in events
           if e.get('type') == 'session' and isinstance(e.get('session_id'), str)}
    if halt is not None and 'at' in halt:
        out['step'] = halt['at']
    return out or None


class FakeCaller:
    """A scripted `headless` harness for own calls.

    `replies` maps a purpose (or `*`) to a list of replies, each consumed in
    turn, the last one repeating: `{'parsed': obj}` (answered as structured
    data natively, or as prose around the JSON when `structured='prompted'`),
    `{'text': '...'}` (a prompted answer verbatim, to script malformed output),
    or `{'error': <CallResult error>, 'detail': ...}`. A reply with `when` is a
    recording: it answers (and keeps answering) any prompt containing that
    text, the first match in order winning; replies without one are the queue.
    `sent` records every (spec, effective prompt) it was given."""

    def __init__(self, id='fake', *, headless=True, structured='native', installed=True,
                 replies=None, models=(FAKE_MODEL,), efforts=(), auth_ok=True,
                 usage_measures=('tokens',), no_tools=True):
        self.id, self.headless, self.structured = id, headless, structured
        self.no_tools = no_tools
        self.installed, self.models = installed, tuple(models)
        self.efforts, self.auth_ok = tuple(efforts), auth_ok
        self.usage_measures = frozenset(usage_measures)
        self._replies = {k: list(v) for k, v in (replies or {}).items()}
        self.sent = []

    def discover(self):
        return base.HarnessInfo(self.id, self.installed, '1', proc.python_exe())

    def capabilities(self, account=None):
        caps = {'headless', 'structured_output'} if self.headless else {'interactive'}
        if self.headless and self.no_tools:
            caps.add('no_tools')            # a scripted reply runs no tool at all
        return base.Capabilities(frozenset(caps), 'none', self.models,
                                 structured_output=self.structured if self.headless else None,
                                 efforts=self.efforts, usage_measures=self.usage_measures)

    def model_catalogue(self):
        return _fake_catalogue(self.models)

    def known_models(self, home_ref=None):
        return [r['id'] for r in self.model_catalogue()], None

    def default_account(self):
        return base.AccountRef('fake:%s' % self.id)

    def why_not(self, account):
        return ''

    def authenticate(self, account):
        return base.AuthStatus(self.auth_ok, 'scripted')

    def call(self, spec):
        prompt = spec.prompt
        if spec.schema is not None and self.structured == 'prompted':
            prompt = base.prompted(prompt, spec.schema)
        self.sent.append((spec, prompt))
        queue = self._replies.get(spec.purpose)
        if queue is None:
            queue = self._replies.get('*') or []
        recorded = [r for r in queue if 'when' in r]
        reply = next((r for r in recorded if r['when'] in spec.prompt), None)
        if reply is None:
            # a recording file: only its queue-less entries are a queue
            plain = [r for r in queue if 'when' not in r] or [
                {'error': 'failed', 'detail': 'no scripted reply for %s' % spec.purpose}]
            reply = plain[0]
            if len(plain) > 1:
                queue.remove(reply)
        if 'error' in reply:
            return base.CallResult(error=reply['error'], detail=reply.get('detail', ''))
        usage = dict(reply.get('usage') or {'tokens_in': 10, 'tokens_out': 5})
        # like Claude Code's envelope, it says which models took part, also when the call named none
        ran = (spec.model,) if spec.model else tuple(m.id for m in self.models[:1])
        if 'text' in reply:
            return base.CallResult(text=reply['text'], parsed=llmcall.parse_json(reply['text']),
                                   usage=usage, models=ran)
        if self.structured == 'native':
            return base.CallResult(text=json.dumps(reply['parsed']), parsed=reply['parsed'],
                                   usage=usage, models=ran)
        text = 'Here is the result:\n```json\n%s\n```' % json.dumps(reply['parsed'])
        return base.CallResult(text=text, parsed=llmcall.parse_json(text), usage=usage, models=ran)


def is_fake_caller(adapter):
    """The provider-terms gate (ADR-0021) exempts scripted adapters, decided by
    class identity like the registry's gate: an `id = 'fake'` on another class,
    or a subclass, is a real adapter and is gated."""
    return type(adapter) is FakeCaller
