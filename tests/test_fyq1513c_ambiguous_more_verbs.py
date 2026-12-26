"""fyq1513c: `reprioritise <mission>` and `use` / `don't use ... for <mission>` answer an
ambiguous mission title too, the same way pause, resume, cancel, stop and start do (fyq1513b).

`grammar.ambiguous_missions` covered only the five plain mission verbs, so
`reprioritise Ship it 3` or `use fake for Ship it` with two titles that fold to one key
still reached the model. The helper now reads the title the way `resolve()` does for
these verbs. The rig is the one of tests/test_fyq1513b_ambiguous_reply.py: the real intent
worker, outbox, grammar and conversation over a temporary database, model call faked.
"""

import pytest

from archeus.core.application import grammar
from archeus.core.domain import entities
from v1.unit.test_gaps_core_missions_intent import Rig

ZWJ = '‍'


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    return lambda **kw: Rig(**kw)


def _pair(r):
    # two live missions whose titles fold to one grammar key
    return r.mission(title='Ship it'), r.mission(title='Ship it' + ZWJ)


@pytest.mark.parametrize('text', ['reprioritise Ship it 3', 'reprioritise Ship it to 3',
                                  'reprioritize Ship it 3'])
def test_reprioritise_with_an_ambiguous_title_is_answered_with_both(make, text):
    r = make()
    a, b = _pair(r)
    posted = r.post(text)
    assert r.pass_once()['changed'] is True

    assert r.calls.specs == []                                   # no brain call
    assert [r.one(entities.Mission, x.id).priority for x in (a, b)] == [0, 0]   # nothing moved
    assert r.intent(posted['message_id']).resolution == 'clarification_requested'
    reply = r.reply(posted['message_id']).text
    assert all(x.id in reply for x in (a, b))


@pytest.mark.parametrize('text', ['use fake for Ship it', "don't use fake for Ship it"])
def test_a_use_directive_with_an_ambiguous_title_is_answered_with_both(make, text):
    r = make(harnesses=('fake',))
    a, b = _pair(r)
    posted = r.post(text)
    assert r.pass_once()['changed'] is True

    assert r.calls.specs == []                                   # no brain call
    assert [r.one(entities.Mission, x.id).resource_preferences for x in (a, b)] == [None, None]
    assert r.intent(posted['message_id']).resolution == 'clarification_requested'
    reply = r.reply(posted['message_id']).text
    assert all(x.id in reply for x in (a, b))


def test_a_single_match_is_still_obeyed_for_reprioritise(make, monkeypatch):
    # pin: one mission titled "Ship it" is obeyed; the ambiguity helper is never asked
    asked = []
    real = grammar.ambiguous_missions
    monkeypatch.setattr(grammar, 'ambiguous_missions',
                        lambda conn, text: asked.append(text) or real(conn, text))
    r = make()
    m = r.mission(title='Ship it')
    r.mission(title='Other work')
    r.post('reprioritise Ship it 3')
    assert r.pass_once()['changed'] is True
    assert r.calls.specs == [] and asked == []
    assert r.one(entities.Mission, m.id).priority == 3


def test_helper_names_both_for_each_new_verb_and_nothing_for_the_rest(make):
    r = make(harnesses=('fake',))
    a, b = _pair(r)
    both = sorted([a.id, b.id])
    with r.db.read() as conn:
        got = lambda text: sorted(grammar.ambiguous_missions(conn, text))
        assert got('reprioritise Ship it 3') == both
        assert got('use fake for Ship it') == both
        assert got("don't use fake for Ship it") == both
        assert got('use fake') == []                     # no title: the thread's mission
        assert got('reprioritise') == []                 # no object at all
        assert got('reprioritise ' + a.id + ' 3') == []  # an id is never ambiguous


@pytest.mark.parametrize('text', ["don't use fake for Ship it"])
def test_a_dont_use_directive_gets_no_example(make, text):
    # fyq1577 replaced the no-example pin for `reprioritise` and `use` with a
    # verb-shaped example (tests/test_fyq1577_ambiguous_example.py); `don't use` keeps none

    r = make()
    r.mission(title='Ship it')
    r.mission(title='Ship it' + ZWJ)
    posted = r.post(text)
    r.pass_once()
    reply = r.reply(posted['message_id']).text
    assert 'for example' not in reply and reply.endswith('Reply with its id.')
