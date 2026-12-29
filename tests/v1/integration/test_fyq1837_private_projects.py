"""fyq1837: a private project gives nothing to other projects and takes nothing they taught.
Markers are looked for in the whole prompt the model was given, in both directions."""

import json
import subprocess

import pytest

from archeus.core.application import commands, knowledge as K, lifecycle, queries, world
from archeus.core.application.conversation import post_message
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.planning import planner
from archeus.core.world import inspection
from archeus.infra.db import rows
from v1.integration.test_intent import brain, make  # noqa: F401 (fixture)
from v1.integration.test_settings_sources import opt, ready_in, run_one, x  # noqa: F401
from v1.unit.test_gaps_core_application_knowledge import ends  # noqa: F401 (fixture)
from v1.integration.test_consolidation_and_injection import prompt_of
from v1.integration.test_fyq1835_step_up import (PIN, WRONG, _get, _key, _local, _ok,  # noqa: F401
                                                  _paired, _phone, tc)

ASK = 'What did we decide about logging?'
ANSWER = {'kind': 'question', 'answer': [{'text': 'Nothing I can cite.', 'refs': []}]}


def _set_private(rg, pid, on=True, run=None):
    version = rg.read(lambda c: rows.get(c, entities.Project, pid)).version
    (run or rg.run)(world.set_private, project_id=pid, expected_version=version,
                    private=on)


def _project(rg, tmp_path, name):
    root = tmp_path / name
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    return rg.run(world.create_project, name=name, root_paths=[str(root)],
                  walked=inspection.search([str(root)]))['project']['id']


def _knows(run, pid, marker, origin='explicit', type_='STANDARD'):
    """A CONFIRMED item of project *pid* (None: every project) carrying *marker*."""
    def put(tx, *, actor):
        k = K.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=pid,
                       type=type_, title='Logging rule %s' % marker,
                       text='how we decide about logging', origin=origin, source_kind='user')
        K.confirm(tx, actor=actor, knowledge_item_id=k.id)
        return k.id
    return run(put)


def _two(rg, tmp_path):
    """Projects Alpha (to be private) and Beta, each with a rule, an open mission and an
    idea, and one item of each origin for every project."""
    got = {}
    for name, m in (('Alpha', 'AAA'), ('Beta', 'BBB')):
        pid = got[name] = _project(rg, tmp_path, name)
        _knows(rg.run, pid, 'rule%s' % m)
        got[name + '_mission'] = rg.run(commands.create_mission, title='Logging mission%s' % m,
                                        objective='decide about logging', project_id=pid)['id']

        def idea(tx, *, actor, pid=pid, m=m):
            i = entities.Idea(id=ids.new_id('idea'), workspace_id=ids.GLOBAL_WORKSPACE,
                              project_id=pid, text='logging idea%s' % m)
            tx.insert(i, actor=actor)
            tx.append(new_event('idea.created', Ref('idea', i.id), actor, payload={'title': ''},
                                workspace=i.workspace_id, project=pid))
        rg.run(idea)
    _knows(rg.run, None, 'typedGGG', type_='PREFERENCE')
    _knows(rg.run, None, 'learnedLLL', origin='inferred', type_='DECISION')
    return got


def _ask(rg, text=ASK, conversation=None, **kw):
    """(the whole prompt of the call the message made, its package)."""
    posted = rg.run(post_message, text=text, conversation_id=conversation, **kw)
    rg.settle()
    spec, prompt = rg.callers[0].sent[-1]
    rd = rg.read(queries.get_route_decision, spec.route_decision_id)
    pkg = rg.read(queries.get_context_package, rd['context_package_id'])
    assert pkg['subject_id'] == posted['message_id']
    return prompt, pkg


def _ids_of(rg, marker):
    return {r.entity.id for cls in (entities.KnowledgeItem, entities.Mission, entities.Idea)
            for r in rg.read(rows.where, cls)
            if marker in getattr(r.entity, 'title', '') + getattr(r.entity, 'text', '')}


def _has(prompt, pkg, rg, marker, project):
    """*marker*'s material is in the prompt, or cited anywhere in the package."""
    text = json.dumps(pkg)
    return marker in prompt or any(i in text for i in _ids_of(rg, marker))


def _chat(make, tmp_path, *recordings):
    rg = make([brain((ASK, ANSWER), *recordings)])
    return rg, _two(rg, tmp_path)


A = ('ruleAAA', 'missionAAA', 'ideaAAA')
B = ('ruleBBB', 'missionBBB', 'ideaBBB')


def test_a_chat_about_no_project_reads_nothing_of_a_private_one(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    prompt, _ = _ask(rg)
    assert all(m in prompt for m in A + B + ('typedGGG', 'learnedLLL'))     # open: all of it
    _set_private(rg, p['Alpha'])
    prompt, pkg = _ask(rg)
    assert not [m for m in A if _has(prompt, pkg, rg, m, p['Alpha'])]
    assert 'Alpha' not in prompt
    assert all(m in prompt for m in B + ('typedGGG', 'learnedLLL'))


def test_a_chat_in_a_private_projects_thread_reads_nothing_another_taught(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    mine = p['Alpha_mission']                       # a mission's id names its thread
    _set_private(rg, p['Alpha'])
    prompt, pkg = _ask(rg, conversation=mine)
    assert all(m in prompt for m in A + ('typedGGG', 'Alpha'))
    assert not [m for m in B if _has(prompt, pkg, rg, m, p['Beta'])]
    assert 'Beta' not in prompt and 'learnedLLL' not in prompt
    # the other way, in the other project's own thread
    prompt, pkg = _ask(rg, conversation=p['Beta_mission'])
    assert all(m in prompt for m in B + ('typedGGG', 'learnedLLL'))
    assert not [m for m in A if _has(prompt, pkg, rg, m, p['Alpha'])]


def test_naming_the_private_project_makes_the_chat_about_it_alone(make, tmp_path):  # noqa: F811
    named, both = 'What did Alpha decide about logging?', 'Is Alpha logging like Beta logging?'
    rg, p = _chat(make, tmp_path, (named, ANSWER), (both, ANSWER))
    _set_private(rg, p['Alpha'])
    prompt, pkg = _ask(rg, named)
    assert 'ruleAAA' in prompt and 'missionAAA' in prompt
    assert not [m for m in B if _has(prompt, pkg, rg, m, p['Beta'])]
    assert 'learnedLLL' not in prompt
    prompt, pkg = _ask(rg, both)                    # two projects: about neither alone
    assert 'ruleBBB' in prompt and not [m for m in A if _has(prompt, pkg, rg, m, p['Alpha'])]


def test_an_earlier_turn_of_a_private_project_is_not_quoted_later(make, tmp_path):  # noqa: F811
    secret = 'Alpha keeps the cookie secretSSS'
    said = {'kind': 'question', 'answer': [{'text': 'Alpha does: replySSS.', 'refs': ['p1']}]}
    rg, p = _chat(make, tmp_path, (secret, said))
    _ask(rg, secret)
    prompt, _ = _ask(rg)
    assert 'secretSSS' in prompt and 'replySSS' in prompt                   # open: quoted
    _set_private(rg, p['Alpha'])
    prompt, _ = _ask(rg)
    assert 'secretSSS' not in prompt and 'replySSS' not in prompt


def test_what_a_chat_about_a_private_project_makes_stays_in_it(make, tmp_path):  # noqa: F811
    idea, pref = 'Note an idea for Alpha.', 'In Alpha always use tabs.'
    rg, p = _chat(make, tmp_path, (idea, {'kind': 'idea', 'objective': 'ideaNEW',
                                          'title': 'ideaNEW'}),
                  (pref, {'kind': 'preference', 'feedback': {'signal': 'correction',
                                                             'title': 'prefNEW'}}))
    _set_private(rg, p['Alpha'])
    _ask(rg, idea)
    _ask(rg, pref)
    assert [i.project_id for i in rg.all(entities.Idea) if i.title == 'ideaNEW'] == [p['Alpha']]
    assert [k.project_id for k in rg.all(entities.KnowledgeItem)
            if k.title == 'prefNEW'] == [p['Alpha']]


def test_a_missions_package_takes_nothing_across_either_way(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    _set_private(rg, p['Alpha'])

    def of(mid):
        body = rg.read(lambda c: assemble.assemble(c, 'mission', mid))
        return json.dumps(body), body
    for mine, other in (('Alpha', 'Beta'), ('Beta', 'Alpha')):
        text, _ = of(p[mine + '_mission'])
        assert not [i for m in (A if other == 'Alpha' else B)
                    for i in _ids_of(rg, m) if i in text]
    (untyped,), (typed,) = _ids_of(rg, 'learnedLLL'), _ids_of(rg, 'typedGGG')
    mine, theirs = of(p['Alpha_mission'])[0], of(p['Beta_mission'])[0]
    assert typed in mine and untyped not in mine
    assert typed in theirs and untyped in theirs


def test_the_planner_drops_what_a_package_from_before_the_switch_holds(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)

    def put(tx, *, actor):
        return commands.record_context_package(tx, actor=actor, subject_kind='mission',
                                               subject_id=p['Alpha_mission']).id
    pid = rg.run(put)

    def lines(c):
        m = rows.get(c, entities.Mission, p['Alpha_mission']).entity
        return ' '.join(planner.describe(c, rows.get(c, entities.ContextPackage, pid).entity.to_dict(),
                                         m)[0])
    assert 'learnedLLL' in rg.read(lines)
    _set_private(rg, p['Alpha'])
    said = rg.read(lines)
    assert 'learnedLLL' not in said and 'typedGGG' in said and 'ruleAAA' in said


def test_a_question_about_a_private_project_is_not_quoted_into_another(make, tmp_path):  # noqa: F811
    first, here, there = 'Redo Alpha logging.', 'The web one.', 'Make it like Beta.'
    ask = {'kind': 'new_work', 'title': 'Redo logging', 'objective': 'Redo it.',
           'ambiguities': [{'question': 'secretQQQ or the web?', 'material': True}]}
    rg, p = _chat(make, tmp_path, (first, ask), (here, ANSWER), (there, ANSWER))
    _set_private(rg, p['Alpha'])
    posted = rg.run(post_message, text=first)
    rg.settle()
    asked = rg.read(queries.reply_to, posted['message_id'])['id']
    prompt, _ = _ask(rg, here, in_reply_to=asked)
    assert 'secretQQQ' in prompt                    # still about Alpha alone
    prompt, _ = _ask(rg, there, in_reply_to=asked)
    assert 'secretQQQ' not in prompt


def test_the_execution_prompt_follows_the_switch_set_after_the_package(x):  # noqa: F811
    _knows(lambda put: x.do(put, who=x.user), x.prj, 'ownOOO')
    _knows(lambda put: x.do(put, who=x.user), None, 'typedGGG')
    _knows(lambda put: x.do(put, who=x.user), None, 'learnedLLL', origin='inferred')
    opt(x, x.prj, 'context', 'injection')
    about = 'decide about logging'              # a shared item comes only when it fits (fyq1842)
    prompt = prompt_of(run_one(x, ready_in(x, x.prj, objective=about)))
    assert all(m in prompt for m in ('ownOOO', 'typedGGG', 'learnedLLL'))
    mid = ready_in(x, x.prj, objective=about)   # its package is recorded while open
    with x.db.read() as r:
        version = rows.get(r, entities.Project, x.prj).version
    x.do(world.set_private, who=x.user, project_id=x.prj, expected_version=version,
         private=True)
    prompt = prompt_of(run_one(x, mid))
    assert 'ownOOO' in prompt and 'typedGGG' in prompt and 'learnedLLL' not in prompt


def test_two_missions_without_a_project_leave_a_lesson_a_candidate(db, ends):  # noqa: F811
    from v1.unit.test_gaps_core_application_knowledge import _all, _mission, _run, called
    for _ in range(2):
        _run(db, K.record_lessons, called=called(), mission_id=_mission(db),
             result={'lessons': [{'title': 'Test the seam'}]})
    assert [k.state for k in _all(db, entities.KnowledgeItem)] == ['CANDIDATE']


def test_turning_private_off_asks_a_paired_device_its_pin(tc_paired):
    tc, pid, phone = tc_paired
    url = '/v1/projects/%s/private' % pid

    def say(on, version, **extra):
        return _phone(tc, phone, url, _key(private=on, expected_version=version, **extra))
    assert _ok(say(True, 1))['private'] is True             # on: no PIN
    assert say(False, 2).status != 200                      # off: asked
    assert say(False, 2, step_up=WRONG).status != 200
    assert _get(tc, entities.Project, pid).private is True
    assert _ok(say(False, 2, step_up=PIN))['private'] is False
    assert _local(tc, url, private=True, expected_version=3)['private'] is True
    assert _local(tc, url, private=False, expected_version=4)['private'] is False   # here: no PIN


@pytest.fixture
def tc_paired(tc, tmp_path):
    root = tmp_path / 'p'
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    pid = _local(tc, '/v1/projects', name='p', root_paths=[str(root)])['project']['id']
    return tc, pid, _paired(tc)


def test_a_private_projects_session_starts_only_its_own_missions(x, tmp_path):  # noqa: F811
    from archeus.core.application import resources, sessions
    mid = ready_in(x, x.prj)
    other = x.do(commands.create_mission, who=x.user, title='N', objective='o')['id']
    with x.db.read() as r:
        project = rows.get(r, entities.Project, x.prj)
    x.do(world.set_private, who=x.user, project_id=x.prj, expected_version=project.version,
         private=True)

    def put(tx, *, actor):
        s = entities.Session(id=ids.new_id('session'), harness_id='fake',
                             workspace_id=ids.GLOBAL_WORKSPACE, project_id=x.prj,
                             cwd=project.entity.root_paths[0], mode='interactive_attached')
        tx.insert(s, actor=actor)
        tx.append(new_event('session.created', Ref('session', s.id), actor, payload={
            'mode': s.mode, 'harness_id': 'fake', 'account_id': None, 'mission_id': None},
            workspace=s.workspace_id, project=s.project_id))
        return s.id
    sid = x.do(put, who=x.user)

    def may(mission_id):
        return x.do(lambda tx, *, actor: sessions.startable_from(
            tx, lifecycle.load(tx, entities.Mission, mission_id).entity, sid).id, who=x.user)
    assert may(mid) == sid
    with pytest.raises(ValueError, match='not of this mission'):
        may(other)


def _say(rg, text, conversation=None):
    rg.run(post_message, text=text, conversation_id=conversation)
    rg.settle()


def test_a_slash_command_said_about_a_private_project_stays_in_it(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    _set_private(rg, p['Alpha'])
    for command, mark, where, name in (
            ('idea', 'markIII', p['Alpha_mission'], ''), ('mission', 'markJJJ', p['Alpha_mission'], ''),
            ('idea', 'markKKK', None, 'Alpha '), ('mission', 'markMMM', None, 'Alpha ')):
        _say(rg, '/%s %slogging %s' % (command, name, mark), where)
    marks = ('markIII', 'markJJJ', 'markKKK', 'markMMM')
    made = [r.entity for cls in (entities.Idea, entities.Mission) for r in rg.read(rows.where, cls)
            if any(m in r.entity.title + getattr(r.entity, 'text', '') for m in marks)]
    assert len(made) == 4 and {e.project_id for e in made} == {p['Alpha']}
    for conversation in (None, p['Beta_mission']):
        prompt, pkg = _ask(rg, conversation=conversation)
        assert not [m for m in marks if _has(prompt, pkg, rg, m, p['Alpha'])]


def test_remember_and_feedback_naming_a_private_project_belong_to_it(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    _set_private(rg, p['Alpha'])
    _say(rg, 'remember Alpha logging uses markRRR')
    _say(rg, '/feedback Alpha logging broke markFFF')
    said = rg.run(post_message, text='logging was wrong', conversation_id=p['Alpha_mission'])
    rg.run(K.record_feedback, subject={'kind': 'message', 'id': said['message_id']},
           signal='correction', text='x', promote={'type': 'LESSON', 'title': 'markVVV'})
    got = {m: [k.project_id for k in rg.all(entities.KnowledgeItem) if m in k.title]
           for m in ('markRRR', 'markFFF', 'markVVV')}
    assert got == {m: [p['Alpha']] for m in got}
    assert not [c for r in rg.read(rows.where, entities.Message) for c in r.entity.cards
                if 'all projects' in c.get('says', '')]


def test_a_project_named_with_at_wins_over_the_private_thread(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    _set_private(rg, p['Alpha'])
    _say(rg, '/mission logging markPPP @Beta', p['Alpha_mission'])
    assert [r.entity.project_id for r in rg.read(rows.where, entities.Mission)
            if 'markPPP' in r.entity.title] == [p['Beta']]


def test_feedback_in_the_thread_of_a_mission_without_a_project_follows_the_name(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    _set_private(rg, p['Alpha'])
    _say(rg, '/mission sort markNNN')
    mid, = [r.entity.id for r in rg.read(rows.where, entities.Mission)
            if 'markNNN' in r.entity.title]
    _say(rg, '/feedback Alpha logging broke markQQQ', mid)
    assert [k.project_id for k in rg.all(entities.KnowledgeItem) if 'markQQQ' in k.title] == [
        p['Alpha']]


def test_only_a_person_turns_the_switch(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    with pytest.raises(world.A.NotPermitted, match='only a user device'):
        rg.run(lambda tx, *, actor: world.set_private(
            tx, actor=Ref('execution', ids.new_id('execution')), project_id=p['Alpha'],
            private=True, expected_version=1))


def test_only_the_switch_among_the_defaults_makes_a_missions_package_stale(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)

    def current(pid):
        return rg.read(lambda c: planner.currency(
            c, rows.get(c, entities.Mission, p['Alpha_mission']).entity, pid))[0]

    def package():
        return rg.run(lambda tx, *, actor: commands.record_context_package(
            tx, actor=actor, subject_kind='mission', subject_id=p['Alpha_mission']).id)
    pid = package()
    version = rg.read(lambda c: rows.get(c, entities.Project, p['Alpha'])).version
    rg.run(world.set_project_defaults, project_id=p['Alpha'], expected_version=version,
           resource_preferences={})
    assert current(pid)
    for on in (True, False):
        pid = package()
        _set_private(rg, p['Alpha'], on)
        assert not current(pid)
        pid = package()
        _set_private(rg, p['Alpha'], on)        # as it already was
        assert current(pid)


def test_another_projects_package_from_before_the_switch_holds_nothing_of_it(make, tmp_path):  # noqa: F811
    rg, p = _chat(make, tmp_path)
    pid = rg.run(lambda tx, *, actor: commands.record_context_package(
        tx, actor=actor, subject_kind='mission', subject_id=p['Beta_mission']).id)
    _set_private(rg, p['Alpha'])

    def said(c):
        m = rows.get(c, entities.Mission, p['Beta_mission']).entity
        pkg = rows.get(c, entities.ContextPackage, pid).entity.to_dict()
        return json.dumps(pkg) + ' '.join(planner.describe(c, pkg, m)[0])
    text = rg.read(said)
    assert 'ruleBBB' in text
    assert not [x for m in A for x in [m, *_ids_of(rg, m)] if x in text]
    assert p['Alpha'] not in text
