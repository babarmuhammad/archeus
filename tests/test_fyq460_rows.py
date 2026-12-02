"""fyq460: the approval expiry lookup and the policy match of a restrictive rule.

- next_expiry must skip settled approvals in the table read, as expire_due does,
  so one undecodable settled row cannot break the next expiry time.
- a restrictive rule whose match keys are all unanswerable by an action must not
  match that action (a DENY on min_cost_band denied every exec action).
"""

from datetime import datetime, timedelta, timezone

from archeus.core.application import authorization
from archeus.core.domain import entities, ids
from archeus.core.domain.actions import Action
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.policy import rules as R
from archeus.infra.db import Database, rows


def _stamp(offset_s):
    t = datetime.now(timezone.utc) + timedelta(seconds=offset_s)
    return t.isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def test_next_expiry_skips_an_undecodable_settled_approval(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    db = Database.open()
    try:
        actor = Ref('system', ids.new_id('principal'))
        mid, pid = ids.new_id('mission'), ids.new_id('plan')

        def seed(tx, *, actor):
            tx.insert(entities.Mission(id=mid, workspace_id=ids.GLOBAL_WORKSPACE, title='M',
                                       objective='o', state='EXECUTING'), actor=actor)
            tx.insert(entities.Plan(id=pid, mission_id=mid, plan_version=1, summary='s',
                                    state='APPROVED'), actor=actor)
            tx.append(new_event('mission.created', Ref('mission', mid), actor,
                                payload={}, workspace=ids.GLOBAL_WORKSPACE))
        db.writer.execute(seed, {'actor': actor})

        def approval(n, state, offset):
            a = entities.Approval(id=ids.new_id('approval'), kind='action',
                                  subject=Ref('plan', pid), action_hash='%064x' % n,
                                  requested_by=ids.new_id('principal'), mission_id=mid,
                                  plan_id=pid, state=state, expires_at=_stamp(offset))

            def put(tx, *, actor):
                tx.insert(a, actor=actor)
                tx.append(new_event('approval.requested', Ref('approval', a.id), actor,
                                    payload={}, workspace=ids.GLOBAL_WORKSPACE))
            db.writer.execute(put, {'actor': actor})
            return a

        settled = approval(1, 'EXPIRED', -7200)
        due = approval(2, 'PENDING', 3600)
        real = rows.decode

        def corrupt_settled(cls, record):
            if cls is entities.Approval and record['id'] == settled.id:
                raise ValueError('corrupt settled row')
            return real(cls, record)
        monkeypatch.setattr(rows, 'decode', corrupt_settled)
        with db.read() as conn:
            assert authorization.next_expiry(conn) == due.expires_at
    finally:
        db.close()


def _act(cls, **kw):
    return Action(action_class=cls, target='task:t1', **kw)


def _rule(**kw):
    kw.setdefault('id', 'r')
    kw.setdefault('scope_level', 'USER')
    kw.setdefault('action_class', 'exec')
    return R.rule(**kw)


def test_a_restrictive_rule_with_only_an_unanswerable_key_matches_nothing():
    """min_cost_band is no action's attribute (actions.py MATCH_KEYS): a DENY or ASK
    keyed on it must not catch every exec action."""
    for decision in ('DENY', 'ASK'):
        rule = _rule(decision=decision, match={'min_cost_band': 'high'})
        assert R.matches(rule, _act('exec')) is False
        assert R.matches(rule, _act('exec', argv=['make'])) is False
    assert R.matches(_rule(decision='DENY', match={'nonsense': 'x'}), _act('exec')) is False


def test_a_restrictive_rule_with_an_answerable_key_still_matches_when_the_action_says_nothing():
    """D3 kept: a path rule still reads an action without paths as a match."""
    deny = _rule(decision='DENY', match={'path_glob': '**'})
    assert R.matches(deny, _act('exec')) is True
