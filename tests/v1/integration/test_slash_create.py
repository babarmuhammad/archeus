"""The CREATE slash command `/idea` over a real Core (P28 S2, T-153 section 3.2): `/idea x`
captures the same Idea the chat idea path captures from plain `x`, with no brain call.
`//idea x` is plain text. `/feedback` is not built yet (OWNER pin below)."""

import pytest

from archeus.core.application.conversation import post_message
from archeus.core.domain import entities
from v1.integration.test_intent import brain, make  # noqa: F401  (fixture)
from v1.integration.test_t151_cancel_resume import _card_types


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


@pytest.mark.xfail(strict=True, reason='OWNER: /feedback needs a signal and a candidate type '
                   '(PREFERENCE or LESSON) that the spec does not give. Recommend LESSON with '
                   'signal correction, text as the title.')
def test_feedback_command_saves_a_candidate(make):
    r = make([brain()])
    r.say('/feedback be brief')
    assert r.all(entities.KnowledgeItem)[0].state == 'CANDIDATE'
