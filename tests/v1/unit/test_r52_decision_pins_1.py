"""R52 decision pins: owner round 51 decisions that the code implements and that had no test
naming their behaviour. Each test is named after the decision and asserts only what the owner
decided; a decision whose behaviour is already pinned by another test is not repeated here.

The listing tests (decision 13) write real rows into a migrated database. Each unreadable row
is a valid row whose promoted column is overwritten with a value that fails entity validation,
so it stays in the table and fails to decode.
"""

import logging
from types import SimpleNamespace

import pytest

from archeus.core.application import automations as queries_automations
from archeus.core.application import queries
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.core.knowledge import worker
from archeus.infra.db import Database, rows

T = '2026-10-30T10:00:00.000Z'
META = {'version': 1, 'created_at': T, 'updated_at': T, 'created_by': 'p', 'updated_by': 'p'}


class _Passes:
    def __init__(self, failing):
        self.failing = failing

    def _run(self, name, sid):
        if (name, sid) == self.failing:
            raise RuntimeError('the inspection row is gone')
        return 'ok'

    def decisions(self, sid):
        return self._run('decisions', sid)

    def knowledge(self, sid):
        return self._run('knowledge', sid)

    def lessons(self, sid):
        return self._run('lessons', sid)


def test_r51_failed_gated_rerun_is_logged_and_the_other_summaries_stay(caplog):
    """Owner round 51, decision 23: one failed rerun keeps its previous summary and is logged;
    the rest of the reruns still count."""
    gated = {'state': 'gated', 'reason': 'provider terms refused'}

    def dec(kind, sid):
        return SimpleNamespace(source=SimpleNamespace(kind=kind, id=sid), outcome=gated)

    by_purpose = {'knowledge_extraction': [dec('meeting', 'm1'),
                                           dec('repository_inspection', 'i1')],
                  'lesson': [dec('mission', 'x1')]}
    fake = SimpleNamespace(passes=_Passes(failing=('knowledge', 'i1')),
                           _decisions=lambda purpose, **eq: by_purpose.get(purpose, []))
    with caplog.at_level(logging.ERROR, logger='archeus.core'):
        out = worker.Knowledge._rerun_gated(fake)
    assert out == 'rerun m1:ok,x1:ok'
    assert any(r.levelno == logging.ERROR and 'gated rerun of repository_inspection i1 failed'
               in r.getMessage() for r in caplog.records)


# ── decision 13: a listing skips an unreadable row and logs its id ──────────────────────

@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


def _put(tx, *, rows):
    for table, cols in rows:
        tx.execute('INSERT INTO %s (%s) VALUES (%s)' % (table, ','.join(cols),
                                                        ','.join('?' * len(cols))),
                   list(cols.values()))


def _store(db, *specs):
    """Each spec is (entity, overrides): the entity's promoted columns and body are stored, with
    the overrides written over the promoted columns (an invalid value there makes the row
    unreadable, and the row stays in the table)."""
    put = []
    with db.read() as conn:
        for entity, over in specs:
            table = rows.table(type(entity))
            promoted, body = rows.encode(entity, rows.columns(conn, table))
            row = dict(META, **promoted)
            row['body'] = over.pop('body', body)
            row.update(over)
            put.append((table, row))
    db.writer.execute(_put, {'rows': put})


def _item(title):
    return entities.KnowledgeItem(id=ids.new_id('knowledge_item'), workspace_id='ws_global',
                                  type='FACT', title=title)


def _relation(src, dst):
    return entities.Relation(id=ids.new_id('relation'), src_kind='knowledge_item', src_id=src,
                             rel=entities.Relation._CHOICES['rel'][0], dst_kind='knowledge_item',
                             dst_id=dst)


def test_r51_a_relation_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the relations that leave a knowledge item."""
    a, b = _item('a'), _item('b')
    good, bad = _relation(a.id, b.id), _relation(a.id, b.id)
    _store(db, (a, {}), (b, {}), (good, {}), (bad, {'rel': 'not-a-relation'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.get_knowledge(conn, a.id)
    assert [r['id'] for r in got['relations']] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_relation_listing_skips_the_unreadable_row_on_the_incoming_side(db, caplog):
    """Decision 13 on the relations that point at a knowledge item."""
    a, b = _item('a'), _item('b')
    good, bad = _relation(b.id, a.id), _relation(b.id, a.id)
    _store(db, (a, {}), (b, {}), (good, {}), (bad, {'rel': 'not-a-relation'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.get_knowledge(conn, a.id)
    assert [r['id'] for r in got['relations']] == [good.id]
    assert bad.id in caplog.text


@pytest.mark.xfail(strict=True, reason='resources.py:879 _decision_homes reads every route decision '
                   'with rows.where to build the home defaults, so one unreadable decision makes every '
                   'route_decisions listing raise (a 500); owner question: skipping it may reduce home '
                   'scrub coverage')
def test_r51_a_route_decision_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the route decisions listing."""
    purpose = entities.RouteDecision._CHOICES['purpose'][0]
    result = entities.RouteDecision._CHOICES['result'][0]

    def decision():
        return entities.RouteDecision(id=ids.new_id('route_decision'),
                                      subject=Ref('task', ids.new_id('task')), purpose=purpose,
                                      decided_by='router', result=result)
    good, bad = decision(), decision()
    _store(db, (good, {}), (bad, {'purpose': 'not-a-purpose'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.route_decisions(conn)
    assert [d['id'] for d in got] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_message_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the messages of one conversation."""
    conv = entities.Conversation(id=ids.new_id('conversation'), kind='primary')
    good = entities.Message(id=ids.new_id('message'), conversation_id=conv.id, author='user',
                            text='hello')
    bad = entities.Message(id=ids.new_id('message'), conversation_id=conv.id, author='user',
                           text='lost')
    _store(db, (conv, {}), (good, {}), (bad, {'author': 'nobody'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.messages(conn, conv.id)
    assert [m['id'] for m in got] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_search_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the command bar's search: the listing answers with its valid hits."""
    good = _item('alpha plan')
    bad = _item('alpha lost')
    _store(db, (good, {}), (bad, {'type': 'NOT_A_TYPE'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.search(conn, 'alpha')
    assert [k['id'] for k in got['knowledge']] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_device_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the paired devices listing."""
    def device():
        return entities.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                               name='laptop', platform='desktop')
    good = device()
    bad = entities.Device(id=ids.new_id('device'), principal_id=good.principal_id,
                          name='phone', platform='desktop')
    principal = entities.Principal(id=good.principal_id, kind='user_device')
    _store(db, (principal, {}), (good, {}),
           (bad, {'body': '{"name": "phone", "platform": "not-a-platform"}'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.devices(conn)
    assert [d['id'] for d in got] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_provider_terms_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the provider terms listing; a harness with no row still reads unknown."""
    good = entities.ProviderTerms(id='claude_code')
    bad = entities.ProviderTerms(id='codex')
    _store(db, (good, {}), (bad, {'body': '{"headless": "not-a-state"}'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries.provider_terms(conn, ('claude_code', 'codex'))
    assert [t['id'] for t in got] == ['claude_code', 'codex']
    assert got[1]['headless'] == 'unknown'
    assert bad.id in caplog.text


def test_r51_a_automation_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the automations listing."""
    def automation():
        return entities.Automation(id=ids.new_id('automation'), workspace_id='ws_global',
                                   name='nightly')
    good, bad = automation(), automation()
    _store(db, (good, {}), (bad, {'body': '{}'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = queries_automations.list_automations(conn)
    assert [a['id'] for a in got['automations']] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_session_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the sessions listing."""
    from archeus.core.application import sessions

    def session():
        return entities.Session(id=ids.new_id('session'), harness_id='claude_code',
                                workspace_id='ws_global', cwd='/work', mode='manual')
    good, bad = session(), session()
    _store(db, (good, {}), (bad, {'body': '{"cwd": "/work", "mode": "not-a-mode"}'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = sessions.listing(conn)
    assert [s['id'] for s in got] == [good.id]
    assert bad.id in caplog.text


def test_r51_an_attention_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the attention list: a candidate knowledge item waiting for a person."""
    from archeus.core.application import attention

    def candidate():
        return entities.KnowledgeItem(id=ids.new_id('knowledge_item'), workspace_id='ws_global',
                                      type='FACT', title='a candidate', state='CANDIDATE')
    good, bad = candidate(), candidate()
    _store(db, (good, {}), (bad, {'body': '{}'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = attention.attention(conn)
    assert [i['ref']['id'] for i in got['items']] == [good.id]
    assert bad.id in caplog.text


def test_r51_an_opt_in_listing_skips_the_unreadable_row_and_logs_its_id(db, caplog):
    """Decision 13 on the opt-in listing."""
    from archeus.core.application import optins

    project = entities.Project(id=ids.new_id('project'), workspace_id='ws_global', name='p')

    def opt_in(name):
        return entities.OptIn(id=ids.new_id('opt_in'), kind='mcp', name=name, opted_in=True,
                              project_id=project.id)
    good, bad = opt_in('good'), opt_in('lost')
    _store(db, (project, {}), (good, {}), (bad, {'kind': 'not-a-kind'}))
    with db.read() as conn, caplog.at_level(logging.WARNING, logger='archeus.core'):
        got = optins.listing(conn)
    assert [o['id'] for o in got] == [good.id]
    assert bad.id in caplog.text


def test_r51_a_policy_listing_refuses_an_unreadable_rule_rather_than_skip_it(db):
    """The policy listing also feeds authorization.user_rules, the rules the engine judges by. A
    rule the engine cannot read is refused (fail closed), not silently dropped, so this pins that
    refusal. Owner question: decision 13 says a listing skips, but skipping here would change
    enforcement."""
    choices = entities.PolicyRule._CHOICES

    def rule():
        return entities.PolicyRule(id=ids.new_id('policy_rule'), scope_level='USER',
                                   scope_ref='prn_00000000000000000000000000',
                                   action_class=choices['action_class'][0],
                                   decision=choices['decision'][0], revision=1)
    good, bad = rule(), rule()
    _store(db, (good, {}), (bad, {'decision': 'not-a-decision'}))
    with db.read() as conn, pytest.raises(ValueError):
        queries.policies(conn)
