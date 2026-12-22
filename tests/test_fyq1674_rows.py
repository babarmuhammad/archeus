"""fyq1674 rows: the simulated extra rule id, the glob-key backslash guard, the glob walk's
cap exit, the challenge card check and the TUI offer of card-gated triggers."""

import pytest

from archeus.cli.tui import present as P
from archeus.core import ports
from archeus.core.application import authorization, commands, lifecycle
from archeus.core.application.conversation import _message, primary
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.execution import canonical
from archeus.infra.db import connection, migrate, writer


def _rule(**kw):
    base = dict(id=ids.new_id('policy_rule'), scope_level='USER', scope_ref='u',
                action_class='read', decision='ASK')
    base.update(kw)
    return entities.PolicyRule(**base)


def test_a_simulated_rule_takes_the_engine_id_whatever_the_request_names():
    got = authorization._simulated_rule(None, 0, {'id': 1, 'scope_level': 'MISSION',
                                                  'scope_ref': 'mis_x', 'action_class': 'read',
                                                  'decision': 'ASK'}, 'standin')
    assert got['id'] == 'simulated:0'


def test_a_backslash_in_an_environment_match_is_not_a_glob_and_is_accepted():
    rule = _rule(match={'environment': 'prod\\east'})
    assert authorization.refuse_backslash_glob(rule) is rule


def test_a_backslash_in_an_environment_boundary_is_accepted():
    rule = _rule(decision='ALLOW_WITHIN_BOUNDARY', boundary={'environments': ['prod\\east']})
    assert authorization.refuse_backslash_glob(rule) is rule


@pytest.mark.parametrize('match', [{'branch_glob': 'feat\\x'}, {'host_glob': 'h\\1'},
                                   {'command_glob': 'tool\\*'}])
def test_a_backslash_in_a_glob_match_key_is_refused(match):
    with pytest.raises(ValueError, match='separators'):
        authorization.refuse_backslash_glob(_rule(match=match))


@pytest.mark.parametrize('boundary', [{'paths': ['src\\x']}, {'branches': ['f\\x']},
                                      {'hosts': ['h\\1']}])
def test_a_backslash_in_a_glob_boundary_key_is_refused(boundary):
    with pytest.raises(ValueError, match='separators'):
        authorization.refuse_backslash_glob(_rule(decision='ALLOW_WITHIN_BOUNDARY',
                                                  boundary=boundary))


def test_a_glob_cap_exit_leaves_the_walk_budget_at_zero_not_negative(tmp_path, monkeypatch):
    monkeypatch.setattr(canonical, '_GLOB_CAP', 2)
    for i in range(5):
        (tmp_path / ('f%d.txt' % i)).write_text('x')
    walk = [1]
    with pytest.raises(ValueError, match='more than 2 entries'):
        canonical._glob_outside('.', '*', str(tmp_path), walk=walk)
    assert walk[0] == 0


def _store(path):
    conn = connection.connect(path)
    migrate.migrate(conn)
    return conn


@pytest.fixture
def actor():
    return Ref('user_device', ids.new_id('principal'))


def _reasoning_mission(w, actor, title):
    mid = w.execute(commands.create_mission,
                    {'actor': actor, 'title': title, 'objective': 'o'})['id']

    def move(tx, *, actor, mission_id, to):
        row, _ = tx.transition(entities.Mission, mission_id, to, actor=actor, reason='probe')
        return row.version
    for to in ('UNDERSTANDING', 'CONTEXT_GATHERING', 'REASONING'):
        w.execute(move, {'actor': actor, 'mission_id': mid, 'to': to})
    return mid


def _card(tx, *, actor, mission_id):
    m, _ = _message(tx, actor, conversation_id=primary(tx, actor), author='archeus',
                    text='planning needs the user', cards=[{'type': 'challenge',
                                                            'ref': {'kind': 'mission',
                                                                    'id': mission_id}}],
                    links=[{'ref': {'kind': 'mission', 'id': mission_id}}])
    return m.id


def _challenge(tx, *, actor, mission_id, card_id):
    return commands.Missions(policy=ports.AllowAllPolicy()).challenge(
        tx, actor=actor, mission_id=mission_id, reason='planning needs the user',
        planning_blocked={'kind': 'challenge'}, card_id=card_id)


def test_a_challenge_needs_a_card_recorded_for_this_mission(tmp_path, actor):
    w = writer.Writer(lambda: _store(str(tmp_path / 'c.db')))
    try:
        mid = _reasoning_mission(w, actor, 'a')
        other = _reasoning_mission(w, actor, 'b')
        card = w.execute(_card, {'actor': actor, 'mission_id': other})
        with pytest.raises(ValueError, match='recorded for this mission'):
            w.execute(_challenge, {'actor': actor, 'mission_id': mid, 'card_id': 'msg_nope'})
        with pytest.raises(ValueError, match='recorded for this mission'):
            w.execute(_challenge, {'actor': actor, 'mission_id': mid, 'card_id': card})
        assert w.execute(_challenge, {'actor': actor, 'mission_id': other,
                                      'card_id': card}) is not None
    finally:
        w.close()


def test_a_message_that_only_links_the_mission_is_no_card(tmp_path, actor):
    def linked(tx, *, actor, mission_id):
        return _message(tx, actor, conversation_id=primary(tx, actor), author='archeus', text='x',
                        links=[{'ref': {'kind': 'mission', 'id': mission_id}}])[0].id
    w = writer.Writer(lambda: _store(str(tmp_path / 'l.db')))
    try:
        mid = _reasoning_mission(w, actor, 'a')
        msg = w.execute(linked, {'actor': actor, 'mission_id': mid})
        with pytest.raises(ValueError, match='recorded for this mission'):
            w.execute(_challenge, {'actor': actor, 'mission_id': mid, 'card_id': msg})
    finally:
        w.close()


def test_a_generic_fire_of_challenge_raised_without_a_card_is_refused(tmp_path, actor):
    w = writer.Writer(lambda: _store(str(tmp_path / 'f.db')))
    try:
        mid = _reasoning_mission(w, actor, 'a')

        def fire(tx, *, actor, mission_id):
            return commands.Missions(policy=ports.AllowAllPolicy()).fire(
                tx, actor=actor, mission_id=mission_id, trigger='challenge_raised',
                reason='probe')
        with pytest.raises(lifecycle.GuardFailed):
            w.execute(fire, {'actor': actor, 'mission_id': mid})
    finally:
        w.close()


def test_the_tui_never_offers_a_card_gated_trigger_from_reasoning():
    assert not P.offers('mission', 'REASONING', 'challenge_raised')
    assert P.offers('mission', 'REASONING', 'plan_denied')
    assert P.offers('mission', 'REASONING', 'reasoned')
