"""T-1758: uncovered branches of `archeus/core/application/queries.py` (round 29, slice a).

Probes, highest risk first:
1. queries.py:353-367  `_thread`: a mission's thread holds its own conversation and the primary
   messages linked to it, never a primary message linked only to another mission; a link with
   no ref does not crash.
2. queries.py:58-65    `get_mission`: `pending_approval_id` is the last PENDING approval of this
   mission only; another mission's pending approval and decided ones never answer.
3. queries.py:492-498  `list_approvals`: the mission and state filters combine and stay within
   the mission.
4. queries.py:464-472  `approval_view`: a decided approval is never eligible and carries no reason.
5. queries.py:467-471  `approval_view`: a pending approval reports the checker's (why, detail)
   and gets the caller's `now`, not a fresh clock.
6. queries.py:447-454  `mission_plan`: versions sort by the number of `plan_version`, so the
   plan in force is version 10, not the last one read as text ("9" > "10").
7. queries.py:512-518  `list_policy_decisions`: the mission and stage filters combine; a stage
   outside the four is refused.
8. queries.py:142-156  `credential`: a revoked token is returned with its `revoked_at`, so the
   caller can judge it; `credential` never answers a revoked token as already judged live.
9. queries.py:433-440  `get_plan`: `eligible_why` precedence is not-in-force, then digest, then
   currency; a plan that is in force with an intact digest is eligible.
10. queries.py:370-374 `reply_to`: only Archeus's own message answers, never the user's reply to it.

Fakes follow tests/v1/unit/test_gaps_core_application_queries.py: entity reads are faked on
`queries.rows` (`rows.get` / `rows.where`), and the raw `tokens` reads on a connection double
that honours only the SQL clauses the query spells. No database, process or OS read.
"""

from types import SimpleNamespace

import pytest

from archeus.core.application import authorization, queries
from archeus.core.domain import entities, ids
from archeus.core.homes import Homes

HOME = 'C:/T1758/Work-Claude'
KEY = 'h:' + HOME.lower()
AT = '2026-10-30T09:00:00.000Z'
MID = ids.new_id('mission')
OTHER_MID = ids.new_id('mission')
PLN = ids.new_id('plan')
OTHER_PLN = ids.new_id('plan')
OWN_CNV = ids.new_id('conversation')
PRIMARY_CNV = ids.new_id('conversation')
PRN = ids.new_id('principal')
DVC = ids.new_id('device')
SHA = 'a' * 64
PIN_NOW = '2026-10-30T10:00:00.000Z'


@pytest.fixture
def homes():
    return Homes([HOME], [('h', KEY, HOME)], shorts=lambda _: None, path_flavour='windows')


class Ent(SimpleNamespace):
    def to_dict(self):
        return dict(vars(self))


def row(id_, at=AT, **fields):
    return SimpleNamespace(entity=Ent(id=id_, **fields), version=1, created_at=at,
                           updated_at=at, created_by=PRN, updated_by=PRN)


class FakeRows:
    """`rows.get` / `rows.where` over in-memory rows, filtering on every eq key the way the
    real `where` does."""

    def __init__(self, **tables):
        self.tables = {getattr(entities, k): list(v) for k, v in tables.items()}

    def get(self, conn, cls, entity_id):
        return next((r for r in self.tables.get(cls, ()) if r.entity.id == entity_id), None)

    def where(self, conn, cls, **eq):
        return [r for r in self.tables.get(cls, ())
                if all(getattr(r.entity, k, object()) == v for k, v in eq.items())]

    def install(self, monkeypatch):
        monkeypatch.setattr(queries.rows, 'get', self.get)
        monkeypatch.setattr(queries.rows, 'where', self.where)
        monkeypatch.setattr(queries.rows, 'listed', self.where)
        return self


class Cursor:
    def __init__(self, got):
        self.got = got

    def fetchone(self):
        return self.got[0] if self.got else None


class Tokens:
    """The raw `tokens` reads. A clause filters only when the SQL spells it."""

    def __init__(self, *tokens):
        self.tokens = [dict(t) for t in tokens]

    def execute(self, sql, params=()):
        params = tuple(params)
        got = []
        for t in self.tokens:
            if 'token_hash = ?' in sql and t['token_hash'] != params[0]:
                continue
            if "kind = 'device'" in sql and t['kind'] != 'device':
                continue
            if 'principal_id = ?' in sql and t['principal_id'] != params[0]:
                continue
            if 'revoked_at IS NULL' in sql and t['revoked_at'] is not None:
                continue
            got.append(t)
        return Cursor(got)


def _pending_ineligibility_patch(monkeypatch, answer, seen=None):
    def ineligible(conn, a, *, now, approve=True):
        if seen is not None:
            seen.append(now)
        return answer
    monkeypatch.setattr(authorization, 'ineligible', ineligible)


# 1. the mission thread holds only its own conversation and the primary messages linked to it

def test_a_mission_thread_holds_its_own_and_its_linked_messages_and_nothing_of_another(
        monkeypatch):
    def msg(id_, at, conversation_id, links=None):
        return row(id_, at=at, conversation_id=conversation_id, author='user', text=id_,
                   links=links)
    FakeRows(
        Mission=[row(MID, state='RUNNING')],
        Conversation=[row(OWN_CNV, kind='mission', mission_id=MID),
                      row(PRIMARY_CNV, kind='primary', mission_id=None)],
        Message=[
            msg('own_1', '2026-10-30T09:00:01.000Z', OWN_CNV),
            msg('linked', '2026-10-30T09:00:02.000Z', PRIMARY_CNV,
                [{'ref': {'kind': 'mission', 'id': MID}}]),
            msg('other', '2026-10-30T09:00:03.000Z', PRIMARY_CNV,
                [{'ref': {'kind': 'mission', 'id': OTHER_MID}}]),
            msg('no_ref', '2026-10-30T09:00:04.000Z', PRIMARY_CNV, [{'ref': None}]),
            msg('plain', '2026-10-30T09:00:05.000Z', PRIMARY_CNV, None),
            msg('own_2', '2026-10-30T09:00:06.000Z', OWN_CNV),
        ]).install(monkeypatch)
    got = queries.messages(None, MID)
    assert [m['id'] for m in got] == ['own_1', 'linked', 'own_2']


# 2. the pending approval shown on a mission is that mission's own, the last one still pending

def test_get_mission_names_only_its_own_last_pending_approval(homes, monkeypatch):
    monkeypatch.setattr(queries, 'active_plan', lambda conn, mission_id: None)
    db = FakeRows(Mission=[row(MID, state='WAITING', context_package_id=None)],
                  Approval=[row('apr_1', mission_id=MID, state='PENDING'),
                            row('apr_other', mission_id=OTHER_MID, state='PENDING'),
                            row('apr_done', mission_id=MID, state='APPROVED'),
                            row('apr_2', mission_id=MID, state='PENDING')]).install(monkeypatch)
    got = queries.get_mission(None, MID, homes=homes)
    assert got['pending_approval_id'] == 'apr_2'
    assert got['integration_branch'] == 'archeus/%s' % MID

    db.tables[entities.Approval] = [row('apr_other', mission_id=OTHER_MID, state='PENDING'),
                                    row('apr_done', mission_id=MID, state='APPROVED')]
    got = queries.get_mission(None, MID, homes=homes)
    assert (got['pending_approval_id'], got['plan_id'], got['plan_version'],
            got['context_package']) == (None, None, None, None)


# 3. the approval list narrows by mission and by state together, and only within the mission

def test_list_approvals_combines_the_mission_and_state_filters(homes, monkeypatch):
    _pending_ineligibility_patch(monkeypatch, None)
    FakeRows(Approval=[row('apr_1', mission_id=MID, state='PENDING'),
                       row('apr_other', mission_id=OTHER_MID, state='PENDING'),
                       row('apr_done', mission_id=MID, state='APPROVED')]).install(monkeypatch)
    ids_of = lambda got: [a['id'] for a in got]
    assert ids_of(queries.list_approvals(None, mission_id=MID, now=PIN_NOW, homes=homes)) == [
        'apr_1', 'apr_done']
    assert ids_of(queries.list_approvals(None, state='PENDING', mission_id=MID, now=PIN_NOW,
                                         homes=homes)) == ['apr_1']
    assert ids_of(queries.list_approvals(None, state='PENDING', now=PIN_NOW, homes=homes)) == [
        'apr_1', 'apr_other']


# 4 and 5. the eligibility of an approval: decided ones never, pending ones by the checker

def test_a_decided_approval_is_never_eligible_and_consults_no_checker(homes, monkeypatch):
    def must_not_run(conn, a, *, now, approve=True):
        raise AssertionError('a decided approval was checked')
    monkeypatch.setattr(authorization, 'ineligible', must_not_run)
    FakeRows(Approval=[row('apr_done', mission_id=MID, state='APPROVED',
                           expires_at='2099-01-01T00:00:00.000Z')]).install(monkeypatch)
    got = queries.get_approval(None, 'apr_done', PIN_NOW, homes=homes)
    assert (got['eligible'], got['eligible_why'], got['eligible_detail']) == (False, None, None)


def test_a_pending_approval_carries_the_checkers_reason_and_the_callers_clock(
        homes, monkeypatch):
    seen = []
    FakeRows(Approval=[row('apr_1', mission_id=MID, state='PENDING'),
                       row('apr_2', mission_id=MID, state='PENDING')]).install(monkeypatch)
    _pending_ineligibility_patch(monkeypatch, ('expired', 'expired at 2026-10-29'), seen)
    blocked = queries.get_approval(None, 'apr_1', PIN_NOW, homes=homes)
    assert (blocked['eligible'], blocked['eligible_why'], blocked['eligible_detail']) == (
        False, 'expired', 'expired at 2026-10-29')
    assert seen and set(seen) == {PIN_NOW}

    _pending_ineligibility_patch(monkeypatch, None)
    open_ = queries.get_approval(None, 'apr_2', PIN_NOW, homes=homes)
    assert (open_['eligible'], open_['eligible_why'], open_['eligible_detail']) == (
        True, None, None)


# 6. mission_plan: versions are ordered as numbers, and the plan in force is the highest

def test_mission_plan_orders_versions_as_numbers_and_shows_the_highest(monkeypatch):
    monkeypatch.setattr(authorization, 'intact', lambda conn, plan: True)
    p9, p10, p2 = (ids.new_id('plan') for _ in range(3))

    def plan(id_, n):
        return row(id_, mission_id=MID, plan_version=n, state='SUPERSEDED',
                   context_package_id=None, supersedes_plan_id=None, digest='d' * 8)
    FakeRows(Mission=[row(MID, state='RUNNING')],
             Plan=[plan(p9, 9), plan(p10, 10), plan(p2, 2)]).install(monkeypatch)
    got = queries.mission_plan(None, MID)
    assert got['plan']['id'] == p10
    assert [v['plan_version'] for v in got['versions']] == [2, 9, 10]
    assert got['plan']['eligible_why'] == 'not in force'

    FakeRows(Mission=[row(MID, state='RUNNING')]).install(monkeypatch)
    assert queries.mission_plan(None, MID) == {'mission_id': MID, 'plan': None, 'versions': []}


# 7. policy decisions: the mission and stage filters combine, and a stage outside the four is refused

def test_list_policy_decisions_combines_mission_and_stage_and_refuses_an_unknown_stage(
        homes, monkeypatch):
    FakeRows(PolicyDecision=[
        row('pd_1', mission_id=MID, stage='plan', decision='ALLOW', matched_rules=[]),
        row('pd_2', mission_id=MID, stage='action', decision='ASK', matched_rules=[]),
        row('pd_other', mission_id=OTHER_MID, stage='plan', decision='ALLOW',
            matched_rules=[])]).install(monkeypatch)
    ids_of = lambda got: [d['id'] for d in got]
    assert ids_of(queries.list_policy_decisions(None, mission_id=MID, stage='plan',
                                                homes=homes)) == ['pd_1']
    assert ids_of(queries.list_policy_decisions(None, mission_id=MID, homes=homes)) == [
        'pd_1', 'pd_2']
    assert ids_of(queries.list_policy_decisions(None, stage='plan', homes=homes)) == [
        'pd_1', 'pd_other']
    with pytest.raises(ValueError):
        queries.list_policy_decisions(None, mission_id=MID, stage='approve', homes=homes)


# 8. a revoked token is answered with its revocation, so the caller can judge it

def test_credential_answers_a_revoked_token_with_its_revocation_for_the_caller_to_judge(
        monkeypatch):
    revoked = '2026-02-01T00:00:00.000Z'
    conn = Tokens({'token_hash': SHA, 'principal_id': PRN, 'kind': 'device',
                   'scopes': '["observe","write"]', 'expires_at': '2099-01-01T00:00:00.000Z',
                   'revoked_at': revoked, 'created_at': AT, 'device_id': DVC})
    FakeRows(Device=[row(DVC, principal_id=PRN, state='ACTIVE', origin='paired')]
             ).install(monkeypatch)
    got = queries.credential(conn, SHA)
    assert got['revoked_at'] == revoked
    assert got['device_id'] == DVC and got['scopes'] == ('observe', 'write')
    assert got['expires_at'] == '2099-01-01T00:00:00.000Z'


# 9. get_plan: the reason a plan cannot be authorised is checked in order

def test_get_plan_gives_the_first_reason_it_cannot_be_authorised_in_order(monkeypatch):
    plan = row(PLN, mission_id=MID, plan_version=1, state='PROPOSED',
               context_package_id=None, supersedes_plan_id=None, digest='d' * 8)
    FakeRows(Plan=[plan]).install(monkeypatch)
    intact = {'value': False}
    monkeypatch.setattr(authorization, 'intact', lambda conn, p: intact['value'])
    in_force = {'id': OTHER_PLN}
    monkeypatch.setattr(queries, 'active_plan',
                        lambda conn, mission_id: SimpleNamespace(
                            entity=SimpleNamespace(id=in_force['id'])))

    got = queries.get_plan(None, PLN)
    assert (got['in_force'], got['eligible'], got['eligible_why']) == (
        False, False, 'not in force')

    in_force['id'] = PLN
    got = queries.get_plan(None, PLN)
    assert (got['in_force'], got['eligible'], got['eligible_why']) == (
        True, False, 'its content does not match its digest')

    intact['value'] = True
    got = queries.get_plan(None, PLN)
    assert (got['eligible'], got['eligible_why']) == (True, None)


# 10. the reply to a message is Archeus's own, never the user's

def test_reply_to_answers_only_archeus_and_never_the_users_own_reply(monkeypatch):
    FakeRows(Message=[row('msg_user', conversation_id=PRIMARY_CNV, author='user',
                          in_reply_to='msg_q')]).install(monkeypatch)
    assert queries.reply_to(None, 'msg_q') is None
    FakeRows(Message=[row('msg_user', conversation_id=PRIMARY_CNV, author='user',
                          in_reply_to='msg_q'),
                      row('msg_ans', conversation_id=PRIMARY_CNV, author='archeus',
                          in_reply_to='msg_q')]).install(monkeypatch)
    assert queries.reply_to(None, 'msg_q')['id'] == 'msg_ans'
