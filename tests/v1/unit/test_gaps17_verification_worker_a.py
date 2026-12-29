"""T-1555: gap probes for archeus/core/verification/worker.py's review call and its
recording (531-594). Every seam is faked: no database, git, network or subprocess.
Probe 1 of the card (the record loop in _verify_mission) needs the whole verify flow, so
it is replaced here by the no-project-root branch of the rules read (551).
"""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from archeus.core.application import calls as C
from archeus.core.application import optins
from archeus.core.application import resources
from archeus.core.application import verification as V
from archeus.core.domain import entities
from archeus.core.verification import evidence, reviewer
from archeus.core.verification import worker as W

MISSION = SimpleNamespace(id='M1', project_id='P1', workspace_id='W1',
                          integration_base='B', integration_head='H', state='REVIEWING',
                          objective='o', desired_outcome=None, requirements=(), constraints=(),
                          success_criteria=())
OK = SimpleNamespace(state='ok', parsed={'verdict': 'accept', 'risks': ['r']},
                     route_decision_id='RD', attempts=1, account_ref='a', usage=None)
HOMES = SimpleNamespace(_key_rx=None, patterns=(), keys={})


@pytest.fixture
def review(monkeypatch):
    s = SimpleNamespace(log=[], runs=[], responses=[OK], ruled=True, guarded=False, root='R',
                        executed=[('h', 'acc', 'm')], m=MISSION, resource={
                            'harness_id': 'h2', 'account': 'acc2', 'model': 'mx'})

    @contextmanager
    def read():
        yield 'CONN'
    node = SimpleNamespace(
        git_numstat=lambda root, base, head: s.log.append(('numstat', root, base, head)) or 'NUM',
        git_diff=lambda root, base, head, max_bytes, context: 'PATCH',
        git_file=lambda root, base, path: s.log.append(('file', root, base, path)) or 'RULES')
    calls = SimpleNamespace(run=lambda **kw: (s.runs.append(kw), s.responses.pop(0))[1])
    w = W.VerifyWorker.__new__(W.VerifyWorker)
    w.db = SimpleNamespace(read=read, writer=SimpleNamespace(live='LIVE'))
    w.node, w.calls, w.missions = node, calls, 'MISSIONS'
    w._do = lambda fn, **kw: s.log.append(('do', fn, kw))
    s.w = w
    monkeypatch.setattr(W.rows, 'get', lambda conn, kind, id_: SimpleNamespace(entity=s.m))
    monkeypatch.setattr(evidence, 'project_root', lambda conn, pid: (
        s.log.append(('root', pid)), s.root)[1])
    monkeypatch.setattr(reviewer, 'executions_of', lambda conn, m: (
        s.log.append(('executed', m.id)), s.executed)[1])
    monkeypatch.setattr(V, 'unconfined', lambda conn, mid: (
        s.log.append(('guarded', mid)), not s.guarded)[1])
    monkeypatch.setattr(optins, 'effective', lambda conn, account_id, project_id: (
        s.log.append(('opt', account_id, project_id)), [reviewer.RULES_OPT_IN] if s.ruled else [])[1])
    monkeypatch.setattr(resources, 'bound_homes', lambda conn, live: HOMES)
    monkeypatch.setattr(W, 'active_plan', lambda conn, mid: SimpleNamespace(
        entity=SimpleNamespace(id='P1')))
    monkeypatch.setattr(W, '_rows', lambda conn, cls, **eq: [])
    monkeypatch.setattr(reviewer, 'prompt', lambda conn, m, diff, homes, rules_lines=(), patch=None: (
        s.log.append(('prompt', diff, homes, rules_lines)), 'PROMPT')[1])
    monkeypatch.setattr(reviewer, 'rules', lambda conn, m, md, homes: ('RULES', md))
    monkeypatch.setattr(reviewer, 'resource_of', lambda conn, rd: s.resource)
    monkeypatch.setattr(reviewer, 'independent', lambda res, executed: ('IND', res))
    return s


def test_review_reads_its_flags(review):
    """worker.py:541-545: the review reads the root, the executions, the guard and the
    rules opt-in, in that order, for the mission's project."""
    review.w._review('M1')
    assert review.log[:4] == [('root', 'P1'), ('executed', 'M1'), ('guarded', 'M1'),
                              ('opt', None, 'P1')]


def test_review_diff_withheld_when_guarded(review):
    """worker.py:546-547: a guarded mission's diff is None and no numstat is read; an
    unguarded one reads it between its base and head."""
    review.guarded = True
    review.w._review('M1')
    assert ('prompt', None, HOMES, ('RULES', 'RULES')) in review.log
    assert not [e for e in review.log if e[0] == 'numstat']
    review.log.clear()
    review.guarded = False
    review.responses.append(OK)
    review.w._review('M1')
    assert ('numstat', 'R', 'B', 'H') in review.log


def test_review_rules_read_at_base_only(review):
    """worker.py:550-551: REVIEW.md is read at integration_base, never the head, and only
    when the project opted in."""
    review.responses.append(OK)
    review.w._review('M1')
    assert ('file', 'R', 'B', 'REVIEW.md') in review.log
    assert not [e for e in review.log if e[0] == 'file' and e[2] == 'H']


def test_review_rules_not_read_without_project_root(review):
    """worker.py:551: with no project root the rules are not read even when opted in; the
    rules section is then the empty rules of an unread file."""
    review.root = None
    review.responses.append(OK)
    review.w._review('M1')
    assert not [e for e in review.log if e[0] == 'file']
    assert ('prompt', 'NUM', HOMES, ('RULES', None)) in review.log


def test_review_guarded_prompt_says_withheld(review):
    """worker.py:556-558: a guarded mission's prompt ends with the 'withheld, not empty'
    line."""
    review.guarded = True
    review.responses.append(OK)
    review.w._review('M1')
    assert review.runs[0]['prompt'] == (
        'PROMPT\nChanges on the mission branch: withheld, not empty (the mission has '
        'isolated or unknown provenance).')


def test_review_ask_shape(review):
    """worker.py:561-565: the ask is a no-tools review of the mission, in a fresh call
    directory, routed away from the executions' accounts."""
    review.responses.append(OK)
    review.w._review('M1')
    first = review.runs[0]
    assert first['forbidden'] == {'accounts': ['acc']}
    assert {k: first[k] for k in ('purpose', 'source', 'workspace_id', 'project_id',
                                  'no_tools', 'schema', 'check')} == {
        'purpose': 'review', 'source': {'kind': 'mission', 'id': 'M1'}, 'workspace_id': 'W1',
        'project_id': 'P1', 'no_tools': True, 'schema': reviewer.SCHEMA,
        'check': reviewer.check}


def test_review_retries_without_forbidden_when_unavailable(review):
    """worker.py:566-568: an unavailable call is run again with no forbidden set, so the
    review runs even when no independent resource is free."""
    review.responses[:] = [SimpleNamespace(state='unavailable'), OK]
    assert review.w._review('M1') is True
    assert 'forbidden' in review.runs[0] and 'forbidden' not in review.runs[1]
    assert [e for e in review.log if e[0] == 'do']


def test_review_non_ok_records_nothing(review):
    """worker.py:569-570: any other non-ok call ends itself and the review records nothing;
    the call is not retried."""
    review.responses[:] = [SimpleNamespace(state='failed')]
    assert review.w._review('M1') is True
    assert len(review.runs) == 1 and not [e for e in review.log if e[0] == 'do']


def test_review_independence_and_found_lists(review):
    """worker.py:572-578: independence is judged on the reviewer's resource against the
    executions; found has one list per REVIEW_LISTS key, empty where the parser gave none,
    and the summary defaults to ''."""
    review.responses.append(OK)
    review.w._review('M1')
    do = [e for e in review.log if e[0] == 'do'][0][2]
    assert do['independent'] == ('IND', ('h2', 'acc2', 'mx'))
    assert set(do['found']) == set(entities.REVIEW_LISTS)
    assert do['found']['risks'] == ['r']
    assert all(v == [] for k, v in do['found'].items() if k != 'risks')
    assert do['summary'] == '' and do['verdict'] == 'accept'


def test_record_review_ends_call_then_records(monkeypatch):
    """worker.py:586-593: the call ends first with state ok and its attempts, account and
    usage (None when empty); then the review is recorded with the call's route decision."""
    log = []
    monkeypatch.setattr(C, 'end_call', lambda tx, **kw: log.append(('end', kw)))
    monkeypatch.setattr(V, 'record_review', lambda tx, **kw: log.append(('rec', kw)))
    called = SimpleNamespace(route_decision_id='RD', attempts=2, account_ref='ref', usage={})
    res = {'harness_id': 'h', 'account': 'a', 'model': 'm'}
    monkeypatch.setattr(W, 'active_plan', lambda conn, mid: SimpleNamespace(
        entity=SimpleNamespace(id='P1')))
    tx = SimpleNamespace(conn='CONN', where=lambda cls, **eq: ['review of P1'],
                         get=lambda cls, eid: SimpleNamespace(entity=MISSION))
    W._record_review(tx, actor='A', missions='MS', mission_id='M1', called=called,
                     verdict='accept', summary='s', independent=True, reviewer_resource=res,
                     found={'risks': []}, generation=('P1', 1, W._asked(MISSION)))
    assert [step for step, _ in log] == ['end', 'rec']
    assert log[0][1] == {'actor': 'A', 'route_decision_id': 'RD', 'usage': None,
                         'outcome': {'state': 'ok', 'attempts': 2, 'account_ref': 'ref'}}
    assert log[1][1] == {'actor': 'A', 'missions': 'MS', 'mission_id': 'M1', 'dropped': (),
                         'verdict': 'accept', 'reviewer': 'model', 'independent': True,
                         'route_decision_id': 'RD', 'reviewer_resource': res, 'summary': 's',
                         'risks': []}
