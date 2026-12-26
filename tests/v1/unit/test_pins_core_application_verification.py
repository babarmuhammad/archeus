"""T-408: a hand-mutant pass over `archeus/core/application/verification.py`.

Twenty of the module's security-relevant conditions were read against every test
in tests/v1 that mentions the module (test_verification_units, test_gaps11/17/19/20/27,
test_gaps_core_application_verification, test_gaps_core_verification_worker,
test_r52_*, test_t144_*, integration/test_verification and integration/test_provenance)
and asked: would the test still pass if this comparison were inverted, this `not`
dropped, this membership loosened, this default changed? Every test below is for a condition
whose answer was UNCOVERED, and each says in its docstring the mutation it kills.

Nothing here edits the module. The rig is the one the sibling probes of the other
application modules use (tests/v1/unit/test_execution_units.py,
test_gaps_core_application_verification.py): the real commands on the real writer of a
`Database.open()` under the test's own `ARCHEUS_HOME` (the autouse fixture of
tests/v1/conftest.py), rows placed by one-transaction inserts, and mission moves through
the real `commands.Missions` with the P1 allow-all policy and an injected guard
snapshot — so a block or a resume proven here is a real edge of P3's machine and
answers the same on Windows and Linux. No process, no git, no network, no clock: the
only OS surface is the artifact store under `ARCHEUS_HOME`, and no test here reads a
check's evidence.
"""

import copy
import json

import pytest

from archeus.core import ports
from archeus.core.application import commands
from archeus.core.application import verification as V
from archeus.core.domain import entities, guards, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.execution import manager
from archeus.infra.db import Database, rows

HEAD = 'c' * 40            # the mission branch head, as recorded
RECV = 'a' * 40            # the revision a merge may take
MERGED = 'b' * 40          # the head a merge left behind
BASE = 'd' * 40            # the merge base a mission already had
NEW_BASE = '9' * 40        # a base a merge reports for a mission that had none
#: a credential a runner's error text may carry: what `record` must never store bare
PASSWORD = 'Hunter2' + 'Pass9'
SECRET = 'clone https://dev:' + PASSWORD + '@git.repo.invalid/acme/app.git'


def who(kind='user_device'):
    """A principal of *kind*: the only thing a caller may claim to be."""
    return Ref(kind, ids.new_id('principal'))


class Missions:
    """The runtime's `Missions`, under test: every call is recorded and handed to
    the real object, whose guard snapshot is fixed here."""

    def __init__(self, facts=None):
        self.calls = []
        fixed = facts or guards.MissionFacts(review='ACCEPTED')
        self._ms = commands.Missions(policy=ports.AllowAllPolicy(),
                                     facts=lambda tx, row: fixed)

    def fire(self, tx, *, actor, mission_id, trigger, reason, expected_version=None):
        self.calls.append((trigger, mission_id))
        return self._ms.fire(tx, actor=actor, mission_id=mission_id, trigger=trigger,
                             reason=reason, expected_version=expected_version)

    def resume(self, tx, *, actor, mission_id, reason):
        self.calls.append(('resume', mission_id))
        return self._ms.resume(tx, actor=actor, mission_id=mission_id, reason=reason)

    def pause(self, tx, *, actor, mission_id, reason='paused on request'):
        self.calls.append(('pause', mission_id))
        return self._ms.pause(tx, actor=actor, mission_id=mission_id, reason=reason)

    def accept(self, tx, *, actor, mission_id, reason):
        self.calls.append(('accept', mission_id))
        return self._ms.accept(tx, actor=actor, mission_id=mission_id, reason=reason)


# ── seeding: one transaction each, no command and no process ────────────────

def _seed(db, actor, *, mission=None, plan=None, task=None, execution=None, worktree=False):
    """One EXECUTING mission, its plan in force, one VERIFYING task and the
    execution whose end moved it there. `mission`, `task` and `execution` override
    a default field of that row; `worktree` gives the execution the branch P11
    gives a worktree task."""
    mid, pid, tid, eid = (ids.new_id(k) for k in ('mission', 'plan', 'task', 'execution'))
    m = dict(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M', objective='o',
             state='EXECUTING', integration_head=HEAD,
             success_criteria=({'text': 'it works', 'check': 'automatic'},))
    p = dict(id=pid, mission_id=mid, state='APPROVED', plan_version=1)
    t = dict(id=tid, plan_id=pid, mission_id=mid, key='t1', title='T', kind='code_change',
             state='VERIFYING', acceptance=({'text': 'it works', 'check': 'automatic'},))
    e = dict(id=eid, task_id=tid, mission_id=mid, plan_id=pid, attempt=1, state='ENDED_OK',
             isolated=False, process_seq=1, harness_id='fake', model='m-large',
             import_revision=None, branch=None)
    m.update(mission or {})
    p.update(plan or {})
    t.update(task or {})
    e.update(execution or {})
    if worktree:
        e['branch'] = '%s.%s' % (manager.mission_branch(mid), t['key'])

    def run(tx, **_):
        for row in (entities.Mission(**m), entities.Plan(**p), entities.Task(**t)):
            tx.insert(row, actor=actor)
        tx.insert(entities.Execution(**e), actor=actor)
        tx.append(new_event('mission.created', Ref('mission', mid), actor,
                            payload={'fields': []}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return {'mid': mid, 'pid': pid, 'tid': tid, 'eid': eid}


def _insert(db, actor, entity, subject=None, type_='mission.updated'):
    """One more row, with the event its insert owes. A state field may be given
    here (an insert is not a move); only an edge may set one on an update."""
    sub = subject if subject is not None else Ref('mission', entity.mission_id)

    def run(tx, **_):
        tx.insert(entity, actor=actor)
        tx.append(new_event(type_, sub, actor, payload={'fields': []},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})
    return entity.id


def _verification(db, actor, w, **over):
    """A Verification row already in the database in the shape the test needs —
    a state, a plan or an error count no command of this module can put there."""
    row = dict(id=ids.new_id('verification'), subject=Ref('task', w['tid']), verifier='code',
               plan_id=w['pid'], execution_id=w['eid'], state='RUNNING', criteria=_criteria(0),
               checks=(), errors=0)
    row.update(over)
    return _insert(db, actor, entities.Verification(**row), subject=Ref('verification', row['id']),
                   type_='verification.created')


def _running(db, actor, w, **kw):
    """A RUNNING code verification of the seeded task, covering criterion 0."""
    kw.setdefault('criteria', _criteria(0))
    return _do(db, V.start, actor=actor, missions=Missions(), subject=Ref('task', w['tid']),
               verifier='code', execution_id=w['eid'], **kw)['verification_id']


def _waiting(db, actor, w, missions=None, **kw):
    """The task's generic_human row awaiting a decision, as the sink starts it."""
    kw.setdefault('execution_id', w['eid'])
    return _do(db, V.start, actor=actor, missions=missions or Missions(),
               subject=Ref('task', w['tid']), verifier='generic_human', **kw)['verification_id']


def _errored(db, actor, w, checks=None, **kw):
    """A RUNNING row recorded into ERROR (the verifier could not run)."""
    vid = _running(db, actor, w, **kw)
    _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
        checks=checks or [_errored_check()])
    assert _row(db, entities.Verification, vid).state == 'ERROR'
    return vid


def _merging(db, actor, **seed):
    """A task whose verified worktree execution has one PASSED verification of
    RECV and whose merge-back is MERGING: where P13 leaves work being merged."""
    w = _seed(db, actor, worktree=True, **seed)
    _do(db, V.record, actor=actor, missions=Missions(),
        verification_id=_running(db, actor, w, revision=RECV), checks=[_passing()])
    assert _row(db, entities.Task, w['tid']).integration_state == 'PENDING'
    assert _do(db, V.begin_merge, actor=actor, task_id=w['tid'],
               revision=RECV)['integration_state'] == 'MERGING'
    return w


def _do(db, command, missions=None, **kw):
    """One P13 command on the writer, exactly as the runtime submits it."""
    args = dict(kw)
    if missions is not None:
        args['missions'] = missions
    return db.writer.execute(command, args)


def _row(db, cls, entity_id):
    with db.read() as c:
        r = rows.get(c, cls, entity_id)
    return None if r is None else r.entity


def _events(db, type_):
    """The payloads of the events of *type_*, oldest first."""
    with db.read() as c:
        return [json.loads(p) for (p,) in c.execute(
            'SELECT payload FROM events WHERE type = ? ORDER BY seq', (type_,))]


def _n_events(db):
    with db.read() as c:
        return c.execute('SELECT COUNT(*) FROM events').fetchone()[0]


def _passing(name='suite'):
    return {'name': name, 'kind': 'command', 'result': 'pass'}


def _errored_check(name='suite'):
    return {'name': name, 'kind': 'command', 'result': 'error',
            'detail': 'the runner is not installed'}


def _criteria(*indexes):
    """The criterion readings the sink hands `start`, each still `unknown`."""
    return tuple({'index': i, 'text': 'it works', 'check': 'automatic', 'result': 'unknown'}
                 for i in indexes)


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


# ── start: what a caller may not claim (§8.2) ───────────────────────────────

def test_a_mission_criterion_row_carries_no_execution_and_no_verified_identity(db):
    """verification.py:207 (`plan_id, who, execution_id = active_plan(...).entity.id,
    None, None`): the lineage of a mission-criterion row is the mission and the plan in
    force, and nothing a caller passes may pin it to an execution. Name a caller's own
    execution there and the row reads as the task's verdict — `settle_task` counts rows
    by `execution_id`, so a human criterion could move a task or its merge. Killing
    mutation: pass the caller's `execution_id` through (the row and its `verification.created`
    event then name it) or fill `performed_by` from it. The task row of the same plan keeps
    naming its execution, which is what the re-derived lineage is for."""
    actor = who()
    w = _seed(db, actor, mission={'state': 'VERIFYING'})
    vid = _do(db, V.start, actor=actor, missions=Missions(),
              subject=Ref('mission', w['mid']), verifier='generic_human', criterion=0,
              revision=HEAD, execution_id=w['eid'], criteria=_criteria(0))['verification_id']
    v = _row(db, entities.Verification, vid)
    assert (v.subject, v.plan_id, v.criterion, v.state) \
        == (Ref('mission', w['mid']), w['pid'], 0, 'AWAITING_HUMAN')
    assert (v.execution_id, v.performed_by) == (None, None)
    (created,) = [e for e in _events(db, 'verification.created')
                  if e['subject'] == {'kind': 'mission', 'id': w['mid']}]
    assert created['execution_id'] is None and created['plan_id'] == w['pid']
    # the task's own row is bound to the execution whose end moved it: the None is
    # the mission branch's, not a blanket one
    task_row = _row(db, entities.Verification, _running(db, actor, w))
    assert task_row.execution_id == w['eid']
    assert task_row.performed_by['harness_id'] == 'fake'


# ── record: what becomes durable evidence (§8.4, §19) ───────────────────────

@pytest.mark.parametrize('check,refused', [
    ({'kind': 'command', 'result': 'pass'}, True),
    ({'name': 'suite', 'result': 'pass'}, True),
    ({'name': 'suite', 'kind': 'command'}, True),
    ({'name': 'suite', 'kind': 'command', 'result': 'pass', 'exit_code': 0, 'detail': ''}, False),
], ids=['no-name', 'no-kind', 'no-result', 'other-keys-are-fine'])
def test_a_check_must_name_its_name_kind_and_result(db, check, refused):
    """verification.py:252 (`if not all(k in c for k in ('name', 'kind', 'result'))`):
    the three keys every later reader indexes. Loosen it to `any`, or drop it, and a
    check without a `kind` reaches `verdict_of` as a KeyError (a 500 out of the writer,
    with the row left RUNNING) and a check without a `name` reaches the audit reason as
    one; tighten it to an exact key set and the exit code, duration and detail a real
    check carries are refused. A refusal writes nothing."""
    actor = who()
    w = _seed(db, actor)
    vid = _running(db, actor, w)
    before, events = _row(db, entities.Verification, vid), _n_events(db)
    if refused:
        with pytest.raises(V.Refused, match='names its name, kind and result'):
            _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
                checks=[dict(check)])
        assert _row(db, entities.Verification, vid) == before
        assert _n_events(db) == events
        return
    out = _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
              checks=[dict(check)])
    assert out['state'] == 'PASSED'
    assert _row(db, entities.Verification, vid).checks[0]['exit_code'] == 0


def test_a_textual_check_detail_is_redacted_before_it_is_stored(db):
    """verification.py:254-255 (`if isinstance(c.get('detail'), str): c['detail'] =
    redact(c['detail'])`): the detail of a failed command is the runner's own text, and
    the same string becomes the row's `error`, which the TUI and `attention` print. Drop
    the call and the credential below is durable in the row, its checks and its events;
    redact only the `error` field and it is still durable in `checks`."""
    actor = who()
    w = _seed(db, actor)
    vid = _running(db, actor, w)
    out = _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
              checks=[{'name': 'suite', 'kind': 'command', 'result': 'error',
                       'detail': SECRET}])
    assert out['state'] == 'ERROR'
    v = _row(db, entities.Verification, vid)
    assert PASSWORD not in json.dumps({'checks': v.checks, 'error': v.error})
    assert v.checks[0]['detail'].startswith('clone https://[redacted]@')
    assert v.error == v.checks[0]['detail']
    assert PASSWORD not in json.dumps(_events(db, 'verification.state_changed'))


def test_a_check_detail_that_is_not_text_is_stored_exactly_as_it_was_given(db):
    """verification.py:254 (`isinstance(c.get('detail'), str)`): only text goes through
    `redact`, which raises TypeError on anything else. Drop the guard and a structured
    detail — what `evidence` gives for a baseline or a finding list — is a TypeError out
    of the writer, and `str`ing it instead would rewrite the evidence the verdict rests
    on. It is stored as it came, and the row still gets its verdict."""
    actor = who()
    w = _seed(db, actor)
    vid = _running(db, actor, w)
    given = [{'name': 'suite', 'kind': 'command', 'result': 'pass'},
             {'name': 'diff', 'kind': 'git', 'result': 'pass',
              'detail': {'files': ['a.py'], 'exit': 0}, 'findings': ({'sev': 'low'},)}]
    assert _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
               checks=given)['state'] == 'PASSED'
    v = _row(db, entities.Verification, vid)
    assert v.checks[1]['detail'] == {'files': ['a.py'], 'exit': 0}
    assert v.checks[1]['findings'] == [{'sev': 'low'}]


def test_record_never_writes_into_the_checks_it_was_handed(db):
    """verification.py:250 (`checks = tuple(dict(c) for c in checks)`): the row gets
    copies, because the loop redacts and annotates in place. Take the copy away and the
    caller's own dicts — a worker holding them for its next pass, or a retry of the same
    battery — come back redacted, so the second reading of a check is not the first."""
    actor = who()
    w = _seed(db, actor)
    vid = _running(db, actor, w)
    given = [{'name': 'suite', 'kind': 'command', 'result': 'error', 'detail': SECRET}]
    untouched = copy.deepcopy(given)
    assert _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
               checks=given)['state'] == 'ERROR'
    assert given == untouched and len(given) == 1
    assert PASSWORD in json.dumps(given)
    assert PASSWORD not in json.dumps(_row(db, entities.Verification, vid).checks)


@pytest.mark.parametrize('handed', [True, False, 'empty'],
                 ids=['caller-hands-a-reading', 'row-owns-its-readings',
                      'caller-hands-no-readings-at-all'])
def test_record_reads_the_criteria_it_is_given_and_otherwise_the_rows_own(db, handed):
    """verification.py:279 (`readings(criteria if criteria is not None else v.criteria,
    state)`): a caller that hands the verdict a criterion reading is believed, and one
    that hands none gets the row's own — `None` is not `()`, and an empty default would
    silently drop every criterion of a mission from the durable reading. `criteria or
    v.criteria` is the same bug for the empty list; `v.criteria` alone ignores the
    argument outright."""
    actor = who()
    w = _seed(db, actor)
    human = {'index': 1, 'text': 'it reads', 'check': 'human', 'result': 'unknown'}
    vid = _do(db, V.start, actor=actor, missions=Missions(), subject=Ref('task', w['tid']),
              verifier='code', execution_id=w['eid'], criteria=_criteria(0))['verification_id']
    out = _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
              checks=[_passing()],
              criteria=[*_criteria(0), human] if handed is True
              else [] if handed == 'empty' else None)
    assert out['state'] == 'PASSED'
    v = _row(db, entities.Verification, vid)
    assert [c['index'] for c in v.criteria] == (
        [0, 1] if handed is True else [0] if handed is False else [])
    if handed in (True, False):
        assert v.criteria[0]['result'] == 'satisfied'
        assert _row(db, entities.Task, w['tid']).state == 'SUCCEEDED'
    if handed is True:
        assert v.criteria[1]['result'] == 'unknown'     # a human one is never auto-satisfied
    if handed == 'empty':
        assert out['task_state'] == 'VERIFYING'         # nothing is covered under it


def test_a_control_character_in_a_check_name_never_reaches_the_audit_reason(db):
    """verification.py:281-282 (`''.join(ch for ch in c['name'] if ch.isprintable())`):
    a check name is the caller's text and the reason of the `verification.state_changed`
    event is built from it, on the way to the log, the TUI and the API. Drop the filter
    and a name carrying a newline forges a second log line (and an ANSI escape reaches a
    terminal). The name is only filtered where it is quoted: the entity keeps what ran."""
    actor = who()
    w = _seed(db, actor)
    vid = _running(db, actor, w)
    name = 'suite\nFAILED\x07 check'
    assert _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
               checks=[{'name': name, 'kind': 'command', 'result': 'error'}])['state'] == 'ERROR'
    (changed,) = [e for e in _events(db, 'verification.state_changed')
                  if e.get('to') == 'ERROR' and e.get('reason', '').startswith('verifier code')]
    assert changed['reason'] == 'verifier code: suiteFAILED check: error'
    assert all(ch.isprintable() for ch in changed['reason'])
    assert _row(db, entities.Verification, vid).checks[0]['name'] == name


@pytest.mark.parametrize('already,want', [
    (0, 1),
    (1, 2),
], ids=['first-error', 'second-error'])
def test_every_error_is_counted_on_the_row(db, already, want):
    """verification.py:284 (`fields.update(errors=v.errors + 1, ...)`): the count is the
    row's own, carried across a retry, and `retry`'s cap (`verification.py:364`) reads
    it. Reset it to 1 on every error — or let `retry` not clear `holds_mission` — and a
    verifier that fails on the same row forever is never asked of the user: the loop
    bounds of §6 are the whole of the retry defence."""
    actor = who()
    w = _seed(db, actor)
    vid = _errored(db, actor, w)
    assert _row(db, entities.Verification, vid).errors == 1
    if already:
        _do(db, V.retry, actor=actor, verification_id=vid)
        assert _row(db, entities.Verification, vid).state == 'RUNNING'
        _do(db, V.record, actor=actor, missions=Missions(), verification_id=vid,
            checks=[_errored_check()])
    v = _row(db, entities.Verification, vid)
    assert (v.state, v.errors, v.error) == ('ERROR', want, 'the runner is not installed')
    if want == V.ERROR_ATTEMPTS:
        with pytest.raises(V.Refused, match='it failed 2 times'):
            _do(db, V.retry, actor=actor, verification_id=vid)


@pytest.mark.parametrize('errors,want', [
    (0, 1),
    (2, 3),
], ids=['fresh-row', 'row-that-had-errored'])
def test_the_boot_sweep_counts_the_errors_a_row_already_had(db, errors, want):
    """verification.py:483 (`fields={'errors': r.entity.errors + 1, ...}`): a row that
    crashed a Core is retried like any other error, and §6 counts its errors for good.
    Count this one alone (`'errors': 1`) and a verifier that crashes Core after two
    errors comes back under the cap forever, retried by every boot."""
    actor = who()
    w = _seed(db, actor)
    vid = _verification(db, actor, w, state='RUNNING', errors=errors)
    assert _do(db, V.sweep, actor=actor) == [vid]
    v = _row(db, entities.Verification, vid)
    assert (v.state, v.errors, v.error) == ('ERROR', want, 'core_restarted')


# ── what is counted, and what keeps a mission held (§13, §17) ───────────────

def test_settle_task_counts_only_the_rows_of_the_plan_in_force(db):
    """verification.py:306 (`tx.where(entities.Verification, plan_id=t.plan_id)`): a
    verdict is read under the plan recorded on it, so a row that names another plan —
    a plan version the mission has moved past, whose task and execution it still
    names — can neither fail this task nor be one of the PASSED rows that succeed it.
    Drop the filter (or match on the subject and execution alone, which a stale row
    also satisfies) and this one task goes to its final failure on a verdict of a plan
    that no longer exists."""
    actor = who()
    w = _seed(db, actor, plan={'plan_version': 2})
    stale = _insert(db, actor, entities.Plan(id=ids.new_id('plan'), mission_id=w['mid'],
                                             state='SUPERSEDED', plan_version=1))
    passed = _verification(db, actor, w, state='PASSED', criteria=(
        {'index': 0, 'text': 'it works', 'check': 'automatic', 'result': 'satisfied'},))
    _verification(db, actor, w, plan_id=stale, state='FAILED',
                  error='the runner is not installed')
    assert _do(db, V.settle_task, actor=actor, task_id=w['tid']) == {
        'state': 'SUCCEEDED', 'changed': True}
    t = _row(db, entities.Task, w['tid'])
    assert (t.state, t.failure_class, t.integration_state) == ('SUCCEEDED', None, None)
    assert _row(db, entities.Verification, passed).state == 'PASSED'


@pytest.mark.parametrize('holds,resumed', [
    (True, False),
    (False, True),
], ids=['row-still-holds', 'row-no-longer-holds'])
def test_an_error_row_that_holds_the_mission_keeps_it_held_through_a_decision(db, holds,
                                                                              resumed):
    """verification.py:463 (`if v.holds_mission and v.state in ('AWAITING_HUMAN',
    'ERROR')`): of the six verification states exactly these two hold a mission, and
    only while the row says so. Leave 'ERROR' out and the last human decision resumes
    a mission whose verifier still cannot run — the worker's `hold` asked for a person
    and the mission is handed back to the engine; leave out `holds_mission` and an
    ordinary error Core is about to retry on its own holds a mission forever."""
    actor = who()
    w = _seed(db, actor)
    vid = _errored(db, actor, w)
    ms = Missions()
    if holds:
        assert _do(db, V.hold, actor=actor, missions=ms, verification_id=vid) == \
            {'verification_id': vid, 'held': True}
    waiting = _waiting(db, actor, w, missions=ms)
    assert _row(db, entities.Mission, w['mid']).state == 'BLOCKED'
    assert _row(db, entities.Verification, vid).holds_mission is holds
    out = _do(db, V.decide, actor=actor, missions=ms, verification_id=waiting,
              decision='accept')
    assert out['resumed'] is resumed
    assert [c for c, _m in ms.calls].count('resume') == (1 if resumed else 0)
    assert _row(db, entities.Mission, w['mid']).state == ('EXECUTING' if resumed else 'BLOCKED')


# ── merge-back: what the mission branch is told (§12) ────────────────────────

@pytest.mark.parametrize('state,fired', [
    ('EXECUTING', True),
    ('PAUSED', False),
], ids=['executing-mission', 'paused-mission'])
def test_a_merge_conflict_blocks_only_an_executing_mission(db, state, fired):
    """verification.py:531 (`if m.state == 'EXECUTING'`): a conflict asks the engine to
    block the mission, and only a mission actually running has a hold to take. Fire it
    in every state and a conflict that arrives while the user has the mission paused
    (or already blocked) rewrites where it really was — `held_from` is what `resume`
    returns it to — or dies on an edge that does not exist."""
    actor = who()
    w = _merging(db, actor)
    ms = Missions()
    if state != 'EXECUTING':
        _do(db, ms.pause, actor=actor, mission_id=w['mid'])
        assert _row(db, entities.Mission, w['mid']).state == state
    out = _do(db, V.record_merge, actor=actor, missions=ms, task_id=w['tid'],
              outcome='conflict', conflicts=('a.py',))
    assert out['integration_state'] == 'CONFLICT' and out['conflicts'] == ['a.py']
    t = _row(db, entities.Task, w['tid'])
    assert (t.integration_state, t.conflicts) == ('CONFLICT', ('a.py',))
    assert (('block', w['mid']) in ms.calls) is fired
    assert _row(db, entities.Mission, w['mid']).state == ('BLOCKED' if fired else state)


def test_a_merged_task_records_the_base_the_mission_did_not_have(db):
    """verification.py:521-522 and :563 (`base=m.integration_base or base` handed to
    `note_integration_head`, whose own gate is `if base and not m.integration_base`):
    the merge base is recorded once, by the first merge that reports one, and the
    mission's own is never overwritten by a later claim. The two halves are one rule —
    the call site hands the mission's own base when it has one and the gate ignores a
    base for a mission that already has it — so both are pinned here, on the merge and
    on a second direct note. Pass the merge's own base through unconditionally and the
    mission's base walks with every task merged after it, which is the base every later
    review, `mergeable_revision` and the mission diff is read against; keep only the
    mission's own and a mission that had none never learns one."""
    actor = who()
    w = _merging(db, actor)
    assert _row(db, entities.Mission, w['mid']).integration_base is None
    out = _do(db, V.record_merge, actor=actor, missions=Missions(), task_id=w['tid'],
              outcome='merged', head=MERGED, base=NEW_BASE)
    assert out['head'] == MERGED
    m = _row(db, entities.Mission, w['mid'])
    assert (m.integration_head, m.integration_base) == (MERGED, NEW_BASE)
    (updated,) = [e for e in _events(db, 'mission.updated') if 'integration_base' in e]
    assert updated['integration_base'] == NEW_BASE and updated['fields'] == [
        'integration_base', 'integration_head']

    w2 = _merging(db, actor, mission={'integration_base': BASE})
    _do(db, V.record_merge, actor=actor, missions=Missions(), task_id=w2['tid'],
        outcome='merged', head=MERGED, base=NEW_BASE)
    m2 = _row(db, entities.Mission, w2['mid'])
    assert (m2.integration_head, m2.integration_base) == (MERGED, BASE)
    # a later note, naming yet another base, moves only the head
    _do(db, V.note_integration_head, actor=actor, mission_id=w2['mid'], head=HEAD,
        base='e' * 40)
    m2 = _row(db, entities.Mission, w2['mid'])
    assert (m2.integration_head, m2.integration_base) == (HEAD, BASE)
