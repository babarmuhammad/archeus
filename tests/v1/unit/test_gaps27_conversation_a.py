"""T-1766 gap probes for archeus/core/application/conversation.py (branches the
existing conversation tests do not reach; checked by grep of tests/v1 for each
reply sentence and seam before writing).

- idea with no title is named by its words: conversation.py:534-545
- approval card names the approval's presented scope, else its kind: conversation.py:116-123
- standing directive refuses harness rules and account preferences in words: conversation.py:768-780
- task-scoped directive says it applies to the whole mission: conversation.py:819-820
- ambiguous forbid of an account also offers a standing change: conversation.py:839-843
- mission directive in the primary conversation asks which mission: conversation.py:423-426
- proceed after the mission ended does nothing and says so: conversation.py:595-598
- an answer joins its claims and links each ref once: conversation.py:433-437

A real sqlite Database under the test's ARCHEUS_HOME, commands through
db.writer.execute, scripted readings handed to apply_intent. No model, no
process, no network, no sleep; every id comes from ids.new_id.
"""

import hashlib

import pytest

from archeus.core import ports
from archeus.core.application import commands, conversation as X, resources
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

WS = ids.GLOBAL_WORKSPACE
MS = commands.Missions(policy=ports.AllowAllPolicy())


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def rig(db):
    def reg(kind, scopes):
        return db.writer.execute(commands.register_principal,
                                 {'kind': kind, 'scopes': scopes})['id']
    return _Rig(db, Ref('user_device', reg('user_device', ['observe', 'control', 'admin'])),
                Ref('system', reg('system', ['system'])))


class _Rig:
    def __init__(self, db, user, system):
        self.db, self.user, self.system = db, user, system
        self.conv = X.Conversations(missions=MS)

    def run(self, command, **kw):
        return self.db.writer.execute(command, dict(kw, actor=self.user))

    def read(self, fn, *args):
        with self.db.read() as c:
            return fn(c, *args)

    def all(self, cls, **eq):
        return self.read(lambda c: [r.entity for r in rows.where(c, cls, **eq)])


def _noted(tx, actor, kind, entity_id):
    tx.append(new_event('checkpoint.created', Ref('checkpoint', ids.new_id('checkpoint')),
                        actor, payload={'why': 'fixture row %s/%s' % (kind, entity_id)},
                        workspace=WS))


def _mission(rig, title='M'):
    return rig.run(commands.create_mission, title=title, objective='o')['id']


def _post(rig, text, **over):
    return rig.run(X.post_message, text=text, **over)


def _proposal(kind='new_work', **over):
    p = {'kind': kind, 'title': 'Pin title', 'objective': 'o', 'desired_outcome': None,
         'target': None, 'project': None, 'mentions': [], 'requirements': [],
         'constraints': [], 'ambiguities': [], 'conflicts': [], 'feedback': None,
         'answer': None, 'confidence': 0.9}
    return dict(p, **over)


def _open_call(tx, *, actor, purpose, source):
    rd = entities.RouteDecision(id=ids.new_id('route_decision'),
                                subject=Ref('archeus_call', purpose), purpose=purpose,
                                decided_by='router', source=Ref(**source),
                                selected='fake', harness_id='fake', result='selected')
    tx.insert(rd, actor=actor)
    tx.append(new_event('route.decided', Ref('route_decision', rd.id), actor,
                        payload={'purpose': purpose, 'selected': 'fake'}))
    return {'route_decision_id': rd.id}


def _apply(rig, text, proposal):
    posted = _post(rig, text)
    rd = rig.db.writer.execute(_open_call, {
        'actor': rig.system, 'purpose': 'brain',
        'source': {'kind': 'message', 'id': posted['message_id']}})
    out = rig.db.writer.execute(rig.conv.apply_intent, {
        'actor': rig.user, 'message_id': posted['message_id'], 'proposal': proposal,
        'called': {'route_decision_id': rd['route_decision_id'], 'attempts': 1,
                   'account_ref': None, 'usage': None, 'context_package_id': None}})
    return out, posted['message_id']


def _intent_row(rig, message_id):
    iid = ids.new_id('intent')
    rig.db.writer.execute(_insert_intent, {'actor': rig.user, 'iid': iid,
                                           'message_id': message_id})
    return iid


def _insert_intent(tx, *, actor, iid, message_id):
    tx.insert(entities.Intent(id=iid, message_id=message_id, utterance='x',
                              kind='control_verb', via='grammar'), actor=actor)
    _noted(tx, actor, 'intent', iid)


def _account(rig, label):
    return rig.run(resources.register_account, harness_id='fake', label=label,
                   auth_kind='api_key')['id']


def _directive(rig, msg_id, iid, mid, **kw):
    return rig.db.writer.execute(_directive_cmd, dict(
        {'actor': rig.user, 'msg_id': msg_id, 'intent_id': iid, 'mission_id': mid}, **kw))


def _directive_cmd(tx, *, actor, msg_id, intent_id, mission_id, prefer=(), forbid=(),
                   scope='mission'):
    return X.directive(tx, actor, tx.get(entities.Message, msg_id).entity,
                       tx.get(entities.Intent, intent_id).entity, mission_id,
                       prefer=prefer, forbid=forbid, scope=scope)


def _insert_approval(tx, *, actor, aid, mission_id, presented):
    tx.insert(entities.Approval(
        id=aid, subject=Ref('plan', ids.new_id('plan')),
        action_hash=hashlib.sha256(aid.encode()).hexdigest(),
        requested_by=actor.id, kind='plan', mission_id=mission_id, plan_version=1,
        state='PENDING', presented=presented, expires_at='2999-01-01T00:00:00.000Z'),
        actor=actor)
    _noted(tx, actor, 'approval', aid)


def _approval_card(tx, *, actor, aid, mid):
    X.approval_card(tx, actor, tx.get(entities.Approval, aid).entity,
                    tx.get(entities.Mission, mid).entity)


def test_an_idea_with_no_title_is_named_by_its_words(rig):
    out, _ = _apply(rig, 'idea: a nightly digest', _proposal('idea', title='', objective=''))
    assert out['resolution'] == 'answered'
    reply = rig.all(entities.Message, id=out['reply_id'])[0]
    idea_id = reply.cards[0]['ref']['id']
    assert rig.all(entities.Idea, id=idea_id)[0].title == ''
    assert reply.text == ('Captured as an idea: "idea: a nightly digest" (%s). It is not a '
                          'commitment; ask me to make it a mission when you want it done.'
                          % idea_id)


def test_an_approval_card_names_its_presented_scope_or_else_its_kind(rig):
    mid = _mission(rig, 'Ship')
    scoped, bare = ids.new_id('approval'), ids.new_id('approval')
    rig.db.writer.execute(_insert_approval, {'actor': rig.user, 'aid': scoped,
                                             'mission_id': mid,
                                             'presented': {'scope': 'run the migration'}})
    rig.db.writer.execute(_insert_approval, {'actor': rig.user, 'aid': bare, 'mission_id': mid,
                                             'presented': None})
    rig.db.writer.execute(_approval_card_cmd, {'actor': rig.user, 'aid': scoped, 'mid': mid})
    rig.db.writer.execute(_approval_card_cmd, {'actor': rig.user, 'aid': bare, 'mid': mid})
    texts = [m.text for m in rig.all(entities.Message, author='archeus')]
    assert '"Ship" needs your approval: run the migration.' in texts
    assert '"Ship" needs your approval: plan.' in texts
    card_msg = [m for m in rig.all(entities.Message, author='archeus')
                if m.text.endswith('run the migration.')][0]
    assert [c['type'] for c in card_msg.cards] == ['approval']
    assert [(l['ref']['kind'], l['ref']['id']) for l in card_msg.links] == [
        ('mission', mid), ('approval', scoped)]


def _approval_card_cmd(tx, *, actor, aid, mid):
    return _approval_card(tx, actor=actor, aid=aid, mid=mid)


def test_a_standing_directive_says_what_it_cannot_set_in_words(rig):
    acct = _account(rig, 'Normal')
    msg_id = _post(rig, 'never use harness fake; prefer Normal')['message_id']
    iid = _intent_row(rig, msg_id)
    text, resolution, cards, links = _directive(
        rig, msg_id, iid, None, scope='standing',
        forbid=[{'kind': 'harness', 'id': 'fake'}],
        prefer=[{'kind': 'account', 'id': acct}])
    assert text == ('A standing rule for harness fake cannot be set from the conversation; '
                    'forbid it per mission instead. A standing preference for account '
                    '"Normal" cannot be set from the conversation; prefer it per mission '
                    'instead.')
    assert resolution == 'answered' and cards == [] and links == []
    assert rig.all(entities.Mission) == []


def test_a_task_scoped_directive_says_it_applies_to_the_whole_mission(rig):
    acct = _account(rig, 'Normal')
    mid = _mission(rig, 'Work')
    msg_id = _post(rig, 'use Normal for the task')['message_id']
    iid = _intent_row(rig, msg_id)
    text, resolution, cards, _ = _directive(rig, msg_id, iid, mid, scope='task',
                                            prefer=[{'kind': 'account', 'id': acct}])
    assert resolution == 'mission_updated'
    assert text == ('For "Work": preferring account "Normal". Until task-level preferences '
                    'exist this applies to the whole mission.')
    assert [c['type'] for c in cards] == ['mission']


def test_an_ambiguous_forbid_of_an_account_also_offers_a_standing_change(rig):
    acct = _account(rig, 'Normal')
    mid = _mission(rig, 'Work')
    msg_id = _post(rig, "don't use Normal for Work")['message_id']
    iid = _intent_row(rig, msg_id)
    text, resolution, cards, _ = _directive(rig, msg_id, iid, mid, scope='ambiguous',
                                            forbid=[{'kind': 'account', 'id': acct}])
    assert resolution == 'answered'                  # T-151 G3: no other account is left, asked
    assert text.endswith('To make it standing, confirm it on the card.')
    assert [c['type'] for c in cards] == ['change', 'change']
    assert cards[0]['command']['body']['forbidden_accounts'] == [acct]
    standing = cards[1]
    assert standing['scope'] == 'standing'
    assert standing['command'] == {'name': 'setResourcePolicy', 'id': acct,
                                   'body': {'consumption': 'explicit_only'}}


def test_a_mission_directive_in_the_primary_conversation_asks_which_mission(rig):
    _account(rig, 'Normal')
    out, _ = _apply(rig, 'use Normal', _proposal(
        'feedback', resource_directive={'scope': 'mission',
                                        'prefer': {'accounts': ['Normal']}, 'forbid': {}}))
    assert out['resolution'] == 'clarification_requested'
    reply = rig.all(entities.Message, id=out['reply_id'])[0]
    assert reply.text == ('Before I act on this: Which mission should this apply to? Say '
                          '"use ... for <mission>".')
    assert [c['type'] for c in reply.cards] == ['clarification']
    assert rig.all(entities.Mission) == []


def test_a_challenge_proceed_after_the_mission_ended_does_nothing(rig):
    mid = _mission(rig, 'Work')
    kid = ids.new_id('knowledge_item')
    rig.db.writer.execute(_insert_knowledge, {'actor': rig.user, 'kid': kid})
    conflict = {'ref': {'kind': 'knowledge_item', 'id': kid}, 'why': 'it forbids this'}
    out, _ = _apply(rig, 'keep going on Work', _proposal(
        'continue_work', target={'kind': 'mission', 'id': mid}, conflicts=[conflict]))
    assert out['resolution'] == 'clarification_requested'
    rig.run(MS.cancel, mission_id=mid)
    out = rig.db.writer.execute(rig.conv.choose, {'actor': rig.user,
                                                  'intent_id': out['intent_id'],
                                                  'choice': 'proceed'})
    assert out['resolution'] == 'declined'
    reply = rig.all(entities.Message, id=out['reply_id'])[0]
    assert reply.text == ('Nothing was done: Mission "Work" has ended (CANCELLED); should '
                          'this be new work?')
    assert rig.all(entities.Intent, id=out['intent_id'])[0].reason == \
        'stale after the challenge'
    assert [m.title for m in rig.all(entities.Mission)] == ['Work']


def _insert_knowledge(tx, *, actor, kid):
    tx.insert(entities.KnowledgeItem(id=kid, workspace_id=WS, type='DECISION',
                                     title='the standing decision', state='CONFIRMED'),
              actor=actor)
    _noted(tx, actor, 'knowledge_item', kid)


def test_an_answer_joins_its_claims_and_links_each_ref_once(rig):
    mid = _mission(rig, 'Work')
    ref = {'kind': 'mission', 'id': mid}
    out, _ = _apply(rig, 'what is Work doing', _proposal('question', answer=[
        {'text': 'It is open.', 'refs': [ref]},
        {'text': 'Nothing runs.', 'refs': [ref]}]))
    assert out['resolution'] == 'answered'
    reply = rig.all(entities.Message, id=out['reply_id'])[0]
    assert reply.text == 'It is open. Nothing runs.'
    assert [(l['ref']['kind'], l['ref']['id']) for l in reply.links] == [('mission', mid)]
