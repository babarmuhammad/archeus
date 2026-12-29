"""fyq1577 (Qwen T-2767 F1, owner Q312): the ambiguity reply for `reprioritise` and `use ... for`
gives a verb-shaped example built from the user's own words, not a bare list of ids.

`reprioritise <first id> to <their priority>` and `use <their resource> for <first id>`.
Pause, resume and the other mission verbs keep their current example. `don't use` keeps
none (it is not `use`, so an example with `use` would invert the meaning).
The rig is the one of tests/test_fyq1513c_ambiguous_more_verbs.py.
"""

import pytest

from v1.unit.test_gaps_core_missions_intent import Rig

ZWJ = '‍'


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude'))
    return lambda **kw: Rig(**kw)


def _pair(r):
    return r.mission(title='Ship it'), r.mission(title='Ship it' + ZWJ)


def _reply_for(r, text):
    a, b = _pair(r)
    posted = r.post(text)
    r.pass_once()
    return a, b, r.reply(posted['message_id']).text


@pytest.mark.parametrize('text, priority', [('reprioritise Ship it 3', '3'),
                                            ('reprioritise Ship it to 7', '7'),
                                            ('reprioritize Ship it -2', '-2')])
def test_reprioritise_reply_shows_the_example_with_the_users_priority(make, text, priority):
    # red on the base: the reply had no example at all
    r = make()
    a, b, reply = _reply_for(r, text)
    verb = text.split()[0]                             # as typed: reprioritise or reprioritize
    assert any('for example "%s %s to %s"' % (verb, x.id, priority) in reply
               for x in (a, b)), reply


@pytest.mark.parametrize('text, resource', [('use fake for Ship it', 'fake'),
                                            ('use account work for Ship it', 'account work')])
def test_use_reply_shows_the_example_with_the_users_resource(make, text, resource):
    r = make(harnesses=('fake',))
    a, b, reply = _reply_for(r, text)
    assert any('for example "use %s for %s"' % (resource, x.id) in reply
               for x in (a, b)), reply


def test_dont_use_reply_keeps_no_example(make):
    r = make(harnesses=('fake',))
    _, _, reply = _reply_for(r, "don't use fake for Ship it")
    assert 'for example' not in reply and reply.endswith('Reply with its id.')


def test_pause_reply_keeps_its_example(make):
    r = make()
    a, b, reply = _reply_for(r, 'pause Ship it')
    assert any('for example "pause %s"' % x.id in reply for x in (a, b)), reply


@pytest.mark.parametrize('text, kw', [('reprioritise ' + 'T' * 200 + ' 3', {}),
                                      ('use fake for ' + 'T' * 200, {'harnesses': ('fake',)})])
def test_sixty_long_titles_reply_fits_the_message_cap_with_the_example(make, text, kw):
    r = make(**kw)
    for _ in range(60):
        r.mission(title='T' * 200)
    posted = r.post(text)
    r.pass_once()
    reply = r.reply(posted['message_id']).text
    assert len(reply) <= 10000
    assert reply.count('" (') == 10
    assert '... and 50 more' in reply
    assert 'for example "' in reply
