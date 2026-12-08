"""T-151 slice 1 (G4): chat `remember` writes a CANDIDATE preference with a
confirm card that names its scope. Nothing is injected until the card is
confirmed, and a confirmed item keeps the scope the card showed. No model call."""

import subprocess

from archeus.core.application import knowledge as K
from archeus.core.application import commands, queries, world
from archeus.core.application.conversation import post_message
from archeus.core.context import assemble as A
from archeus.core.domain import entities
from v1.integration.test_intent import WORK, brain, make  # noqa: F401  (fixture)


def _say(r, text, conversation_id=None):
    posted = r.run(post_message, text=text, conversation_id=conversation_id)
    r.settle()
    return r.read(queries.reply_to, posted['message_id'])


def _project(r, tmp_path, name):
    root = tmp_path / name
    root.mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return r.run(world.create_project, name=name, root_paths=[str(root)])['project']['id']


def _mission(r, project_id=None):
    return r.run(commands.create_mission, title='Ship it', objective='o',
                 project_id=project_id)['id']


def _items(r):
    return r.all(entities.KnowledgeItem)


def test_remember_writes_a_candidate_not_a_confirmed_preference(make):
    fake = brain()
    r = make([fake])
    _say(r, 'remember that releases go out on Fridays')
    (k,) = _items(r)
    assert (k.state, k.origin, k.type, k.project_id) == (
        'CANDIDATE', 'explicit', 'PREFERENCE', None)
    assert fake.sent == []


def test_remember_card_names_the_scope(make, tmp_path):
    r = make([brain()])
    pid = _project(r, tmp_path, 'Alpha')
    mid = _mission(r, pid)
    reply = _say(r, 'remember that releases go out on Fridays', conversation_id=mid)
    (card,) = [c for c in reply['cards'] if c['type'] == 'knowledge']
    assert card['scope'] == 'Alpha'
    assert 'Alpha' in card['says'] and 'Confirm on the card' in card['says']


def test_a_candidate_remember_is_not_in_context_until_confirmed(make):
    r = make([brain()])
    mid = _mission(r)
    _say(r, 'remember that releases go out on Fridays')
    (k,) = _items(r)
    pkg = r.read(lambda c: A.assemble(c, 'mission', mid))
    assert k.id not in [i['ref']['id'] for i in pkg['items']]
    r.run(K.confirm, knowledge_item_id=k.id, reason='test')
    pkg = r.read(lambda c: A.assemble(c, 'mission', mid))
    assert k.id in [i['ref']['id'] for i in pkg['items']]


def test_confirming_a_remember_card_keeps_its_scope(make, tmp_path):
    r = make([brain()])
    pid = _project(r, tmp_path, 'Alpha')
    mid = _mission(r, pid)
    _say(r, 'remember that releases go out on Fridays', conversation_id=mid)
    (k,) = _items(r)
    r.run(K.confirm, knowledge_item_id=k.id, reason='test')
    (after,) = _items(r)
    assert (after.state, after.project_id) == ('CONFIRMED', pid)


def test_remember_makes_no_model_call(make):
    fake = brain()
    r = make([fake])
    _say(r, 'remember that releases go out on Fridays')
    assert fake.sent == []


def test_a_remember_typed_as_the_answer_to_a_clarification_is_a_candidate_not_a_brain_call(make):
    fake = brain(('Redo the dashboard.', dict(WORK, ambiguities=[
        {'question': 'The web dashboard or the TUI one?', 'material': True}])))
    r = make([fake])
    reply, it = r.say('Redo the dashboard.')
    assert it.resolution == 'clarification_requested'
    _reply, it = r.say('remember that releases go out on Fridays', in_reply_to=reply['id'])
    (k,) = _items(r)
    assert (k.state, k.type) == ('CANDIDATE', 'PREFERENCE')
    assert it.via == 'grammar' and len(fake.sent) == 1
