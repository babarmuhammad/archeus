"""T-151 G3 (owner answer A-T151-Q1, Q6): a chat forbid asks with a card when it
blocks work (a live execution of the mission uses the account, or no eligible
account is left for the mission); otherwise it applies at once and the reply
says so. A brain-proposed narrowing always asks. On the real database, through
the writer; a scripted brain."""

from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref

from v1.integration.test_directives import _mission, _prefs, _rig, _say
from v1.integration.test_intent import make  # noqa: F401 (fixture)


def _running(rg, mid, account, state='RUNNING'):
    tid, pid, eid = ids.new_id('task'), ids.new_id('plan'), ids.new_id('execution')

    def run(tx, actor):
        tx.insert(entities.Plan(id=pid, mission_id=mid, state='APPROVED'), actor=actor)
        tx.insert(entities.Task(id=tid, plan_id=pid, mission_id=mid, key='t1', title='T',
                                kind='code_change', state='RUNNING'), actor=actor)
        tx.insert(entities.Execution(id=eid, task_id=tid, mission_id=mid, plan_id=pid,
                                     attempt=1, harness_id='claude_code', account_id=account,
                                     state=state), actor=actor)
        tx.append(new_event('mission.updated', Ref('mission', mid), actor, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    rg.db.writer.execute(run, {'actor': rg.system})
    return eid


def _card_of(reply, type_='change'):
    (card,) = [c for c in reply['cards'] if c['type'] == type_]
    return card


def test_a_forbid_that_blocks_a_live_execution_asks_with_a_card(make):  # noqa: F811
    rg, acc = _rig(make)
    mid = _mission(rg)
    _running(rg, mid, acc['A'])
    reply, it = _say(rg, "don't use A for M", conversation=mid)
    assert it.resolution == 'answered'
    assert 'forbidden_accounts' not in _prefs(rg, mid)                 # nothing written
    card = _card_of(reply)
    assert (card['scope'], card['ref']) == ('mission', {'kind': 'mission', 'id': mid})
    assert card['command']['name'] == 'setMissionResources'
    assert card['command']['body']['forbidden_accounts'] == [acc['A']]
    assert 'Confirm it on the card' in reply['text']


def test_a_forbid_that_leaves_no_eligible_account_asks_with_a_card(make):  # noqa: F811
    rg, acc = _rig(make)
    mid = _mission(rg)
    reply, it = _say(rg, "don't use A for M", conversation=mid)
    assert it.resolution == 'mission_updated'                          # B is still eligible
    reply, it = _say(rg, "don't use B for M", conversation=mid)
    assert it.resolution == 'answered'                                 # Shared is explicit_only
    assert 'forbidden_accounts' in _prefs(rg, mid)
    assert _prefs(rg, mid)['forbidden_accounts'] == [acc['A']]
    assert _card_of(reply)['command']['body']['forbidden_accounts'] == [acc['A'], acc['B']]


def test_a_forbid_on_an_idle_mission_applies_and_says_so(make):  # noqa: F811
    rg, acc = _rig(make)
    mid = _mission(rg)
    reply, it = _say(rg, "don't use A for M", conversation=mid)
    assert (it.resolution, _prefs(rg, mid)['forbidden_accounts']) == ('mission_updated',
                                                                      [acc['A']])
    assert 'no longer using account "A"' in reply['text']
    assert 'Applied at once' in reply['text']
    assert [c['type'] for c in reply['cards']] == ['mission']


def test_the_card_body_keeps_the_other_lists(make):  # noqa: F811
    rg, acc = _rig(make)
    mid = _mission(rg)
    _say(rg, 'use B for M', conversation=mid)
    _running(rg, mid, acc['A'])
    reply, _ = _say(rg, "don't use A for M", conversation=mid)
    body = _card_of(reply)['command']['body']
    assert body['preferred_accounts'] == [acc['B']]                    # kept, not dropped
    assert body['forbidden_accounts'] == [acc['A']]
    assert _card_of(reply)['based_on'] == _prefs(rg, mid)['since']


def test_a_brain_narrowing_always_asks(make):  # noqa: F811
    rg, acc = _rig(make, ('Ship it, but not on account A', {
        'kind': 'new_work', 'title': 'Ship it', 'objective': 'Ship.',
        'resource_directive': {'scope': 'mission', 'forbid': {'accounts': ['A']}}}))
    reply, it = rg.say('Ship it, but not on account A')
    (m,) = rg.all(entities.Mission)
    assert 'forbidden_accounts' not in (m.resource_preferences or {})  # idle, still asks
    assert _card_of(reply)['command']['body']['forbidden_accounts'] == [acc['A']]
    assert it.resolution == 'mission_created'
