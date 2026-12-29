"""The CREATE slash command `/idea` over a real Core (P28 S2, T-153 section 3.2): `/idea x`
captures the same Idea the chat idea path captures from plain `x`, with no brain call.
`//idea x` is plain text. `/feedback x` proposes a lesson (Q12)."""

import pytest

from archeus.core.application.conversation import post_message
from archeus.core.application import authorization, commands
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.policy.engine import PolicyEngine
from v1.integration.test_intent import brain, make  # noqa: F401  (fixture)
from v1.integration.test_t151_cancel_resume import _card_types
from v1.integration.test_t151_remember import _mission as _mission_in, _project as _known_project


def _fields(idea):
    # the title is the brain's reading on the plain path; a command has none
    return {k: v for k, v in idea.to_dict().items()
            if k not in ('id', 'origin_message_id', 'title')}


def test_idea_command_creates_the_idea_the_plain_idea_path_creates_and_no_brain_call(make):
    r = make([brain(('x', {'kind': 'idea', 'title': 'x', 'objective': 'x'}))])
    plain, plain_it = r.say('x')
    slashed, slashed_it = r.say('/idea x')
    ideas = r.all(entities.Idea)
    assert len(ideas) == 2
    a, b = ideas
    assert _fields(a) == _fields(b) and b.text == 'x' and b.title == ''
    assert _card_types(slashed) == _card_types(plain) == ['idea']
    assert slashed_it.resolution == 'answered'
    assert [i.via for i in r.all(entities.Intent)] == ['brain', 'grammar']
    assert len(r.all(entities.RouteDecision)) == 1          # only the plain turn asked the brain


def test_idea_command_without_text_is_refused_and_writes_nothing(make):
    r = make([brain()])
    for text in ('/idea', '/idea   ', '/idea ​'):
        with pytest.raises(ValueError, match='Nothing sent'):
            r.run(post_message, text=text)
    assert r.all(entities.Message) == [] and r.all(entities.Idea) == []


def test_a_double_slash_idea_is_plain_text_and_captures_the_text_with_one_slash(make):
    r = make([brain(('/idea x', {'kind': 'idea', 'title': 'x', 'objective': 'x'}))])
    r.say('//idea x')
    (idea,) = r.all(entities.Idea)
    assert idea.text == '/idea x'


def test_feedback_command_proposes_a_lesson_and_asks_no_brain(make):
    r = make([brain()])
    reply, it = r.say('/feedback be brief')
    (k,), (fb,) = r.all(entities.KnowledgeItem), r.all(entities.Feedback)
    assert (k.type, k.title, k.state, k.origin) == ('LESSON', 'be brief', 'CANDIDATE', 'explicit')
    assert (fb.signal, fb.text, fb.subject.kind, fb.promoted_knowledge_id) == (
        'correction', 'be brief', 'message', k.id)
    (card,) = reply['cards']
    assert (card['type'], card['ref']['id'], card['scope']) == ('knowledge', k.id, 'all projects')
    assert card['says'] == reply['text'] == 'Learn "be brief" for all projects? Confirm on the card.'
    assert k.project_id is None
    assert (it.kind, it.via, it.resolution) == ('feedback', 'grammar', 'answered')
    assert not r.all(entities.RouteDecision)


def test_a_long_feedback_keeps_its_whole_text(make):
    r, said = make([brain()]), 'name the file ' * 20
    r.say('/feedback ' + said)
    (k,) = r.all(entities.KnowledgeItem)
    assert k.title == said[:200].strip() and k.text == said.strip()


def test_feedback_in_a_missions_thread_is_a_lesson_for_that_missions_project(make, tmp_path):
    r = make([brain()])
    pid = _known_project(r, tmp_path, 'Alpha')
    mid = _mission_in(r, project_id=pid)
    r.run(post_message, text='/feedback be brief', conversation_id=mid)
    r.settle()
    (k,), (fb,) = r.all(entities.KnowledgeItem), r.all(entities.Feedback)
    assert (k.type, k.project_id) == ('LESSON', pid)
    assert (fb.subject.kind, fb.subject.id, fb.project_id) == ('mission', mid, pid)
    reply = [m for m in r.all(entities.Message) if m.author == 'archeus'][-1]
    assert reply.text == 'Learn "be brief" for Alpha? Confirm on the card.'
    assert reply.cards[0]['scope'] == 'Alpha'


@pytest.mark.parametrize('text', ['x' * 2049, '\u00e8' * 1025])
def test_feedback_too_long_for_a_lesson_is_kept_and_says_what_the_lesson_holds(make, text):
    r = make([brain()])
    reply, _ = r.say('/feedback ' + text)
    (k,), (fb,) = r.all(entities.KnowledgeItem), r.all(entities.Feedback)
    assert fb.text == text and k.title == text[:200]
    assert text.startswith(k.text) and len(k.text.encode('utf-8')) == 2048
    assert 'The lesson keeps the first 2048 bytes' in reply['text']


def test_feedback_command_without_text_is_refused_and_writes_nothing(make):
    r = make([brain()])
    for text in ('/feedback', '/feedback   '):
        with pytest.raises(ValueError, match='Nothing sent'):
            r.run(post_message, text=text)
    assert r.all(entities.Message) == [] and r.all(entities.Feedback) == []


# ── /mission (P28-S4): the chat new-work path, no brain call ──

def _mission_fields(m):
    # the ids and the origin ref differ between two turns; the title and the requirement
    # texts are the same words, so they are compared
    d = {k: v for k, v in m.to_dict().items() if k not in ('id', 'origin_ref')}
    d['requirements'] = [r['text'] for r in m.requirements]
    d['constraints'] = [c['text'] for c in m.constraints]
    return d


def _project(tx, actor, name):
    pid = ids.new_id('project')
    tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name=name,
                               root_paths=()), actor=actor)
    tx.append(new_event('project.created', Ref('project', pid), actor, payload={'name': name},
                        workspace=ids.GLOBAL_WORKSPACE))


def test_mission_command_creates_the_mission_the_chat_path_creates_and_asks_to_start(make):
    text = 'Add a --version flag to the CLI'
    r = make([brain((text, {'kind': 'new_work', 'title': text, 'objective': text,
                            'requirements': [{'text': text, 'origin': 'explicit'}]}))])
    plain, _ = r.say(text)
    asked = len(r.all(entities.RouteDecision))
    slashed, slashed_it = r.say('/mission ' + text)
    a, b = r.all(entities.Mission)
    assert _mission_fields(a) == _mission_fields(b) and b.title == text
    assert b.origin == 'conversation'
    assert slashed_it.via == 'grammar' and slashed_it.kind == 'new_work'
    assert len(r.all(entities.RouteDecision)) == asked       # only the plain turn asked the brain
    assert _card_types(slashed) == _card_types(plain) == ['mission_proposal']
    authz = authorization.Authorization(missions=commands.Missions(policy=PolicyEngine()))
    for m in (a, b):
        assert r.run(authz.gate_start, mission_id=m.id) == {
            'started': False, 'waiting': 'approval_required'}
    assert [(x.kind, x.state) for x in r.all(entities.Approval)] == [('start', 'PENDING')] * 2
    texts = [x.text for x in r.all(entities.Message)]
    assert texts.count('Start and plan "%s"?' % text) == 2
    assert r.all(entities.Plan) == [] and r.all(entities.Execution) == []


def test_mission_command_without_text_or_with_unknown_project_is_refused(make):
    r = make([brain()])
    r.run(_project, name='Alpha')
    for text in ('/mission', '/mission   ', '/mission @Alpha', '/mission Add x @Nope'):
        with pytest.raises(ValueError, match='Nothing sent'):
            r.run(post_message, text=text)
    assert r.all(entities.Message) == [] and r.all(entities.Mission) == []


def test_mission_command_names_the_project_it_is_given(make):
    r = make([brain()])
    r.run(_project, name='Alpha')
    r.say('/mission Add x @Alpha')
    r.say('/mission Add y @"Alpha"')
    (alpha,) = r.all(entities.Project)
    assert [(m.title, m.project_id) for m in r.all(entities.Mission)] == [
        ('Add x', alpha.id), ('Add y', alpha.id)]


def test_double_slash_mission_is_plain_text(make):
    r = make([brain(('/mission x', {'kind': 'idea', 'title': 'x', 'objective': 'x'}))])
    r.say('//mission x')
    assert r.all(entities.Mission) == [] and [i.via for i in r.all(entities.Intent)] == ['brain']


# ── /remember (P28-S5): the chat remember card, nothing confirmed before its tap ──

def test_remember_command_gives_the_card_the_plain_remember_gives_and_no_brain_call(make):
    r = make([brain()])
    plain, _ = r.say('remember buy oat milk')
    asked = len(r.all(entities.RouteDecision))
    slashed, slashed_it = r.say('/remember buy oat milk')
    a, b = r.all(entities.KnowledgeItem)
    assert _knowledge_fields(a) == _knowledge_fields(b) and b.title == 'buy oat milk'
    assert b.state != 'CONFIRMED' and a.state == b.state
    assert slashed_it.via == 'grammar'
    assert len(r.all(entities.RouteDecision)) == asked
    assert _card_types(slashed) == _card_types(plain) == ['knowledge']


def test_remember_command_without_text_is_refused_and_writes_nothing(make):
    r = make([brain()])
    for text in ('/remember', '/remember   ', '/remember that'):
        with pytest.raises(ValueError, match='Nothing sent'):
            r.run(post_message, text=text)
    assert r.all(entities.Message) == [] and r.all(entities.KnowledgeItem) == []


def _knowledge_fields(k):
    return {f: v for f, v in k.to_dict().items()
            if f not in ('id', 'source_ref', 'observed_at')}


@pytest.mark.parametrize('text', ['/tell be brief', '/general why'])
def test_an_unavailable_create_command_is_refused_and_writes_nothing(make, text):
    r = make([brain()])
    with pytest.raises(ValueError, match='Nothing sent'):
        r.run(post_message, text=text)
    assert r.all(entities.Message) == [] and r.all(entities.Intent) == []


def test_idea_command_is_read_as_an_idea_intent(make):
    r = make([brain()])
    r.say('/idea x')
    assert [(i.via, i.kind) for i in r.all(entities.Intent)] == [('grammar', 'idea')]


def test_mission_command_collapses_spaces_and_marks_the_requirement_explicit(make):
    r = make([brain()])
    r.say('/mission   Ship    the   thing')
    (m,) = r.all(entities.Mission)
    assert m.title == 'Ship the thing'
    assert [(q['text'], q['origin']) for q in m.requirements] == [('Ship the thing', 'explicit')]


def test_a_command_tag_that_names_another_command_is_refused(make):
    r = make([brain()])
    def tagged(tx, actor):
        return post_message(tx, actor=actor, text='/idea x', command={'name': 'mission'})
    with pytest.raises(ValueError, match='command tag does not match'):
        r.run(tagged)
    assert r.all(entities.Message) == [] and r.all(entities.Idea) == []
