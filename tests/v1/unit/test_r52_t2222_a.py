"""T-2222: probes for findings F1-F5 of the Qwen review QWEN-REVIEW-T-2222-qwen.md.

Strict xfail probes name the defect they check. A fix flips its probe to a plain test;
a probe whose fix is held back stays xfail and is listed as an owner question.
Pins (no xfail) record what the code already guarantees.
"""

import re
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from archeus.core import ports
from archeus.core.application import commands, lifecycle, queries, work
from archeus.core.application import executions as X
from archeus.core.application import resources
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.policy.engine import PolicyEngine
from archeus.infra.db import Database, rows

# ── F1: a request that fails the token check must not move hook_seq ──

RIGHT_TOKEN, FOREIGN_TOKEN = 'hook_' + 'a' * 43, 'hook_' + 'b' * 43


class _UpdateLog:
    def __init__(self):
        self.updates = []

    def update(self, kind, id_, fields, actor=None):
        self.updates.append((kind, id_, fields))


@pytest.mark.xfail(strict=True, reason='F1: _hook_answer writes hook_seq for a foreign '
                   'token request (executions.py serve_hook, the token-failure branch)')
def test_r52_t2222_f1_foreign_token_request_does_not_move_hook_seq(monkeypatch):
    e = SimpleNamespace(id='E1', state='RUNNING', hook_seq=5, task_id='T1',
                        hook_token_hash=X.token_hash(RIGHT_TOKEN))
    tx = _UpdateLog()
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx_, kind, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X, '_event', lambda *a, **kw: None)
    monkeypatch.setattr(resources, 'cut_bound', lambda tx_, text, n: text)
    X.serve_hook(tx, actor=None, policy=None, execution_id='E1', seq=999,
                 request={'token': FOREIGN_TOKEN, 'tool': 'Read'}, canon=([], []),
                 cwd_ok=True, branch_ok=True, disarmed=False)
    assert all('hook_seq' not in fields for _k, _i, fields in tx.updates), tx.updates


@pytest.mark.xfail(strict=True, reason='F1: _hook_answer writes hook_seq for a request to an '
                   'execution that is not running (executions.py serve_hook, the state branch)')
def test_r52_t2222_f1_not_running_request_does_not_move_hook_seq(monkeypatch):
    e = SimpleNamespace(id='E1', state='ENDED_OK', hook_seq=5, task_id='T1',
                        hook_token_hash=X.token_hash(RIGHT_TOKEN))
    tx = _UpdateLog()
    monkeypatch.setattr(X.lifecycle, 'load', lambda tx_, kind, id_: SimpleNamespace(entity=e))
    monkeypatch.setattr(X, '_event', lambda *a, **kw: None)
    monkeypatch.setattr(resources, 'cut_bound', lambda tx_, text, n: text)
    X.serve_hook(tx, actor=None, policy=None, execution_id='E1', seq=999,
                 request={'token': RIGHT_TOKEN, 'tool': 'Read'}, canon=([], []),
                 cwd_ok=True, branch_ok=True, disarmed=False)
    assert all('hook_seq' not in fields for _k, _i, fields in tx.updates), tx.updates


# ── F2: the inspection row's identity fields are not declared frozen ──

def test_r52_t2222_f2_inspection_identity_fields_are_frozen():
    frozen = entities.RepositoryInspection.frozen_fields()
    assert {'repository_id', 'revision', 'extractor_version'} <= frozen


# ── F3: a PASSED verdict must not succeed a task whose criteria nobody checked ──

AUTO = {'text': 'the result passes its automatic check', 'check': 'automatic'}
ACCEPT = [{'text': 'it is done', 'check': 'automatic'}]


def task(key, *classes, **kw):
    return dict({'key': key, 'title': 'Task %s' % key, 'kind': 'code_change',
                 'action_classes': list(classes), 'acceptance': ACCEPT}, **kw)


class Rig:
    def __init__(self, db):
        reg = lambda kind, scopes: Ref(kind, db.writer.execute(  # noqa: E731
            commands.register_principal, {'kind': kind, 'scopes': scopes})['id'])
        self.db = db
        self.system = reg('system', ('system',))
        self.user = reg('user_device', ('observe', 'control', 'approve', 'admin'))
        self.policy = PolicyEngine()
        self.missions = commands.Missions(policy=self.policy)
        self.router = ports.FixedCandidateRouter('fake')
        self.work = work.Work(missions=self.missions, router=self.router)

    def do(self, command, who=None, **kw):
        return self.db.writer.execute(command, dict(kw, actor=who or self.system))

    def one(self, cls, **eq):
        with self.db.read() as r:
            got = [x.entity for x in rows.where(r, cls, **eq)]
        assert len(got) == 1, got
        return got[0]

    def m(self, mid):
        with self.db.read() as r:
            return rows.get(r, entities.Mission, mid).entity

    def task(self, mid, key='t1'):
        return self.one(entities.Task, mission_id=mid, key=key)

    def mission(self):
        mid = self.do(commands.create_mission, who=self.user, title='M', objective='o',
                      success_criteria=[AUTO])['id']
        for trig in ('start', 'understood'):
            self.do(self.missions.fire, mission_id=mid, trigger=trig, reason='test')
        self.do(self.missions.context_ready, mission_id=mid)
        return mid

    def propose(self, mid, *tasks_):
        return self.do(self.work.propose_plan, mission_id=mid,
                       context_package_id=self.m(mid).context_package_id,
                       plan={'summary': 'test plan', 'tasks': list(tasks_),
                             'success_criteria': [AUTO]})

    def verifying_task(self, mid, key='t1'):
        self.do(self.missions.fire, mission_id=mid, trigger='dispatch', reason='go')
        self.do(self.work.ready_tasks, mission_id=mid)
        out = self.do(self.work.dispatch_task, task_id=self.task(mid, key).id)
        self.do(self.work.record_spawn, execution_id=out['execution_id'], pid=4242,
                create_time=1.0)
        self.do(self.work.record_exit, execution_id=out['execution_id'], exit_reason='ok',
                exit_code=0)
        assert self.task(mid, key).state == 'VERIFYING', self.task(mid, key)


@pytest.fixture
def r(archeus_home):
    d = Database.open()
    yield Rig(d)
    d.close()


@pytest.mark.xfail(strict=True, reason='F3: record_task_verification succeeds the task on a '
                   'PASSED verdict without the uncovered-criteria check settle_task makes')
def test_r52_t2222_f3_passed_verdict_does_not_succeed_an_uncovered_task(r):
    mid = r.mission()
    r.propose(mid, task('t1'))
    r.verifying_task(mid)
    r.do(r.work.record_task_verification, task_id=r.task(mid).id, verdict='PASSED',
         verifier='code')
    assert r.task(mid).state != 'SUCCEEDED', 'acceptance criterion 0 was never checked'


# ── F4: archeus-authored message text is scrubbed when it is read ──

def test_r52_t2222_f4_messages_read_scrubs_archeus_text(monkeypatch):
    cid = ids.new_id('conversation')
    body = {'id': ids.new_id('message'), 'conversation_id': cid, 'author': 'archeus',
            'text': 'Routing: workdir /home/mab/work/app chosen', 'cards': [], 'links': []}
    row = SimpleNamespace(entity=SimpleNamespace(to_dict=lambda: dict(body)), version=1,
                          created_at='2026-11-18T00:00:00.000Z',
                          updated_at='2026-11-18T00:00:00.000Z')
    homes = SimpleNamespace(_key_rx=None, keys={}, patterns=[re.compile(r'/home/mab\S*')])
    monkeypatch.setattr(queries, '_conversation', lambda conn, c: c)
    monkeypatch.setattr(queries.rows, 'listed', lambda conn, cls, **eq: [row])
    monkeypatch.setattr(queries, '_homes', lambda conn, given: homes)
    got = queries.messages(None, cid)
    assert '/home/mab' not in got[0]['text']


# ── F5: accounts_tick reads the executions table once per tick, not per account ──

NOW = 1_800_000_000.0


def _iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat()


class _CountingTx:
    def __init__(self, accounts, executions=()):
        self.accounts = [SimpleNamespace(entity=a, updated_at=_iso(since))
                         for a, since in accounts]
        self.executions = [SimpleNamespace(entity=e) for e in executions]
        self.scans = []

    def where(self, cls, **eq):
        self.scans.append(cls)
        if cls is entities.Account:
            return list(self.accounts)
        return list(self.executions)


def _account(aid, health, **kw):
    return SimpleNamespace(id=aid, health=health, limited_until=None, **kw)


def test_r52_t2222_f5_accounts_tick_scans_executions_once_per_tick():
    tx = _CountingTx([(_account('A1', 'AVAILABLE'), NOW - 10),
                      (_account('A2', 'AVAILABLE'), NOW - 10),
                      (_account('A3', 'AVAILABLE'), NOW - 10)])
    X.accounts_tick(tx, actor='a', now=NOW)
    assert tx.scans.count(entities.Execution) <= 1, tx.scans


def test_r52_t2222_f5_breaker_reason_names_the_trigger(monkeypatch):
    since = NOW - X.BEAT_S - 10
    ok = SimpleNamespace(account_id='A1', state='ENDED_OK', failure=None,
                         ended_at=_iso(since + 5))
    tx = _CountingTx([(_account('A1', 'DEGRADED'), since)], executions=[ok])
    reasons = []
    monkeypatch.setattr(X.lifecycle, 'fire',
                        lambda tx_, cls, id_, trig, actor, reason, **kw: reasons.append(
                            (trig, reason)))
    X.accounts_tick(tx, actor='a', now=NOW)
    assert reasons and reasons[0][0] == 'probe_ok'
    assert 'resource' not in reasons[0][1], reasons
