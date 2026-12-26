"""fyq1691 (Q430): an ALLOW rule nobody has used for 30 days is named, and the person retires
all the named ones in one action. Rules never retire by themselves."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from archeus.api import routes
from archeus.cli._api import endpoints
from archeus.core.application import queries
from archeus.core.domain import ids
from v1.conftest import archeus_home  # noqa: F401  (the fixtures of the V1 rig)
from v1.integration.conftest import db  # noqa: F401
from v1.integration.test_policy import Rig, task


@pytest.fixture
def x(db):  # noqa: F811
    return Rig(db)


def _ago(days):
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(
        timespec='milliseconds').replace('+00:00', 'Z')


def _backdate(x, table, row_id, days):
    def move(tx, actor):
        tx.execute('UPDATE %s SET created_at = ? WHERE id = ?' % table, (_ago(days), row_id))
    x.do(move)


def _old_rule(x, cls='write_repo', decision='ALLOW', days=100, **kw):
    rid = x.rule('USER', cls, decision, **kw)['id']
    _backdate(x, 'policy_rules', rid, days)
    return rid


def _use(x, *classes):
    x.propose(x.mission(), task('t1', *(classes or ('write_repo',))))


def _rules(x):
    with x.db.read() as r:
        return {p['id']: p for p in queries.policies(r)['rules']}


def _retire(x, *rids, **kw):
    return x.do(x.authz.retire_unused_rules, who=kw.pop('who', x.user),
                rule_ids=list(rids), **kw)


def test_a_rule_that_decided_an_item_is_used(x):
    rid = _old_rule(x)
    _use(x)
    got = _rules(x)[rid]
    assert got['unused'] is False and got['last_used_at'] > _ago(1)


def test_a_rule_that_matched_but_was_covered_is_used_too(x):
    first, second = _old_rule(x), _old_rule(x)
    _use(x)
    with x.db.read() as r:
        (body,) = [row[0] for row in r.execute('SELECT body FROM policy_decisions')]
    deciders = {i['deciding_rule'] for i in json.loads(body)['items']}
    assert len(deciders & {first, second}) == 1         # one of the two only matched
    got = _rules(x)
    assert [got[first]['unused'], got[second]['unused']] == [False, False]
    assert _retire(x, first, second)['retired'] == []


def test_a_recorded_decision_without_matched_rules_still_counts_its_decider(x):
    rid = _old_rule(x)
    _use(x)

    def strip(tx, actor):
        (body,) = [row[0] for row in tx.conn.execute('SELECT body FROM policy_decisions')]
        tx.execute('UPDATE policy_decisions SET body = ?',
                   (json.dumps(dict(json.loads(body), matched_rules=[]), sort_keys=True),))
    x.do(strip)
    assert _rules(x)[rid]['unused'] is False


def test_an_old_rule_nobody_used_is_unused_and_says_never(x):
    rid = _old_rule(x)
    got = _rules(x)[rid]
    assert (got['unused'], got['last_used_at']) == (True, None)


def test_a_new_rule_counts_from_its_creation(x):
    rid = x.rule('USER', 'write_repo', 'ALLOW')['id']
    assert _rules(x)[rid]['unused'] is False
    _backdate(x, 'policy_rules', rid, 29)
    assert _rules(x)[rid]['unused'] is False
    _backdate(x, 'policy_rules', rid, 31)
    assert _rules(x)[rid]['unused'] is True


def test_a_use_older_than_30_days_is_dated_and_unused(x):
    rid = _old_rule(x)
    _use(x)
    with x.db.read() as r:
        (did,) = [row[0] for row in r.execute('SELECT id FROM policy_decisions')]
    _backdate(x, 'policy_decisions', did, 31)
    got = _rules(x)[rid]
    assert got['unused'] is True and _ago(32) < got['last_used_at'] < _ago(30)


def test_a_simulation_is_not_a_use(x):
    rid = _old_rule(x)
    with x.db.read() as r:
        out = x.authz.simulate(r, now=_ago(0), action={'class': 'write_repo', 'target': 'a.txt'})
    assert (out['deciding_rule'], out['decision']) == (rid, 'ALLOW')
    assert _rules(x)[rid]['unused'] is True


def test_only_a_live_allow_rule_carries_the_two_fields(x):
    retired = _old_rule(x)
    x.do(x.authz.retire_rule, who=x.user, rule_id=retired)
    deny = _old_rule(x, 'web', 'DENY')
    ask = _old_rule(x, 'read', 'ASK')
    for rid in (retired, deny, ask):
        assert 'unused' not in _rules(x)[rid] and 'last_used_at' not in _rules(x)[rid]


def test_retiring_takes_the_unused_ones_and_says_why_it_skipped_the_rest(x):
    dead = _old_rule(x, 'read')
    used = _old_rule(x, 'write_repo')
    deny = _old_rule(x, 'web', 'DENY')
    gone = _old_rule(x, 'git_commit')
    x.do(x.authz.retire_rule, who=x.user, rule_id=gone)
    shown = [r for r, p in _rules(x).items() if p.get('unused')]
    assert sorted(shown) == sorted([dead, used])
    _use(x)                                    # used between the read and the retire
    missing = ids.new_id('policy_rule')
    before = len(x.events('policy_rule.retired'))
    out = _retire(x, dead, used, deny, gone, missing, dead)
    assert out['retired'] == [dead]
    assert out['skipped'] == [{'id': used, 'why': 'used_recently'},
                              {'id': deny, 'why': 'not_an_allow_rule'},
                              {'id': gone, 'why': 'already_retired'},
                              {'id': missing, 'why': 'not_found'}]
    after = _rules(x)
    assert after[dead]['retired_at'] and not after[used]['retired_at']
    assert after[deny]['retired_at'] is None
    assert len(x.events('policy_rule.retired')) == before + 1


def test_a_client_without_admin_retires_nothing(x):
    rid = _old_rule(x)
    with pytest.raises(PermissionError):
        _retire(x, rid, who=x.control)
    assert _rules(x)[rid]['retired_at'] is None


def test_the_route_is_guarded_like_the_single_retire():
    by_path = {(r.method, r.path): r for r in routes.ROUTES}
    one = ('POST', '/v1/policies/rules/{id}/retire')
    many = ('POST', '/v1/policies/rules/retire-unused')
    assert (by_path[many].scope, by_path[many].idempotent) == (
        by_path[one].scope, by_path[one].idempotent)
    assert (many in routes.PRIVILEGED) and (one in routes.PRIVILEGED)


def test_over_http_the_answer_is_replayed_for_the_same_key(archeus_home):  # noqa: F811
    from v1.judge.http import TempCore
    tc = TempCore(archeus_home).start()
    try:
        rid = tc.http('POST', '/v1/policies/rules', body={
            'scope_level': 'USER', 'action_class': 'read', 'decision': 'ALLOW',
            'idempotency_key': 'k-create'}).json()['id']
        (rule,) = tc.http('GET', '/v1/policies').json()['rules']
        assert (rule['last_used_at'], rule['unused']) == (None, False)
        body = {'rule_ids': [rid], 'idempotency_key': 'k-retire'}
        first = tc.http('POST', endpoints.retire_unused_rules(), body=body)
        assert first.status == 200, first.json()
        assert first.json() == {'retired': [], 'skipped': [{'id': rid, 'why': 'used_recently'}]}
        assert tc.http('POST', endpoints.retire_unused_rules(), body=body).json() == first.json()
    finally:
        tc.stop()


# ── the TUI says it, and says nothing when there is none ──

def _screen(rules):
    from v1.unit.test_gaps_cli_tui_screens import POLICIES, SC, all_acts, make_app, render, said
    app, core = make_app({endpoints.get_policies(): dict(POLICIES, rules=rules)})
    doc = render(app, SC.autonomy)
    return said(doc), all_acts(doc), core


def _row(rid, **kw):
    return dict({'id': rid, 'scope_level': 'USER', 'action_class': 'read', 'decision': 'ALLOW',
                 'locked': False, 'retired_at': None, 'unused': True, 'last_used_at': None}, **kw)


def test_tui_names_the_unused_rules_and_retires_those_shown():
    text, acts, core = _screen([_row('r1'), _row('r2', last_used_at='2026-09-01T10:00:00.000Z'),
                                _row('r3', unused=False)])
    assert 'Not used for 30 days · 2' in text
    assert 'last used: never' in text and 'last used: 2026-09-01' in text
    (act,) = [a for a in acts if a['label'] == 'Retire all 2']
    assert act['scope'] == 'admin' and act['confirm']
    act['run']('key-1', {})
    assert core.posts[-1] == (endpoints.retire_unused_rules(),
                              {'rule_ids': ['r1', 'r2'], 'idempotency_key': 'key-1'})


def test_tui_says_nothing_when_no_rule_is_unused():
    text, acts, _ = _screen([_row('r3', unused=False)])
    assert 'Not used for 30 days' not in text
    assert not [a for a in acts if a['label'].startswith('Retire all')]
