"""Checkpoints (p12-design-gate §8; execution-architecture §6): what an ended
execution did, derived by Core from the rows and from facts the manager
measured, never asked of the agent and never a transcript.

One per ended execution that ran (D5), written in the transaction of the end:
ENDED_OK, ENDED_ERROR, ENDED_KILLED and ENDED_HANDOFF with a process; none for
ABANDONED (nothing ran) or ENDED_REJECTED (P9's decision is the record). A
checkpoint is history: nothing reads it to decide a state, and the only thing
Core reads from it is its rendering (the next execution's prompt suffix, a
hand-off artifact).

`facts` come from outside the transaction (the node reads the workdir, the
manager reads the stream) as plain data:
    files_changed  `git diff --stat` lines of the workdir
    files_changed_total  how many the node counted, when its list was cut (_files_changed)
    decisions      stream lines beginning `DECISION:` (the task contract's convention)
    last_error     the stream's last error line
    context_insufficient  the no-progress guard's reason (ADR-0047 §5), when it fired
"""

import re

from ...infra.artifacts import store as artifacts
from ...infra.db import rows
from ...infra.eventlog import outbox
from ..domain import entities, ids
from ..domain.events import new_event
from ..domain.values import Ref
from ..homes import cut_safe
from ..redact import redact
from ..sessions import render

#: at most this many of each list: a checkpoint is a summary, not a log
MAX_ITEMS = 30
_TRIGGER = {'pressure': 'pressure', 'limit': 'account_change', 'ceiling': 'account_change',
            'handoff_user': 'user', 'pause_timeout': 'pause'}


def trigger_of(e):
    """Why *e* ended, in the checkpoint's vocabulary (§8.1)."""
    if e.state == 'ENDED_OK':
        return 'task_boundary'
    if e.state == 'ENDED_HANDOFF':
        return _TRIGGER.get(e.stop_reason, 'pressure')
    if e.state == 'ENDED_KILLED' and e.stop_reason == 'pause_timeout':
        return 'pause'
    return 'failure'


def ran(e):
    """Whether *e* had a process, which is what earns it a checkpoint."""
    return e.process_seq >= 1 and e.state not in ('ABANDONED', 'ENDED_REJECTED')


def _text(x):
    return str(x.get('text') if isinstance(x, dict) else x)


def _clip(items, homes):
    return tuple(cut_safe(redact(render._CONTROL.sub('', str(i))), homes, 300)
                 for i in list(items)[:MAX_ITEMS])


MORE = '… and %d more'


def _files_changed(facts, homes):
    """The checkpoint's files: at most MAX_ITEMS. When the node counted more than
    it kept (`files_changed_total`, its own 500 cap), the last kept slot says how
    many are left out, so every reader shows the count with no schema change."""
    total = facts.get('files_changed_total')
    if total is None or total <= MAX_ITEMS:
        return _clip(facts.get('files_changed') or (), homes)
    kept = _clip(facts.get('files_changed') or (), homes)[:MAX_ITEMS - 1]
    return kept + (MORE % (total - len(kept)),)


def derive(tx, *, actor, execution, facts=None, context_package_id=None):
    """Write the checkpoint of *execution* (already in its terminal state) and
    its rendering; returns the Checkpoint. A second call for the same execution
    returns the one already written: execution_id is UNIQUE, so the insert would
    fail the transaction."""
    from ..application import resources
    e, facts = execution, facts or {}
    written = of_execution(tx.conn, e.id)
    if written is not None:
        return written
    homes = resources.bound_homes(tx.conn, tx.live)
    m = rows.get(tx.conn, entities.Mission, e.mission_id).entity
    t = rows.get(tx.conn, entities.Task, e.task_id).entity
    plan = rows.get(tx.conn, entities.Plan, e.plan_id).entity if e.plan_id else None
    steps = []
    if plan is not None:
        for r in sorted(rows.where(tx.conn, entities.Task, plan_id=plan.id),
                        key=lambda r: [int(s) if s.isdigit() else s
                                       for s in re.split(r'(\d+)', r.entity.key)]):
            steps.append('%s %s: %s' % (r.entity.key, r.entity.title, r.entity.state))
    problems = ['%s: %s' % (ev.payload.get('decision'), ev.payload.get('reason'))
                for ev in _hooks(tx.conn, e.id)
                if ev.payload.get('decision') in ('deny', 'halt')]
    if e.failure:
        problems.append('the harness reported a %s failure' % e.failure)
    if e.exit_code not in (None, 0):
        problems.append('the process exited with code %s' % e.exit_code)
    if facts.get('last_error'):
        problems.append('last error: %s' % facts['last_error'])
    if facts.get('context_insufficient'):
        problems.append(facts['context_insufficient'])
    decisions = list(facts.get('decisions') or ())
    # ponytail: a mission with no project has no decisions here (a None column never matches)
    known = rows.where(tx.conn, entities.KnowledgeItem, type='DECISION', state='CONFIRMED',
                       project_id=m.project_id) if m.project_id is not None else []
    decisions += ['%s (knowledge %s)' % (k.entity.title, k.entity.id) for k in known][:MAX_ITEMS]
    checks = ['%s: %s' % (v.entity.verifier, v.entity.state)
              for v in rows.where(tx.conn, entities.Verification)
              if v.entity.subject.kind == 'task' and v.entity.subject.id == t.id]
    cp = entities.Checkpoint(
        id=ids.new_id('checkpoint'), execution_id=e.id, mission_id=m.id,
        trigger=trigger_of(e), task_id=t.id, session_id=e.session_id,
        plan_id=plan.id if plan else None, plan_version=plan.plan_version if plan else None,
        as_of_seq=outbox.head(tx.conn), objective=redact(t.objective or t.title),
        constraints=_clip((_text(c) for c in list(m.constraints) + list(t.boundaries)), homes),
        success_criteria=_clip([_text(c) for c in m.success_criteria]
                               + [_text(a) for a in t.acceptance], homes),
        completed_steps=_clip(steps, homes),
        files_changed=_files_changed(facts, homes),
        decisions=_clip(decisions, homes), open_problems=_clip(problems, homes),
        verification=_clip(checks, homes),
        next_action='', context_package_id=context_package_id or m.context_package_id,
        usage=dict(e.usage) if e.usage else None)
    data = render.checkpoint(cp, homes).encode('utf-8')
    sha = artifacts.put(data)
    cp = entities.Checkpoint(**dict(cp.to_dict(), artifact_sha=sha))
    tx.insert(cp, actor=actor)
    from ..application.executions import record_artifact
    record_artifact(tx, actor=actor, execution=e, sha=sha, media_type='text/markdown',
                    size=len(data), kind='checkpoint', label=cp.id)
    tx.append(new_event('checkpoint.created', Ref('checkpoint', cp.id), actor,
                        payload={'execution': e.id, 'trigger': cp.trigger, 'task_id': t.id},
                        workspace=m.workspace_id, project=m.project_id))
    return cp


def _hooks(conn, execution_id):
    return [outbox.decode(r) for r in conn.execute(
        "SELECT * FROM events WHERE subject_kind = 'execution' AND subject_id = ? "
        "AND type = 'execution.hook' ORDER BY seq", (execution_id,))]


def of_execution(conn, execution_id):
    got = rows.where(conn, entities.Checkpoint, execution_id=execution_id)
    return got[0].entity if got else None


def text_of(cp, homes=None, *, briefed=False):
    """The rendering of a checkpoint, or a statement that it is unavailable —
    never an invented one (§18)."""
    try:
        text = artifacts.get(cp.artifact_sha).decode('utf-8')
        return render.checkpoint(cp, homes, briefed=briefed) if homes is not None else text
    except (OSError, ValueError, TypeError):
        return ('[checkpoint %s of execution %s is unavailable: its rendering could not be '
                'read. Continue from the task and the workdir.]' % (cp.id, cp.execution_id))
