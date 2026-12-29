"""The slash-command registry (P28 S1, T-153 spec sections 1-3, 6). Parsing is
pure; the Core and route checks run over a real TempCore. In S1 no command
runs: every row is refused with the line that names what it waits for."""

import pytest

from archeus.core import engine, ports, runtime
from archeus.core.application import grammar, slash
from archeus.core.domain import ids
from archeus.harnesses.fake import FakeHarness
from archeus.node.local import LocalNode
from v1.judge.http import TempCore


def test_plain_text_is_not_a_command():
    for text in ('stop the build', 'idea: a thing', 'hello /world', ' approve'):
        assert slash.parse(text) is None


def test_an_unknown_name_is_refused_with_the_spec_help_line():
    got = slash.parse('/xyz now')
    assert isinstance(got, slash.Unknown)
    with pytest.raises(ValueError) as e:
        slash.refuse(got)
    assert str(e.value) == ('Unknown command /xyz. Type / for the list, or //xyz to send '
                            'the text as a message.')


def test_a_double_slash_or_backslash_escapes_to_one_plain_slash():
    assert slash.parse('//idea x') == slash.Escaped('/idea x')
    assert slash.parse('\\/idea x') == slash.Escaped('/idea x')


def test_names_are_case_insensitive_and_question_mark_is_help():
    assert slash.parse('/STOP m').row.name == 'stop'
    assert slash.parse('/?').row.name == 'help'
    assert slash.parse('/aiuto').row.name == 'help'


def test_names_and_aliases_are_unique_so_no_name_is_ambiguous():
    seen = [n for r in slash.ROWS for n in (r.name,) + r.aliases]
    assert len(seen) == len(set(seen))


def test_every_row_has_a_class_and_every_unimplemented_row_is_refused():
    assert {r.cls for r in slash.ROWS} <= {'READ', 'CREATE', 'PROPOSE', 'NAVIGATE'}
    for r in slash.ROWS:
        if r.available:
            continue
        assert r.available is False and r.reason, r.name
        with pytest.raises(ValueError) as e:
            slash.refuse(slash.parse('/' + r.name))
        assert str(e.value) == '/%s %s. Nothing sent.' % (r.name, r.reason)


def test_a_command_with_a_grammar_verb_names_a_verb_the_grammar_knows():
    # /stop and plain `stop` must reach the same grammar verb (mutant 13)
    for r in slash.ROWS:
        if r.verb is None:
            continue
        assert r.verb in grammar.VERBS, r.name
        assert grammar.parse(r.verb + ' x').verb == grammar.VERBS[r.verb]
    assert slash.parse('/stop x').row.verb == grammar.parse('stop x').verb


def test_usage_and_the_effect_commands_name_what_they_wait_for():
    assert slash.by_name('usage').available and slash.by_name('usage').reason == ''
    assert slash.by_name('stop').cls == 'PROPOSE'
    assert slash.by_name('estop').reason == 'waits for P28-S6'
    assert [slash.by_name(n).available for n in ('stop', 'pause', 'resume', 'cancel')] == [True] * 4
    assert slash.by_name('rigioca') is slash.by_name('resume')


@pytest.fixture
def core(archeus_home):
    tc = TempCore(archeus_home, ports=runtime.Ports(
        brain=ports.FixedPlanBrain(engine.SKELETON_PLAN), executors=[FakeHarness()])).start()
    yield tc
    tc.stop(kill=True)
    LocalNode.clear_estop()


def _post(tc, text, **extra):
    body = dict(text=text, idempotency_key=ids.new_ulid(), **extra)
    return tc.http('POST', '/v1/conversations/primary/messages', body=body)


def _user_texts(tc):
    msgs = tc.http('GET', '/v1/conversations/primary/messages').json()['messages']
    return [m['text'] for m in msgs if m['author'] == 'user']


def test_an_unknown_command_is_refused_and_nothing_is_stored(core):
    r = _post(core, '/xyz hello')
    assert r.status == 400 and 'Unknown command /xyz' in r.json()['detail']['why']
    assert _user_texts(core) == []


def test_an_escaped_command_is_stored_as_plain_text_with_one_slash(core):
    r = _post(core, '//idea x')
    assert r.status == 200
    assert _user_texts(core) == ['/idea x']


def test_a_refused_command_stores_nothing_and_says_what_it_waits_for(core):
    r = _post(core, '/general x')
    assert r.status == 400 and r.json()['detail']['why'] == '/general waits for T-149 G5 (P28-S9). Nothing sent.'
    assert _user_texts(core) == []


def test_a_command_tag_that_disagrees_with_the_text_is_refused(core):
    r = _post(core, 'plain words', command={'name': 'idea', 'command_id': 'c1'})
    assert r.status == 400
    assert _user_texts(core) == []


def test_the_command_list_is_served_to_observers(core):
    r = core.http('GET', '/v1/chat/commands')
    assert r.status == 200
    rows = r.json()['commands']
    assert [x['name'] for x in rows] == [x.name for x in slash.ROWS]
    implemented = {'status', 'projects', 'missions', 'needs', 'ideas', 'digest', 'plan', 'why',
                   'search', 'usage', 'stop', 'pause', 'resume', 'cancel', 'idea', 'mission',
                   'remember', 'start', 'feedback'}
    assert all(x['available'] is (x['name'] in implemented) for x in rows)
    assert all(x['reason'] for x in rows if not x['available'])
