"""Policy action classes, decisions and the canonical action (plan §13, domain-model §9).

The closed lists here are what policy rules, tasks and plans name. An Approval
binds to `action_hash(...)` — the exact identity of what is authorised: its
kind, the mission, the plan version (id, number and content digest), the task,
the execution and the canonical actions (p9-design-gate §7, D7). The policy
version it was decided under is recorded beside the hash, never in it: every
use re-evaluates the current policy instead (§8.4).
"""

import hashlib
import json
import re
import shlex
from dataclasses import dataclass

ACTION_CLASSES = (
    'read', 'web', 'write_repo', 'exec', 'git_commit', 'git_push', 'deploy',
    'external_comm', 'destructive', 'spend', 'personal_data', 'install', 'credential',
)
#: What Core itself does, never a task's: judged like any class and named by a
#: rule, never declared by a plan. `mission.start` is firing START on a mission
#: (P19 S4, p19-design-gate B6).
CORE_CLASSES = ('mission.start',)
#: every class a rule or a judged action may name
RULE_CLASSES = ACTION_CLASSES + CORE_CLASSES

#: The four policy decisions, used everywhere (state-machines §0).
DECISIONS = ('ALLOW', 'ASK', 'ALLOW_WITHIN_BOUNDARY', 'DENY')

#: What an approval or a decision can be about (p9-design-gate §8.1). `route`
#: (P10, resource-router §7) is consent to run one task on a fallback account
#: whose policy says `ask`: it authorises no action. `start` (P19 B6) is consent
#: to start one mission, bound to the mission alone: it has no plan yet.
APPROVAL_KINDS = ('plan', 'task', 'action', 'route', 'start')
#: The identity an authorisation is bound to (§7.2): exactly these keys.
BINDING_KEYS = ('mission_id', 'plan_id', 'plan_version', 'plan_digest', 'task_id',
                'task_key', 'execution_id')
#: The closed vocabularies of a rule's `match` and `boundary` (§6).
MATCH_KEYS = ('environment', 'path_glob', 'branch_glob', 'host_glob', 'command_glob',
              'min_cost_band')
BOUNDARY_KEYS = ('paths', 'branches', 'hosts', 'environments', 'max_cost_band')


@dataclass(frozen=True, kw_only=True)
class Action:
    """The canonical form of something an execution or Core wants to do."""
    action_class: str
    target: str
    argv: tuple = None
    diff_hash: str = None
    environment: str = None
    # project-relative globs the action touches (a plan-level item: its task's
    # `touches`); None when unknown (p9-design-gate §3.3)
    paths: tuple = None
    # the branch and host the action names, known only at the action stage
    # (P11, p11-design-gate D16); None when it names none
    branch: str = None
    host: str = None
    # the host a chip may name (P21 D6): only a host of a URL that says its scheme; never
    # policy input (the host field is), and never an argument (slice I, I-F4)
    chip_host: str = None

    def __post_init__(self):
        if self.action_class not in RULE_CLASSES:
            raise ValueError('unknown action class: %r' % (self.action_class,))
        if not (isinstance(self.target, str) and self.target):
            raise ValueError('an action needs a target')
        for k in ('diff_hash', 'environment', 'branch', 'host', 'chip_host'):
            if not (getattr(self, k) is None or isinstance(getattr(self, k), str)):
                raise ValueError('Action.%s is a string or null' % k)
        for k in ('argv', 'paths'):
            v = getattr(self, k)
            if v is None:
                continue
            if not isinstance(v, (list, tuple)):
                raise ValueError('Action.%s is a list of strings' % k)
            if not all(isinstance(a, (str, int, bool)) for a in v):
                raise ValueError('Action.%s members are text, int or bool' % k)
            object.__setattr__(self, k, tuple(str(a) for a in v))

    def canonical_dict(self):
        body = {'class': self.action_class, 'target': self.target}
        for k in ('argv', 'diff_hash', 'environment', 'paths', 'branch', 'host'):
            v = getattr(self, k)
            if v is not None:
                body[k] = list(v) if k in ('argv', 'paths') else v
        return body

    def canonical(self):
        """Stable JSON: same action -> same bytes, whatever order it was built in."""
        return _json(self.canonical_dict())


def _json(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'))


def binding(*, mission_id, plan_id, plan_version, plan_digest, task_id=None, task_key=None,
            execution_id=None):
    """The exact plan version (and task, and execution) an authorisation is for."""
    return {'mission_id': mission_id, 'plan_id': plan_id, 'plan_version': plan_version,
            'plan_digest': plan_digest, 'task_id': task_id, 'task_key': task_key,
            'execution_id': execution_id}


def item(task_key, action):
    """One authorisable item: an action of a task, in canonical form."""
    return {'task': task_key, 'action': action.canonical_dict()}


def action_hash(kind, bind, items):
    """SHA-256 of the exact identity an Approval or a PolicyDecision is bound to
    (p9-design-gate §7.2): the kind, the binding and the canonical items. The
    policy version is deliberately NOT part of it (D7): it is recorded beside
    the hash, and every use of an approval re-evaluates the current policy."""
    if kind not in APPROVAL_KINDS:
        raise ValueError('unknown approval kind: %r' % (kind,))
    if set(bind) != set(BINDING_KEYS):
        raise ValueError('a binding names exactly %s' % (BINDING_KEYS,))
    if kind == 'start':
        if not bind['mission_id'] or any(v is not None for k, v in bind.items()
                                         if k != 'mission_id'):
            raise ValueError('a start binding names its mission and nothing else')
    elif not (bind['mission_id'] and bind['plan_id'] and bind['plan_digest']):
        raise ValueError('a binding names its mission, plan and plan digest')
    body = {'v': 1, 'kind': kind, 'binding': dict(bind),
            'items': sorted((dict(i) for i in items), key=_json)}
    return hashlib.sha256(_json(body).encode('utf-8')).hexdigest()


def shown(argv):
    """An action's argv for a person to read: `canonical._stored_command` keeps the text beside
    the tool, the allowlist keeps the words. A character that would not show, or would reorder the
    line, is written as its escape."""
    argv = [str(a) for a in argv]
    if len(argv) == 4 and re.fullmatch('[0-9a-f]{64}', argv[2]):
        text = '%s: %s [cut here; the whole has SHA-256 %s]' % (argv[3], argv[1], argv[2])
    elif len(argv) == 2 and (re.search(r'\s', argv[0]) or argv[1] in ('Bash', 'PowerShell')):
        text = '%s: %s' % (argv[1], argv[0])
    else:
        text = shlex.join(argv)
    return ''.join(c if c.isprintable() else c.encode('unicode_escape', 'surrogatepass').decode()
                   for c in text)
