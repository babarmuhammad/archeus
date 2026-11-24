"""Knowledge reads scrub home paths the way the mission reads do: the query
returns the item with its text projected under the bound homes, and so does
the GET route that passes them."""

import types

import pytest

from archeus.api import routes
from archeus.core.application import queries
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

USER = Ref('user_device', ids.new_id('principal'))
HOME = 'C:/Users/someone'
HOMES = Homes([HOME], [('fake', 'fake:' + HOME.lower(), HOME)], shorts=lambda _: None,
              path_flavour='windows')


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    yield d
    d.close()


def _seed_item(db):
    k = entities.KnowledgeItem(id=ids.new_id('knowledge_item'), workspace_id=ids.GLOBAL_WORKSPACE,
                               type='FACT', title='build location', state='CONFIRMED',
                               origin='explicit', source_kind='user',
                               text='the build lives in ' + HOME + '/proj/build')

    def work(tx, ents):
        for e in ents:
            tx.insert(e, actor=USER)
        tx.append(new_event('project.created', Ref('project', ids.new_id('project')), USER,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(work, {'ents': [k]})
    return k.id


def test_the_knowledge_queries_scrub_the_item_text_under_the_homes(db):
    item_id = _seed_item(db)
    with db.read() as conn:
        listed = queries.list_knowledge(conn, homes=HOMES)
        got = queries.get_knowledge(conn, item_id, homes=HOMES)
    assert [HOME not in i['text'] for i in listed] == [True]
    assert HOME not in got['text']


def test_get_knowledge_route_passes_the_bound_homes(db, monkeypatch):
    item_id = _seed_item(db)
    monkeypatch.setattr(routes, '_read_homes', lambda req, conn: HOMES)
    req = types.SimpleNamespace(api=types.SimpleNamespace(db=db), params={'id': item_id}, query={})
    status, body = routes.get_knowledge(req)
    assert status == 200 and HOME not in body['text']


def test_list_knowledge_route_passes_the_bound_homes(db, monkeypatch):
    _seed_item(db)
    monkeypatch.setattr(routes, '_read_homes', lambda req, conn: HOMES)
    req = types.SimpleNamespace(api=types.SimpleNamespace(db=db), params={}, query={})
    status, body = routes.list_knowledge(req)
    assert status == 200 and body['knowledge'] and all(HOME not in k['text'] for k in body['knowledge'])
