"""`archeus-verify` (p13-design-gate §18): verification, merge-back and review,
driven by durable state.

A scan, not an event consumer: `plan()` reads the rows and lists what is due;
`pass_once()` does the first item. After G01, a continuation is found from rows,
so a lost wake-up can only delay work, never lose it. One item at a time; the
checks run outside any transaction; every record goes through
`application/verification.py`, which re-derives the lineage. The worker never
moves a mission: it writes rows and the engine's `advance` judges them.

    due                                                  step
    a VERIFYING task, nothing recorded for its execution  verify_task
    ... its automatic checks passed, a human criterion    verify_human
    an ERROR row, retries left / the mission resumed      retry
    an ERROR row, no retry left                           hold
    integration PENDING or MERGING                        merge
    integration CONFLICT and the mission resumed          retry_merge
    a VERIFYING mission, a criterion unrecorded at head   verify_mission
    a REVIEWING mission with no review of its plan        review
"""

import logging
import os
import sys

from ...infra import paths
from ...infra.db import rows
from ...node import staging
from ...node.local import GitRefused, LocalNode, PathTooLong
from ...node.pv20_switches import checked
from ..application import calls as C
from ..application import errors, lifecycle, optins, resources, verification as V
from ..application.commands import active_plan, cancelled_tasks, open_handbacks
from ..domain import entities
from ..domain.values import Ref
from ..engine import SETTLED
from ..execution.manager import HOOK, mission_branch
from ..homes import scrub_text
from ..redact import redact
from . import evidence, reviewer

log = logging.getLogger('archeus.core')
#: the project opt-in that runs a failed test again at the base revision (T-1068)
BASELINE = ('project', 'verify', 'baseline')

_CODE = 'code'
_HUMAN = 'generic_human'


class _BeforeSweep(Exception):
    """A confined check is due before Core took back what a killed Core left."""


def _rows(conn, cls, **eq):
    return [r.entity for r in rows.where(conn, cls, **eq)]


class VerifyWorker:
    """Verifies, merges and reviews for one Core. `missions` is its
    `commands.Missions`; `calls` its `OwnCalls` (None: no review calls — the
    engine's injected stub reviewer reviews instead); `verify` False leaves
    verification to the engine's injected stub verifier. `booted` says whether
    the manager's boot sweep has run: nothing confined starts before it."""

    def __init__(self, db, *, actor, missions, calls=None, node=None, verify=True,
                 timeout_s=None, switches=None, booted=lambda: True):
        self.db, self.actor, self.missions, self.calls = db, actor, missions, calls
        self.node = node or LocalNode()
        self.verify = verify
        self.switches = checked(switches)
        self.timeout_s = timeout_s or evidence.CHECK_TIMEOUT_S
        self.on_wake = None
        self.stopping = lambda: False
        self.booted, self._said_waiting = booted, False
        # mission -> the state it was left in when its worktree path was too long
        # (T-078); ponytail: in memory, so a restart spends one more refused merge
        self._too_long = {}

    def _do(self, command, **kw):
        return self.db.writer.execute(command, dict(kw, actor=self.actor))

    @property
    def _switch(self):
        return {} if self.switches is None else {'switches': self.switches}

    # ── the worker contract (WorldLoop) ──

    def pending(self):
        with self.db.read() as conn:
            n = len(self.plan(conn))
        if n and self.on_wake is not None:
            self.on_wake()
        return n

    def sweep(self):
        return self._do(V.sweep) if self.verify else []

    def pass_once(self):
        with self.db.read() as conn:
            due = self.plan(conn)
        out = {'changed': False}
        for item in due:
            if self.stopping():
                break
            try:
                if getattr(self, '_' + item[0])(*item[1:]):
                    return {'changed': True, 'did': item[0]}
            except errors.WriterClosed:
                raise
            except _BeforeSweep:          # nothing is written: it stays due
                if not self._said_waiting:
                    self._said_waiting = True
                    log.info('verification: confined checks wait for the boot sweep')
            except V.Refused as e:
                # an item refused on every pass must not starve the ones after it, nor
                # count as progress: the loop would then run again without a wait
                log.info('verification: %s %s refused: %s', item[0], item[1:], e)
                out['did'] = 'lost_race'
            except errors.LOST_RACE as e:
                log.info('verification: %s %s lost a race: %s', item[0], item[1:], e)
                return {'changed': True, 'did': 'lost_race'}
            except OSError as e:
                log.warning('verification: %s %s could not run: %s', item[0], item[1:], e)
        return out

    # ── what is due (§18) ──

    def plan(self, conn):
        due = []
        for m in _rows(conn, entities.Mission):
            if m.state in SETTLED and m.state != 'BLOCKED':
                continue
            plan = active_plan(conn, m.id)
            if plan is None:
                continue
            vs = _rows(conn, entities.Verification, plan_id=plan.entity.id)
            tasks = _rows(conn, entities.Task, plan_id=plan.entity.id)
            if self.verify:
                for t in tasks:
                    due += self._task_due(conn, m, t, vs)
                if V.mission_open(m) and self._mission_due(m, vs):
                    due.append(('verify_mission', m.id))
            if self._too_long.get(m.id, m.state) != m.state:
                del self._too_long[m.id]            # the user moved it on: try again
            for t in tasks:
                if t.integration_state in ('PENDING', 'MERGING') and m.id in self._too_long:
                    continue                        # waits for the user, not a hot loop
                if t.integration_state in ('PENDING', 'MERGING'):
                    # one that may never merge waits for the user (cancel), not a hot loop
                    if V.mergeable_revision(conn, t) is not None:
                        due.append(('merge', t.id))
                elif t.integration_state == 'CONFLICT' and m.state == 'EXECUTING':
                    due.append(('retry_merge', t.id))
            if m.state == 'REVIEWING' and self.calls is not None and self._review_due(conn, m,
                                                                                    plan):
                due.append(('review', m.id))
            if m.state == 'REVIEWING' and _accept_due(conn, plan):
                due.append(('accept', m.id))
        return due

    def _task_due(self, conn, m, t, vs):
        if t.state != 'VERIFYING':
            return []
        e = V.verified_execution(conn, t)
        if e is None:
            return []
        # the engine's rows carry no verifier_version (owner Q76): not the worker's to judge
        mine = [v for v in vs if v.subject == Ref('task', t.id) and v.execution_id == e.id
                and v.verifier_version is not None]
        if not mine:
            return [('verify_task', t.id, e.id)]
        for v in mine:
            if v.state == 'ERROR':
                if not V.unconfined(conn, m.id) and v.verifier_version != V.CONFINED_VERIFIER:
                    # A6: a guarded row is never re-run; it is held once (T-041 C2)
                    hold = not v.holds_mission and m.state == 'EXECUTING'
                    return [('hold', v.id)] if hold else []
                if m.state == 'EXECUTING' and (v.holds_mission or v.errors < V.ERROR_ATTEMPTS):
                    return [('retry', v.id)]
                if not v.holds_mission and m.state == 'EXECUTING':
                    return [('hold', v.id)]
                return []
        if any(v.state in ('RUNNING', 'AWAITING_HUMAN') for v in mine):
            return []
        if all(v.state == 'PASSED' for v in mine) and (V.uncovered(t, mine)
                                                       or V.unconfirmed(mine)):
            return [('verify_human', t.id, e.id)]
        return []

    def _mission_due(self, m, vs):
        at_head = [v for v in vs if v.subject == Ref('mission', m.id)
                   and v.revision == m.integration_head]
        for i, _c in enumerate(m.success_criteria):
            mine = [v for v in at_head if v.criterion == i]
            if not mine:
                return True
            last = mine[-1]
            if last.state == 'ERROR' and not last.holds_mission:
                return True
        return False

    def _review_due(self, conn, m, plan):
        if _rows(conn, entities.Review, plan_id=plan.entity.id):
            return False
        return V.review_stopped(conn, m.id, plan) is None

    def _accept(self, mission_id):
        return self._do(_accept_waived, missions=self.missions, mission_id=mission_id)

    # ── verifying a task (§8, §12.2, §13) ──

    def _workspace_of(self, conn, m, t, e):
        """(root, workspace, revision, base, commands) as observed now; a
        worktree task's uncommitted work is committed first (§12.2)."""
        root = evidence.project_root(conn, m.project_id)
        workspace = e.workdir
        head = self.node.git_head(workspace) if workspace else None
        if head is None:
            return root, workspace, None, None, ((), ())
        dirty = self.node.git_dirty(workspace) if e.branch == V.task_branch(t) else False
        if dirty is None:
            raise OSError('git status could not read the task workspace')
        if dirty:
            head = self.node.git_snapshot(
                workspace, 'archeus: result of task %s (attempt %d)' % (t.key, e.attempt))
        mb = mission_branch(m.id)
        against = mb if self.node.branch_exists(root, mb) else 'HEAD'
        base = (self.node.git_merge_base(root, head, against) if e.branch == V.task_branch(t)
                else None)
        return root, workspace, head, base, evidence.commands(conn, m.project_id, root)

    def _judging(self, m, t, workspace, revision, base):
        """What a person is asked about the change to what decides the checks of *t*'s
        work, or None when it changed nothing of that (Q429). *base* is a worktree
        task's; one in place starts where its first execution did."""
        with self.db.read() as conn:
            in_place = V.verified_execution(conn, t).branch != V.task_branch(t)
            homes = resources.bound_homes(conn, self.db.writer.live)
            if in_place:
                base = V.start_revision(conn, t)
        if revision is None or base is None:
            return V.unreadable('no revision to compare')
        try:
            changes = self.node.git_changes(workspace, base, revision)
            # a worktree was snapshotted; in place, what nobody committed is only on disk
            edited = self.node.git_changes(workspace, revision) if in_place else []
            loose = self.node.git_untracked(workspace) if in_place else []
        except OSError as err:      # a refusal, with its sentence
            return V.unreadable(str(err))
        if changes is None or edited is None or loose is None:
            return V.unreadable('git could not list the change')
        now = {p: s for s, p in changes}
        now.update((p, 'D' if s == 'D' else now.get(p, s)) for s, p in edited)
        now.update((p, 'M' if p in now else 'A') for p in loose)
        on_disk = {p for _s, p in edited} | set(loose)

        def texts(status, path):        # what is only on disk is not read, so it asks
            return ('' if status == 'A' else self.node.git_file(workspace, base, path),
                    '' if status == 'D' else None if path in on_disk
                    else self.node.git_file(workspace, revision, path))
        note = evidence.judging_note(evidence.judging_files(
            [(s, p) for p, s in now.items()], texts))
        return None if note is None else scrub_text(redact(note), homes)

    def _asked_up_front(self, m, t, e, workspace, revision, base):
        """The judging criterion of a task that goes to a person without any check."""
        if m.project_id is None:
            return []
        if e.isolated is True:
            note = V.unreadable('its workspace is isolated') if t.kind in evidence.CODE_KINDS else None
        elif revision is None and t.kind not in evidence.CODE_KINDS:
            note = None
        else:
            note = self._judging(m, t, workspace, revision, base)
        return [] if note is None else [V.judging_criterion(note)]

    def _verify_task(self, task_id, execution_id):
        unreadable = None
        with self.db.read() as conn:
            t = rows.get(conn, entities.Task, task_id).entity
            m = rows.get(conn, entities.Mission, t.mission_id).entity
            e = rows.get(conn, entities.Execution, execution_id).entity
            guarded = not V.unconfined(conn, m.id)
            if e.isolated is True:
                # A5: no Core Git in an isolated workdir, and no revision it claims;
                # legacy None is read as before (owner G1), its commands still withheld
                root, ws, revision, base, (tests, builds) = None, None, None, None, ((), ())
            else:
                try:
                    root, ws, revision, base, (tests, builds) = self._workspace_of(conn, m, t, e)
                except OSError as err:
                    unreadable = err
        if unreadable is not None:
            return self._unreadable(t, e, unreadable)
        indexed = [dict(c, index=i) for i, c in enumerate(t.acceptance)]
        auto = [c for c in indexed if c['check'] == 'automatic']
        prov = evidence.provenance(e)
        route = self._confined_route(m, t, e) if guarded else None
        if route is not None:
            out = self._do(V.start, missions=self.missions, subject=Ref('task', t.id),
                           verifier=_CODE, execution_id=e.id, revision=e.import_revision,
                           provenance=prov, criteria=[dict(c, result='unknown') for c in auto],
                           **self._switch)
            try:
                self._run_confined(out['verification_id'], 0, *route)
            except errors.WriterClosed:
                raise
            except Exception as err:    # any failure after V.start: the row must not stay RUNNING
                self._settle_error(out['verification_id'], err)
            return True
        # A6: a guarded mission's commands never run unconfined; a person decides instead
        cmds = [] if guarded else [('test', c) for c in tests] + [('build', c) for c in builds]
        if not (auto and revision is not None and t.kind in evidence.CODE_KINDS and cmds):
            # nothing deterministic can decide it: a human does (§8.4, §13)
            self._do(V.start, missions=self.missions, subject=Ref('task', t.id),
                     verifier=_HUMAN, execution_id=e.id, revision=revision,
                     base_revision=base, workspace=ws, provenance=prov,
                     criteria=[dict(c, result='unknown') for c in indexed]
                     + self._asked_up_front(m, t, e, ws, revision, base))
            return True
        out = self._do(V.start, missions=self.missions, subject=Ref('task', t.id),
                       verifier=_CODE, execution_id=e.id, revision=revision,
                       base_revision=base, workspace=ws, provenance=prov,
                       criteria=[dict(c, result='unknown') for c in auto])
        try:
            self._run_and_record(out['verification_id'], m, t, root, ws, revision, base, cmds,
                                 out['verifier_version'])
        except errors.WriterClosed:
            raise
        except Exception as err:        # any failure after V.start: the row must not stay RUNNING
            self._settle_error(out['verification_id'], err)
        return True

    def _settle_error(self, vid, err):
        """A row started and then cut short by an OSError settles as an error, so it is
        retried rather than left RUNNING for good (the planner counts RUNNING as covered)."""
        log.warning('verification: %s could not run: %s', vid, err)
        try:
            self._do(V.record, missions=self.missions, verification_id=vid,
                     checks=[{'name': 'run', 'kind': 'git', 'result': 'error', 'detail': str(err)}])
        except V.Refused as refused:
            # not RUNNING any more, or moved on: the other rows of this pass still settle
            log.info('verification: %s not settled: %s', vid, refused)

    def _unreadable(self, t, e, err):
        log.warning('verification: task %s workspace could not be read: %s', t.id, err)
        self._do(V.start, missions=self.missions, subject=Ref('task', t.id),
                 verifier=_HUMAN, execution_id=e.id, revision=None, base_revision=None,
                 workspace=None, provenance=evidence.provenance(e),
                 criteria=[dict(c, index=i, result='unknown')
                           for i, c in enumerate(t.acceptance)]
                 + ([V.judging_criterion(V.unreadable(
                     str(err) if isinstance(err, GitRefused)
                     else 'the workspace could not be read'))]
                    if t.kind in evidence.CODE_KINDS or isinstance(err, GitRefused) else []))
        return True

    # ── confined (A6-4, T-054 C-1013 §4) ──

    def toolchain(self):
        """The Core-staged runtime a confined check may run from, and nothing else
        (owner T-054 Q1 A: a check needing more is a person's)."""
        return [staging.stage(sys.base_prefix, HOOK)]

    def _confined_route(self, m, t, e):
        """((kind, command), argv, toolchain) of a confined run of *e*'s checks,
        decided before any row starts (owner T-054 Q2 A), or None: a person decides."""
        active = (self.switches.confined_verification if self.switches is not None
                  else V.CONFINED_VERIFICATION_ENABLED)
        if not (active and e.import_revision is not None
                and t.kind in evidence.CODE_KINDS
                and any(c['check'] == 'automatic' for c in t.acceptance)):
            return None
        with self.db.read() as conn:
            tests, builds = evidence.commands(conn, m.project_id,
                                              evidence.project_root(conn, m.project_id))
        cmds = [('test', c) for c in tests] + [('build', c) for c in builds]
        # ponytail: one command per attempt, since an attempt is one principal (A6-3);
        # several commands need a principal each, which the contract does not give yet
        if len(cmds) != 1:
            return None
        # the one gate: every confined run takes its arguments from here
        if not self.booted():
            raise _BeforeSweep
        try:
            toolchain = self.toolchain()
        except OSError:
            return None
        argv = evidence.confined_argv(cmds[0][1], toolchain)
        return None if argv is None else (cmds[0], argv, toolchain, m.project_id,
                                          e.import_revision)

    def _run_confined(self, vid, attempt, cmd, argv, toolchain, project_id, revision):
        """Attempt *attempt* of row *vid*, confined over the tree of *revision*; the
        verdict is recorded before its principal goes. No changes check and no Git
        after it: Core materialised the input and runs no Git over what the verifier
        wrote."""
        def record(result):
            checks = [evidence.check_of(cmd[0], cmd[1], argv, result)]
            if V.verdict_of(checks) == 'PASSED':
                # Core runs no Git over an imported workspace: unread, so asked
                checks.append(V.judging_check(V.unreadable('the check ran confined')))
            try:
                self._do(V.record, missions=self.missions, verification_id=vid, checks=checks)
            except V.Refused as err:
                # the verdict is not kept: an error settles the row, so it is retried
                # rather than left RUNNING; a row no longer RUNNING refuses this too
                log.warning('verification: confined %s not recorded: %s', vid, err)
                try:
                    self._do(V.record, missions=self.missions, verification_id=vid,
                             checks=[{'name': evidence.check_name(cmd[0], cmd[1]),
                                      'kind': 'command', 'result': 'error',
                                      'detail': 'verdict not recorded: %s' % err}])
                except V.Refused as again:
                    # nothing awaits this attempt any more: its principal may go
                    log.info('verification: confined %s settled elsewhere: %s', vid, again)
        with self.db.read() as conn:     # K1: no store call may name a recorded workdir
            # workdir is a body field, not a column, and json_extract is banned (SQLite
            # floor): the LIKE decodes only the rows that hold a non-null workdir
            recs = conn.execute('SELECT * FROM executions WHERE body LIKE ? ORDER BY rowid',
                                ('%"workdir": "%',)).fetchall()
            workdirs = [x.entity.workdir for x in (rows.decode(entities.Execution, r)
                                                   for r in recs) if x.entity.workdir]
        self.node.run_confined_check(vid, attempt, argv, toolchain=toolchain,
                                     timeout=self.timeout_s, record=record,
                                     project_id=project_id, revision=revision,
                                     workdirs=workdirs)

    def _with_base(self, vid, m, plan_id, root, base, cmds, checks, version):
        """Advisory, and only for a project opted in (T-1068, `BASELINE`): each failed
        test check also says what its command did at *base*. Run only for a failure,
        through `run_commands` in a detached checkout of *base*, once per (plan, base,
        command): the plan's earlier rows keep it on their checks."""
        if base is None or root is None:
            return checks
        failed = {c['name'] for c in checks if c['kind'] == 'command' and c['result'] == 'fail'}
        mine = [(k, c) for k, c in cmds if k == 'test' and evidence.check_name(k, c) in failed]
        if not mine:
            return checks
        with self.db.read() as conn:
            if BASELINE not in optins.effective(conn, account_id=None,
                                                project_id=m.project_id):
                return checks
            known = {c['name']: c['baseline']
                     for v in _rows(conn, entities.Verification, plan_id=plan_id)
                     for c in v.checks if (c.get('baseline') or {}).get('revision') == base
                     and c['baseline'].get('result') != 'error'}
        todo = [x for x in mine if evidence.check_name(*x) not in known]
        if todo:
            tree = os.path.join(paths.run_dir(), 'verify', vid, 'base', 'tree')
            try:
                try:
                    self.node.base_checkout(root, tree, base)
                except OSError as err:
                    ran = [{'name': evidence.check_name(*x), 'kind': 'command', 'result': 'error',
                            'detail': 'no checkout of the base: %s' % err} for x in todo]
                else:
                    ran = evidence.run_commands(self.node, tree, todo,
                                                verification_id=os.path.join(vid, 'base'),
                                                timeout_s=self.timeout_s,
                                                verifier_version=version)
            finally:
                if not self.node.drop_checkout(root, tree):
                    log.warning('verification: the base checkout %s was not removed', tree)
            known.update((c['name'], evidence.base_of(c, base)) for c in ran)
        return [evidence.with_base(c, known.get(c['name'])) for c in checks]

    def _run_and_record(self, vid, m, t, root, ws, revision, base, cmds, version):
        checks = []
        if t.kind == 'code_change' and base is not None:
            checks.append(evidence.changes_check(self.node, root, base, revision))
            advisory = evidence.weakening_check(self.node, root, base, revision)
            if advisory:
                checks.append(advisory)
        note = self._judging(m, t, ws, revision, base)   # before the commands write anything
        checks += evidence.run_commands(self.node, ws, cmds, verification_id=vid,
                                        timeout_s=self.timeout_s, verifier_version=version)
        checks = self._with_base(vid, m, t.plan_id, root, base, cmds, checks, version)
        now = self.node.git_head(ws)
        moved = now is not None and now != revision
        dirty = None if moved else self.node.git_dirty(ws, tracked_only=True)
        if moved:
            checks.append({'name': 'workspace', 'kind': 'git', 'result': 'error',
                           'detail': 'the workspace moved during verification (%s -> %s)'
                                     % ((revision or '')[:12], (now or '')[:12])})
        elif dirty:
            checks.append({'name': 'workspace', 'kind': 'git', 'result': 'error',
                           'detail': 'the workspace was dirty after verification'})
        elif now is None or dirty is None:      # refused, not observed to move
            unknown = ' and '.join(n for n, v in (('HEAD', now), ('git status', dirty)) if v is None)
            checks.append({'name': 'workspace', 'kind': 'git', 'result': 'error',
                           'detail': 'the workspace could not be checked after verification: '
                                     '%s refused or unavailable' % unknown})
        if note is not None and V.verdict_of(checks) == 'PASSED':
            checks.append(V.judging_check(note))
        self._do(V.record, missions=self.missions, verification_id=vid, checks=checks)

    def _verify_human(self, task_id, execution_id):
        """The automatic checks passed; the task's human criteria wait for you."""
        with self.db.read() as conn:
            t = rows.get(conn, entities.Task, task_id).entity
            vs = [v for v in _rows(conn, entities.Verification, plan_id=t.plan_id)
                  if v.subject == Ref('task', t.id) and v.execution_id == execution_id
                  and v.verifier_version is not None]
            e = rows.get(conn, entities.Execution, execution_id).entity
        first = vs[0]
        left = [dict(c, index=i, result='unknown') for i, c in enumerate(t.acceptance)
                if i in V.uncovered(t, vs)]
        note = V.unconfirmed(vs)
        if note is not None:
            left.append(V.judging_criterion(note))
        self._do(V.start, missions=self.missions, subject=Ref('task', t.id), verifier=_HUMAN,
                 execution_id=e.id, revision=first.revision, base_revision=first.base_revision,
                 workspace=first.workspace, provenance=first.provenance, criteria=left)
        return True

    def _retry(self, verification_id):
        with self.db.read() as conn:
            v = rows.get(conn, entities.Verification, verification_id).entity
        if v.verifier_version == V.CONFINED_VERIFIER:
            return self._retry_confined(v)
        if self._do(V.retry, verification_id=v.id, **self._switch)['state'] != 'RUNNING':
            return True
        try:
            if v.subject.kind == 'task':
                with self.db.read() as conn:
                    t = rows.get(conn, entities.Task, v.subject.id).entity
                    m = rows.get(conn, entities.Mission, t.mission_id).entity
                    root = evidence.project_root(conn, m.project_id)
                    tests, builds = evidence.commands(conn, m.project_id, root)
                cmds = [('test', c) for c in tests] + [('build', c) for c in builds]
                self._run_and_record(v.id, m, t, root, v.workspace, v.revision, v.base_revision,
                                     cmds, v.verifier_version)
            else:
                with self.db.read() as conn:
                    m = rows.get(conn, entities.Mission, v.subject.id).entity
                    root = evidence.project_root(conn, m.project_id)
                    tests, builds = evidence.commands(conn, m.project_id, root)
                cmds = [('test', c) for c in tests] + [('build', c) for c in builds]
                integrated = m.integration_base is not None
                before = self._tree_check(v.workspace, 'workspace_before') if integrated else None
                checks = evidence.run_commands(self.node, v.workspace, cmds, verification_id=v.id,
                                               timeout_s=self.timeout_s,
                                               verifier_version=v.verifier_version)
                checks = self._with_base(v.id, m, v.plan_id, root, v.base_revision, cmds, checks,
                                         v.verifier_version)
                after = self._tree_check(v.workspace, 'workspace_after') if integrated else None
                checks += [c for c in (before, after) if c]
                head = self.node.git_head(v.workspace) if integrated else None
                self._do(V.record, missions=self.missions, verification_id=v.id, checks=checks,
                         head=head)
        except errors.WriterClosed:
            raise
        except Exception as err:        # any failure after V.retry: the row must not stay RUNNING
            self._settle_error(v.id, err)
        return True

    def _retry_confined(self, v):
        """A confined row's next attempt: a new principal (attempt = its errors so far,
        which only grow), and only if it can still run confined - else it is held."""
        with self.db.read() as conn:
            t = rows.get(conn, entities.Task, v.subject.id).entity
            m = rows.get(conn, entities.Mission, t.mission_id).entity
            e = rows.get(conn, entities.Execution, v.execution_id).entity
        route = self._confined_route(m, t, e)
        if route is None:
            return self._hold(v.id)
        if self._do(V.retry, verification_id=v.id, **self._switch)['state'] != 'RUNNING':
            return True
        try:
            self._run_confined(v.id, v.errors, *route)
        except errors.WriterClosed:
            raise
        except Exception as err:        # any failure after V.retry: the row must not stay RUNNING
            self._settle_error(v.id, err)
        return True

    def _hold(self, verification_id):
        self._do(V.hold, missions=self.missions, verification_id=verification_id)
        return True

    # ── merge-back (§12) ──

    def _merge(self, task_id):
        with self.db.read() as conn:
            t = rows.get(conn, entities.Task, task_id).entity
            m = rows.get(conn, entities.Mission, t.mission_id).entity
            root = evidence.project_root(conn, m.project_id)
            revision = V.mergeable_revision(conn, t)
            e = V.verified_execution(conn, t)
        if revision is None:            # PENDING or a MERGING a restart left: before any node call
            raise V.Refused('task %s has no revision a merge may take (A5)' % t.id)
        if t.integration_state == 'PENDING':
            self._do(V.begin_merge, task_id=t.id, revision=revision)
        branch = mission_branch(m.id)
        base = m.integration_base or self.node.git_merge_base(root, revision, 'HEAD')
        try:
            wt = self.node.mission_worktree(root, paths.mission_worktree_path(m.project_id, m.id),
                                            branch, base or revision)
            head = self.node.git_head(wt)
            if head is not None and self.node.git_is_ancestor(root, revision, head):
                outcome, got = 'merged', head          # merged before a restart (§12.4)
            else:
                outcome, got = self.node.git_merge(wt, revision, 'archeus: merge task %s (%s)'
                                                   % (t.key, revision[:12]))
        except (PathTooLong, GitRefused) as err:
            why = '%s: %s' % ('no mission worktree' if isinstance(err, PathTooLong)
                              else 'no merge', err)
            log.warning('verification: merge of task %s: %s', t.id, why)
            if m.state == 'EXECUTING':
                self._do(self.missions.fire, mission_id=m.id, trigger='block', reason=why)
            with self.db.read() as conn:
                self._too_long[m.id] = rows.get(conn, entities.Mission, m.id).entity.state
            return True
        if outcome == 'merged' and not got:
            # record_merge refuses a merge with no head (V.Refused); raised as OSError here,
            # the merge waits and is tried again
            raise OSError('task %s merged but git reads no head' % t.id)
        if outcome == 'merged':
            self._do(V.record_merge, missions=self.missions, task_id=t.id, outcome='merged',
                     head=got, base=base)
            if e is not None and e.workdir and e.branch == V.task_branch(t):
                self.node.remove_worktree(root, e.workdir)   # the removal P11 deferred
        else:
            self._do(V.record_merge, missions=self.missions, task_id=t.id, outcome='conflict',
                     conflicts=got)
        return True

    def _retry_merge(self, task_id):
        self._do(V.retry_merge, task_id=task_id)
        return True

    # ── verifying a mission's criteria (§11, §13) ──

    def _tree_check(self, ws, name='workspace'):
        """An integrated mission's workspace must hold no tracked change around its
        commands, and git must say so: the same rule the task path applies (§8.3)."""
        dirty = self.node.git_dirty(ws, tracked_only=True)
        if not dirty and dirty is not None:
            return None
        return {'name': name, 'kind': 'git', 'result': 'error',
                'detail': ('tracked changes in the workspace' if dirty
                           else 'git status refused or unavailable for the workspace')}

    def _verify_mission(self, mission_id):
        with self.db.read() as conn:
            m = rows.get(conn, entities.Mission, mission_id).entity
            root = evidence.project_root(conn, m.project_id)
            plan = active_plan(conn, m.id)
            vs = [v for v in _rows(conn, entities.Verification, plan_id=plan.entity.id)
                  if v.subject == Ref('mission', m.id)]
            tests, builds = evidence.commands(conn, m.project_id, root)
            guarded = not V.unconfined(conn, m.id)
        if m.integration_base is not None:
            ws = paths.mission_worktree_path(m.project_id, m.id)
            disk = self.node.git_head(ws)
            if disk is not None and disk != m.integration_head:
                # moved on disk since Core recorded it: what was verified is stale
                self._do(V.note_integration_head, mission_id=m.id, head=disk)
                return True
        else:
            ws = None           # no integration branch: nothing recorded to verify in, a person decides
        if guarded:
            ws = None           # A6: every criterion is a person's, and none is run anywhere
        at_head = [v for v in vs if v.revision == m.integration_head]
        cmds = [('test', c) for c in tests] + [('build', c) for c in builds]
        auto, human = [], []
        for i, c in enumerate(m.success_criteria):
            mine = [v for v in at_head if v.criterion == i]
            last = mine[-1] if mine else None
            crit = [{'index': i, 'text': c['text'], 'check': c['check'], 'result': 'unknown'}]
            if last is None:
                (auto if c['check'] == 'automatic' and ws and cmds else human).append((i, crit))
            elif last.state == 'ERROR' and not last.holds_mission:
                # a guarded criterion is never re-run: a fresh row for a person supersedes it
                if not guarded and last.errors < V.ERROR_ATTEMPTS:
                    self._retry(last.id)
                    return True
                human.append((i, crit))     # it could not run twice: a human decides
        for i, crit in human:
            self._do(V.start, missions=self.missions, subject=Ref('mission', m.id),
                     verifier=_HUMAN, criterion=i, revision=m.integration_head, workspace=ws,
                     criteria=crit)
        if auto:
            started = [self._do(V.start, missions=self.missions, subject=Ref('mission', m.id),
                                verifier=_CODE, criterion=i, revision=m.integration_head,
                                base_revision=m.integration_base, workspace=ws,
                                criteria=crit) for i, crit in auto]
            integrated = m.integration_base is not None
            vids = [out['verification_id'] for out in started]
            try:
                before = self._tree_check(ws, 'workspace_before') if integrated else None
                checks = evidence.run_commands(self.node, ws, cmds,
                                               verification_id=vids[0],
                                               timeout_s=self.timeout_s,
                                               verifier_version=started[0]['verifier_version'])
                checks = self._with_base(vids[0], m, plan.entity.id, root,
                                         m.integration_base, cmds, checks,
                                         started[0]['verifier_version'])
                after = self._tree_check(ws, 'workspace_after') if integrated else None
                checks += [c for c in (before, after) if c]
                # the branch may have moved while the commands ran: the last record notes it
                head = self.node.git_head(ws) if integrated else None
            except OSError as err:
                for vid in vids:
                    self._settle_error(vid, err)
                return bool(auto or human)
            for n, vid in enumerate(vids, 1):
                self._do(V.record, missions=self.missions, verification_id=vid, checks=checks,
                         head=head if n == len(vids) else None)
        return bool(auto or human)

    # ── review (§14) ──

    def _review(self, mission_id):
        with self.db.read() as conn:
            m = rows.get(conn, entities.Mission, mission_id).entity
            root = evidence.project_root(conn, m.project_id)
            executed = reviewer.executions_of(conn, m)
            guarded = not V.unconfined(conn, m.id)
            ruled = reviewer.RULES_OPT_IN in optins.effective(conn, account_id=None,
                                                               project_id=m.project_id)
        shown = m.integration_base and m.integration_head and not guarded
        span = (root, m.integration_base, m.integration_head)
        diff = self.node.git_numstat(*span) if shown else None
        patch = (self.node.git_diff(*span, max_bytes=reviewer.PATCH_BYTES, context=3)
                 if shown else None)
        # T-1106: the rules are read at the commit the mission branched from, never
        # from its head or a workspace, so no agent writes its own rules
        review_md = (self.node.git_file(root, m.integration_base, reviewer.RULES_FILE)
                     if ruled and root and m.integration_base else None)
        with self.db.read() as conn:
            homes = resources.bound_homes(conn, self.db.writer.live)
            text = reviewer.prompt(conn, m, diff, homes, reviewer.rules(
                conn, m, review_md, homes) if ruled else (), patch=patch)
            # what the prompt was built from: a human review or a change to the mission that
            # lands while the call runs makes the answer stale. *m* is what the prompt read,
            # so a change since it was loaded counts too
            plan_id = active_plan(conn, m.id).entity.id
            generation = (plan_id, len(_rows(conn, entities.Review, plan_id=plan_id)), _asked(m))
        if shown and patch is None:
            text += ('\nThe change itself could not be read. Name what you could not judge '
                     'under risks.')
        if guarded:
            text += ('\nChanges on the mission branch: withheld, not empty (the mission has '
                     'isolated or unknown provenance).')
        # no tools (K-O2, T-081): the prompt carries the execution's own summaries, and a
        # read tool in Core's state root could open the worktree whose diff is withheld
        ask = dict(purpose='review', source={'kind': 'mission', 'id': m.id},
                   workspace_id=m.workspace_id, project_id=m.project_id, prompt=text,
                   schema=reviewer.SCHEMA, check=reviewer.check,
                   workdir=paths.fresh_call_dir, no_tools=True)
        used = reviewer.forbidden(executed)
        c = self.calls.run(forbidden=used, **ask)
        if c.state == 'unavailable':
            # no independent resource is free: the review runs anyway (§14.3)
            c = self.calls.run(**ask)
        if c.state != 'ok':
            return True             # the call ended itself; counted by `_review_due`
        with self.db.read() as conn:
            res = reviewer.resource_of(conn, c.route_decision_id)
        found = {k: [scrub_text(redact(x), homes) for x in c.parsed.get(k) or ()]
                 for k in entities.REVIEW_LISTS}
        # Q433: the objections are checked against the change before they send work back.
        # A change withheld, unread or cut is not checked: the review stands
        objections = [(k, x) for k in reviewer.OBJECTION_LISTS for x in found[k]]
        answered, dropped = None, []
        if (c.parsed['verdict'] == 'changes_requested' and objections and patch
                and not getattr(patch, 'cut', False) and c.models):
            # the review's call ends first: its slot may be the account's only one
            self._do(_end_answered, answered=[c])
            # Q449: never by a model that took part in the review; with those unknown, or no
            # other free (the call ends unavailable), every objection is kept
            checked = self.calls.run(
                forbidden={'models': sorted(c.models)},
                **dict(ask, prompt=reviewer.check_prompt(patch, objections, homes),
                       schema=reviewer.CHECK_SCHEMA, check=lambda parsed: []))
            answered = [checked] if checked.state == 'ok' else []     # another state ended itself
            if answered:
                kept, dropped = reviewer.judged(checked.parsed, objections, homes)
                found.update(kept)
                with self.db.read() as conn:
                    by = reviewer.resource_of(conn, checked.route_decision_id)
                res = dict(res, check=by)
        self._do(_record_review, missions=self.missions, mission_id=m.id, called=c,
                 verdict=c.parsed['verdict'],
                 summary=scrub_text(redact(c.parsed.get('summary') or ''), homes),
                 independent=reviewer.independent(
                     (res['harness_id'], res['account'], res['model']), executed),
                 reviewer_resource=res, found=found, generation=generation,
                 answered=answered, dropped=dropped)
        return True


def _asked(m):
    """What mission *m* asks for, as its review prompt states it."""
    return (m.objective, m.desired_outcome, m.requirements, m.constraints, m.success_criteria)


def _accept_due(conn, plan):
    """Q321: the plan's latest review accepts and no hand-back is open: the accept a held
    review left out is due (the waiver was recorded)."""
    reviews = _rows(conn, entities.Review, plan_id=plan.entity.id)
    return (bool(reviews) and reviews[-1].state == 'ACCEPTED'
            and not open_handbacks(conn, plan.entity.id)
            and (reviews[-1].principal_id is not None
                 or not cancelled_tasks(conn, plan.entity.id)))


def _accept_waived(tx, *, actor, missions, mission_id):
    missions.accept(tx, actor=actor, mission_id=mission_id, reason='accepted after the waiver')
    return True


def _end_answered(tx, *, actor, answered, reason=None):
    """End the calls that answered and are still open, with their usage."""
    for c in answered:
        C.end_call(tx, actor=actor, route_decision_id=c.route_decision_id,
                   outcome={'state': 'ok', 'attempts': c.attempts, 'account_ref': c.account_ref,
                            **({'reason': reason} if reason else {})},
                   usage=c.usage or None)


def _record_review(tx, *, actor, missions, mission_id, called, verdict, summary, independent,
                   reviewer_resource, found, generation, answered=None, dropped=()):
    """The review and the call's end in one transaction (as the planner records
    a plan with its call's end, P8). An answer whose plan, reviews or mission changed
    while the call ran is superseded: its call's end and usage are kept, no Review row.
    *answered* are the calls still to end: *called* alone when None."""
    plan_id, seen, asked = generation
    answered = [called] if answered is None else answered
    mission = lifecycle.load(tx, entities.Mission, mission_id).entity
    plan = active_plan(tx.conn, mission_id)
    if (mission.state != 'REVIEWING' or plan is None or _asked(mission) != asked
            or (plan.entity.id, len(tx.where(entities.Review, plan_id=plan_id))) != (plan_id, seen)):
        _end_answered(tx, actor=actor, answered=answered,
                      reason='superseded: the mission, its plan or its reviews changed '
                             'during the call')
        V.discarded_review(tx, actor=actor, mission=mission, plan_id=plan_id)
        return None
    _end_answered(tx, actor=actor, answered=answered)
    return V.record_review(tx, actor=actor, missions=missions, mission_id=mission_id,
                           verdict=verdict, reviewer='model', independent=independent,
                           route_decision_id=called.route_decision_id,
                           reviewer_resource=reviewer_resource, summary=summary,
                           dropped=dropped, **found)

