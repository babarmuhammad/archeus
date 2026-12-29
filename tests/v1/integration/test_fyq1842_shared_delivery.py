"""fyq1842: a lesson shared from another project reaches a run only when it fits the task, is
marked as learned elsewhere, and stops when the lesson it was copied from is taken back."""

import json
import re

import pytest

from archeus.core.application import commands, knowledge as K, queries, resources, world
from archeus.core.application.conversation import post_message
from archeus.core.context import assemble
from archeus.core.domain import entities, ids
from archeus.core.planning import planner
from archeus.core.world import inspection
from archeus.infra.db import rows
from v1.integration.test_consolidation_and_injection import prompt_of
from v1.integration.test_fyq1837_private_projects import (ANSWER, _ask, _knows, _project,  # noqa: F401
                                                          _set_private)
from v1.integration.test_intent import brain, make  # noqa: F401 (fixture)
from v1.integration.test_settings_sources import (_git_commit, opt, ready_in,  # noqa: F401
                                                  run_one, x)

#: two words the lesson's text ('how we decide about logging') shares with a task
TASK = 'decide about logging'
MARK = re.compile(r'\[learned elsewhere, (approved|shared after checks) '
                  r'\d{4}-\d{2}-\d{2}; check it applies here\]')


def _share(run, origin_id):
    """The copy S3 will make, confirmed: its id."""
    def put(tx, *, actor):
        cid = K.share(tx, actor=actor, knowledge_item_id=origin_id)['knowledge_item']['id']
        K.confirm(tx, actor=actor, knowledge_item_id=cid)
        return cid
    return run(put)


def _lesson(run, pid, marker, **kw):
    """(origin id, copy id) of a lesson of project *pid*, shared."""
    kw.setdefault('type_', 'LESSON')
    origin = _knows(run, pid, marker, origin='inferred', **kw)
    return origin, _share(run, origin)


def _loose(run, marker, origin='inferred'):
    """A CONFIRMED item of no project, not copied from anywhere."""
    return _knows(run, None, marker, origin=origin, type_='LESSON')


def _body(rg, kind, id_, query=None):
    return rg.read(lambda c: assemble.assemble(c, kind, id_, query=query))


def _items(body):
    return {i['ref']['id'] for i in body['items']}


@pytest.fixture
def rg(make, tmp_path):  # noqa: F811
    r = make([brain((TASK, ANSWER))])
    r.origin = _project(r, tmp_path, 'Zorigin')
    r.here = _project(r, tmp_path, 'Here')
    return r


def _nowhere(rg, *texts):
    assert not [t for t in texts for name in ('Zorigin', rg.origin) if name in t]


# ── fit ────────────────────────────────────────────────────────────────────

def test_a_shared_item_comes_only_when_two_words_match(rg):
    fits = _loose(rg.run, 'fitAAA')
    body = _body(rg, 'project', rg.here, TASK)
    assert fits in _items(body)
    for query in ('logging only', 'unrelated zeppelin envelope', ''):
        body = _body(rg, 'project', rg.here, query)
        assert fits not in _items(body), query
        (out,) = [e for e in body['excluded'] if e['ref']['id'] == fits]
        assert 'fewer than 2 words' in out['reason']


def test_words_that_redaction_removes_do_not_count(rg):
    secret = 'sk-' + 'w' * 30
    item = rg.run(lambda tx, *, actor: K.new_item(
        tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=None, type='LESSON',
        title='logging', text=secret, origin='inferred', source_kind='user').id)
    rg.run(K.confirm, knowledge_item_id=item)
    assert item not in _items(_body(rg, 'project', rg.here, 'logging ' + secret))


def test_at_most_five_shared_items_and_800_tokens(rg):
    five = [_loose(rg.run, 'capAA%d' % i) for i in range(6)]
    body = _body(rg, 'project', rg.here, TASK)
    assert len(_items(body) & set(five)) == 5
    assert ['at most 5' in e['reason'] for e in body['excluded'] if e['ref']['id'] in five] == [True]

    def big(tx, *, actor):
        k = K.new_item(tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=None,
                       type='LESSON', title='decide logging big', text='x' * 1900,
                       origin='inferred', source_kind='user')
        K.confirm(tx, actor=actor, knowledge_item_id=k.id)
        return k.id
    for k in five:
        rg.run(K.retract, knowledge_item_id=k)
    bigs = [rg.run(big) for _ in range(2)]          # about 480 tokens each
    body = _body(rg, 'project', rg.here, TASK)
    assert len(_items(body) & set(bigs)) == 1
    assert ['800 tokens' in e['reason'] for e in body['excluded']
            if e['ref']['id'] in bigs] == [True]


def test_typed_and_the_projects_own_items_have_no_floor_or_cap(rg):
    typed = [_loose(rg.run, 'typed%d' % i, origin='explicit') for i in range(7)]
    own = _knows(rg.run, rg.here, 'ownOOO', origin='inferred')
    shared = [_loose(rg.run, 'shared%d' % i) for i in range(7)]
    body = _body(rg, 'project', rg.here, 'unrelated')
    assert set(typed) | {own} <= _items(body) and not set(shared) & _items(body)
    order = [i['ref']['id'] for i in _body(rg, 'project', rg.here, TASK)['items']
             if i['level'] == 'L4']
    assert set(order[:7]) == set(typed)             # shared ones never displace a typed one


@pytest.mark.parametrize('type_', ['DECISION', 'REFERENCE', 'FACT'])
def test_what_is_never_shared_has_no_floor_cap_or_mark(rg, type_):
    made = [_knows(rg.run, None, 'kept%d' % i, origin='inferred', type_=type_) for i in range(7)]
    assert set(made) <= _items(_body(rg, 'project', rg.here, 'unrelated'))
    assert rg.read(lambda c: assemble.mark(
        c, rows.get(c, entities.KnowledgeItem, made[0]))) == ''


def test_a_shared_item_never_takes_the_room_of_a_typed_one(rg):
    typed = _loose(rg.run, 'roomTTT', origin='explicit')
    shared = _loose(rg.run, 'roomSSS')

    def pick(c):
        g = assemble.gather(c, 'project', rg.here)
        # the typed one matches nothing here, so the shared one scores higher
        query = 'roomSSS logging'
        both = assemble.select(g, query=query, levels=('L4',))
        score = {i['ref']['id']: (i['relevance'], i['tokens']) for i in both['items']}
        room = max(score[typed][1], score[shared][1])
        for limit in range(room, 2 * room + 10):    # the first where L4 holds one of them
            body = assemble.select(g, query=query, levels=('L4',), limit_tokens=limit)
            if body['budget']['levels']['L4']['limit_tokens'] >= room:
                break
        assert body['budget']['levels']['L4']['limit_tokens'] < sum(t for _, t in score.values())
        return score, body
    score, body = rg.read(pick)
    assert score[shared][0] > score[typed][0]
    assert typed in _items(body) and shared not in _items(body)

# ── the copy ───────────────────────────────────────────────────────────────

def test_share_copies_a_confirmed_item_of_an_open_project_once(rg):
    origin, copy = _lesson(rg.run, rg.origin, 'oneAAA')
    k = rg.read(rows.get, entities.KnowledgeItem, copy).entity
    assert (k.project_id, k.origin, k.title) == (None, 'inferred', 'Logging rule oneAAA')
    assert [(r.src_id, r.dst_id) for r in rg.all(entities.Relation, rel='copied_from')] == [
        (copy, origin)]
    typed = _knows(rg.run, rg.origin, 'typedTTT')       # typed for one project is still a copy
    assert rg.read(rows.get, entities.KnowledgeItem, _share(rg.run, typed)).entity.origin != \
        'explicit'
    assert copy not in [r['id'] for r in rg.read(queries.list_knowledge, rg.here)]
    candidate = rg.run(lambda tx, *, actor: K.new_item(
        tx, actor=actor, workspace_id=ids.GLOBAL_WORKSPACE, project_id=rg.origin,
        type='LESSON', title='unconfirmed', origin='inferred', source_kind='user').id)
    refused = {origin: 'already', candidate: 'CONFIRMED', _loose(rg.run, 'looseLLL'): 'project',
               _knows(rg.run, rg.origin, 'factFFF', type_='FACT'): 'LESSON'}
    for item, why in refused.items():
        with pytest.raises(ValueError, match=why):
            _share(rg.run, item)
    secret = _knows(rg.run, rg.origin, 'privatePPP', type_='LESSON')
    _set_private(rg, rg.origin)
    with pytest.raises(ValueError, match='private'):
        _share(rg.run, secret)


def _forget(rg, item, mode):
    rg.run(K.forget, selector={'ids': [item]}, mode=mode, dry_run=False)


STOPS = {
    'retract': lambda rg, o: rg.run(K.retract, knowledge_item_id=o),
    'supersede': lambda rg, o: rg.run(K.supersede, knowledge_item_id=o, title='Another rule'),
    'purge': lambda rg, o: _forget(rg, o, 'purge'),
    'private': lambda rg, o: _set_private(rg, rg.origin),
}


@pytest.mark.parametrize('how', sorted(STOPS))
def test_the_copy_stops_with_its_origin_also_in_a_stored_package(rg, how):
    origin, copy = _lesson(rg.run, rg.origin, 'stopSSS')
    mid = rg.run(commands.create_mission, title=TASK, objective=TASK, project_id=rg.here)['id']
    pid = rg.run(lambda tx, *, actor: commands.record_context_package(
        tx, actor=actor, subject_kind='mission', subject_id=mid).id)

    def seen(c):
        m = rows.get(c, entities.Mission, mid).entity
        pkg = rows.get(c, entities.ContextPackage, pid).entity
        homes = resources.homes(c, None, ())
        return (' '.join(planner.describe(c, pkg.to_dict(), m)[0]),
                assemble.memory_text(c, pid, homes), planner.currency(c, m, pid),
                assemble.fresh(c, pkg))
    lines, memory, (current, _), fresh = rg.read(seen)
    assert 'stopSSS' in lines and 'stopSSS' in memory and current and fresh
    STOPS[how](rg, origin)
    lines, memory, (current, why), fresh = rg.read(seen)
    assert 'stopSSS' not in lines + memory and not current and not fresh
    _nowhere(rg, why, json.dumps(_body(rg, 'mission', mid)))
    assert copy not in _items(_body(rg, 'mission', mid))
    assert copy not in json.dumps(_body(rg, 'mission', mid)['excluded'])


def test_the_copy_returns_when_the_private_project_is_opened_again(rg):
    _, copy = _lesson(rg.run, rg.origin, 'backBBB')
    _set_private(rg, rg.origin)
    assert copy not in _items(_body(rg, 'project', rg.here, TASK))
    _set_private(rg, rg.origin, False)
    assert copy in _items(_body(rg, 'project', rg.here, TASK))


def test_the_origin_project_reads_its_own_lesson_not_the_copy(rg):
    origin, copy = _lesson(rg.run, rg.origin, 'homeHHH')
    got = _items(_body(rg, 'project', rg.origin, TASK))
    assert origin in got and copy not in got


@pytest.mark.parametrize('retract_first', [False, True])
def test_a_purge_of_the_origin_leaves_no_copy_text(rg, db, retract_first):  # noqa: F811
    origin = _knows(rg.run, rg.origin, 'goneGGG', origin='inferred', type_='LESSON')
    copy = db.writer.execute(K.share, {'actor': rg.user, 'knowledge_item_id': origin},
                             idempotency_key='share-once')['knowledge_item']['id']
    rg.run(K.confirm, knowledge_item_id=copy)
    if retract_first:
        rg.run(K.retract, knowledge_item_id=origin)
    said = rg.run(K.forget, selector={'ids': [origin]}, mode='purge', dry_run=True)
    assert copy in [c['id'] for c in said['changes']]
    _forget(rg, origin, 'purge')
    k = rg.read(rows.get, entities.KnowledgeItem, copy).entity
    assert k.purged and k.state == 'RETRACTED'
    with db.read() as c:
        for table in ('knowledge_items', 'idempotency_keys', 'events'):
            stored = [tuple(r) for r in c.execute('SELECT * FROM %s' % table)]
            assert 'goneGGG' not in str(stored), table


# ── the three paths ────────────────────────────────────────────────────────

def test_the_chat_marks_it_and_never_names_where_from(rg):
    origin, _ = _lesson(rg.run, rg.origin, 'chatCCC')
    prompt, pkg = _ask(rg, TASK)
    (line,) = [ln for ln in prompt.splitlines() if 'chatCCC' in ln]
    assert MARK.search(line)
    _nowhere(rg, line)
    assert 'Zorigin' not in json.dumps(pkg)
    rg.run(K.retract, knowledge_item_id=origin)
    assert 'chatCCC' not in _ask(rg, TASK)[0]


def test_the_planner_marks_it_and_never_names_where_from(rg):
    _lesson(rg.run, rg.origin, 'planPPP')
    mid = rg.run(commands.create_mission, title=TASK, objective=TASK, project_id=rg.here)['id']
    body = _body(rg, 'mission', mid)

    def lines(c):
        m = rows.get(c, entities.Mission, mid).entity
        return planner.describe(c, body, m)[0]
    (line,) = [ln for ln in rg.read(lines) if 'planPPP' in ln]
    assert MARK.search(line)
    _nowhere(rg, line, json.dumps(body))


def test_the_execution_prompt_marks_it_and_drops_it_once_taken_back(x, tmp_path):  # noqa: F811
    root = tmp_path / 'Zorigin'
    root.mkdir()
    (root / 'f').write_text('f', encoding='utf-8')
    _git_commit(str(root))
    other = x.do(world.create_project, who=x.user, name='Zorigin', root_paths=[str(root)],
                 walked=inspection.search([str(root)]))['project']['id']
    run = lambda put: x.do(put, who=x.user)  # noqa: E731
    origin, _ = _lesson(run, other, 'execEEE')
    opt(x, x.prj, 'context', 'injection')
    prompt = prompt_of(run_one(x, ready_in(x, x.prj, objective=TASK)))
    (line,) = [ln for ln in prompt.splitlines() if 'execEEE' in ln]
    assert MARK.search(line) and 'approved' in line
    assert 'Zorigin' not in prompt and other not in prompt
    mid = ready_in(x, x.prj, objective=TASK)                                 # its package is recorded before
    x.do(K.retract, who=x.user, knowledge_item_id=origin)
    assert 'execEEE' not in prompt_of(run_one(x, mid))


def test_a_copy_no_person_approved_says_so(rg):
    origin = _knows(rg.run, rg.origin, 'autoUUU', origin='inferred', type_='LESSON')
    copy = rg.run(K.share, knowledge_item_id=origin)['knowledge_item']['id']
    rg.db.writer.execute(K.confirm, {'actor': rg.system, 'knowledge_item_id': copy})
    said = rg.read(lambda c: assemble.mark(c, rows.get(c, entities.KnowledgeItem, copy)))
    assert MARK.search(said).group(1) == 'shared after checks'


# ── an earlier turn that cites what a private project may not take ─────────

PRIVATE_ASK = 'What did Vault decide about logging?'
SAID = {'kind': 'question', 'answer': [{'text': 'We log it: answerSSS.', 'refs': ['k1']}]}


@pytest.fixture
def vault(make, tmp_path):  # noqa: F811
    r = make([brain((TASK, SAID), (PRIVATE_ASK, ANSWER), ('And now?', ANSWER))])
    r.vault = _project(r, tmp_path, 'Vault')
    return r


@pytest.mark.parametrize('origin', ['inferred', 'explicit'])
def test_a_turn_citing_an_item_of_no_project_is_judged_like_the_item(vault, origin):
    _loose(vault.run, 'citedIII', origin=origin)
    first, _ = _ask(vault, TASK)
    assert 'citedIII' in first
    assert 'answerSSS' in _ask(vault, 'And now?')[0]               # open chat: quoted
    _set_private(vault, vault.vault)
    assert 'answerSSS' in _ask(vault, 'And now?')[0]
    assert ('answerSSS' in _ask(vault, PRIVATE_ASK)[0]) == (origin == 'explicit')


def test_citing_it_does_not_change_which_project_a_chat_is_about(vault):
    _loose(vault.run, 'citedIII')
    posted = vault.run(post_message, text=TASK)
    vault.settle()
    reply = vault.read(queries.reply_to, posted['message_id'])['id']
    _set_private(vault, vault.vault)
    mid = vault.run(post_message, text=PRIVATE_ASK, in_reply_to=reply)['message_id']

    def said(c):
        msg = rows.get(c, entities.Message, mid).entity
        other = rows.get(c, entities.Message, reply).entity
        return assemble.own_private(c, msg), assemble.may_see(c, msg, other)
    assert vault.read(said) == (vault.vault, False)


@pytest.mark.parametrize('command', ['idea', 'mission'])
def test_a_turn_that_made_work_of_no_project_is_not_quoted_into_a_private_one(vault, command):
    vault.run(post_message, text='/%s logging madeMMM' % command)
    vault.settle()
    assert 'madeMMM' in _ask(vault, 'And now?')[0]
    _set_private(vault, vault.vault)
    assert 'madeMMM' not in _ask(vault, PRIVATE_ASK)[0]


# ── a turn that quoted a copy, after its origin went private ───────────────

@pytest.fixture
def quoted(make, tmp_path):  # noqa: F811
    r = make([brain((TASK, SAID), (PRIVATE_ASK, ANSWER), ('And now?', ANSWER))])
    for name in ('Zorigin', 'Here', 'Vault'):
        setattr(r, name.lower(), _project(r, tmp_path, name))
    r.origin, r.item = r.zorigin, None
    r.item, _ = _lesson(r.run, r.origin, 'copyKKK')
    return r


@pytest.mark.parametrize('where', ['no subject', 'an open project', 'another private project'])
def test_a_turn_quoting_a_copy_is_left_out_once_its_origin_is_private(quoted, where):
    rg = quoted
    thread = None
    if where == 'an open project':                  # a mission's id names its thread
        thread = rg.run(commands.create_mission, title='T', objective='o',
                        project_id=rg.here)['id']
    elif where == 'another private project':
        _set_private(rg, rg.vault)
    later = PRIVATE_ASK if where == 'another private project' else 'And now?'
    first = rg.run(post_message, text=TASK, conversation_id=thread)['message_id']
    rg.settle()
    reply = rg.read(queries.reply_to, first)['id']
    assert 'answerSSS' in rg.read(queries.reply_to, first)['text']

    def seen():
        prompt = _ask(rg, later, conversation=thread)[0]
        mid = rg.run(post_message, text=later, conversation_id=thread,
                     in_reply_to=reply)['message_id']
        rg.settle()

        def said(c):
            msg = rows.get(c, entities.Message, mid).entity
            other = rows.get(c, entities.Message, reply).entity
            return assemble.may_see(c, msg, other), assemble.own_private(c, msg)
        return ('answerSSS' in prompt,) + rg.read(said)
    open_to = where != 'another private project'    # a private subject takes no copy at all
    subject = rg.vault if where == 'another private project' else None
    assert seen() == (open_to, open_to, subject)
    _set_private(rg, rg.origin)
    assert seen() == (False, False, subject)
    _set_private(rg, rg.origin, False)
    assert seen() == (open_to, open_to, subject)


def test_a_turn_quoting_a_retracted_lesson_stays(quoted):
    first = quoted.run(post_message, text=TASK)['message_id']
    quoted.settle()
    assert 'answerSSS' in quoted.read(queries.reply_to, first)['text']
    quoted.run(K.retract, knowledge_item_id=quoted.item)
    _set_private(quoted, quoted.vault)              # the rule runs only with a private project
    assert 'answerSSS' in _ask(quoted, 'And now?')[0]


def test_an_architecture_item_of_no_project_is_confirmed_and_taken_back(rg):
    kid = _knows(rg.run, None, 'layers', type_='ARCHITECTURE')

    def back(tx, *, actor):
        return K.retract(tx, actor=actor, knowledge_item_id=kid)['knowledge_item']['state']
    assert rg.run(back) == 'RETRACTED'
