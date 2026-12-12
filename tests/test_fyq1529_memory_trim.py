"""fyq1529 (P24, triage T-2740 rows 1, 2, 5, 6): memory_text trims an over-budget render
in one pass.

Real database: CONFIRMED decisions in a project, a package assembled and recorded, then
rendered by memory_text from the stored row. No row is stubbed.
"""

import logging

import pytest

from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.core.redact import redact
from archeus.infra.db import Database, rows
from claude_sessions.lexical import tokens_estimate

USER = Ref('user_device', ids.new_id('principal'))
LIMIT = 300


@pytest.fixture
def archeus_home(tmp_path, monkeypatch):
    home = tmp_path / 'archeus-home'
    monkeypatch.setenv('ARCHEUS_HOME', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'claude-config'))
    monkeypatch.delenv('ARCHEUS_EXECUTION_ID', raising=False)
    return home


@pytest.fixture
def db(archeus_home):
    d = Database.open()
    try:
        yield d
    finally:
        d.close()


def _store_package(db, texts, limit, budget_limit=None):
    """A project whose CONFIRMED decisions carry *texts* (one item each); the package is
    assembled at *limit* and stored. Returns (package_id, [item ids in package order])."""
    pid = ids.new_id('project')
    item_ids = []

    def work(tx):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='repo'),
                  actor=USER)
        tx.append(new_event('project.created', Ref('project', pid), USER, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
        for n, text in enumerate(texts):
            k = entities.KnowledgeItem(
                id=ids.new_id('knowledge_item'), workspace_id=ids.GLOBAL_WORKSPACE,
                type='DECISION', title='Layout %d' % n, origin='explicit',
                project_id=pid, state='CONFIRMED', text=text)
            item_ids.append(k.id)
            tx.insert(k, actor=USER)
    db.writer.execute(lambda tx: work(tx), {})

    def record(tx):
        body = A.assemble(tx.conn, 'project', pid, limit_tokens=limit, homes=Homes([], []))
        if budget_limit is not None:
            body['budget'] = dict(body['budget'], limit_tokens=budget_limit)
        pkg = entities.ContextPackage(id=ids.new_id('context_package'), **body)
        tx.insert(pkg, actor=USER)
        tx.append(new_event('context_package.created', Ref('context_package', pkg.id), USER,
                            payload={}, workspace=pkg.workspace_id, project=pid))
        return pkg.id
    return db.writer.execute(record, {}), item_ids


def _render(db, package_id):
    with db.read() as c:
        return A.memory_text(c, package_id, Homes([], []))


def test_trim_redacts_the_render_once_not_once_per_dropped_line(db, monkeypatch):
    package_id, _ = _store_package(db, ['Use the grid.'] * 60, LIMIT)
    calls = []

    def counting(text):
        calls.append(text)
        return redact(text)
    monkeypatch.setattr(A, 'redact', counting)

    with db.read() as c:
        full = '\n'.join([A.MEMORY_HEADER % package_id] + [
            '- %s %s: %s' % (k.entity.type, k.entity.title, k.entity.text)
            for k in (rows.get(c, entities.KnowledgeItem, i) for i in _ids_of(c, package_id))])
        assert tokens_estimate(full) > LIMIT, 'the render is over the limit, so it is trimmed'
        text = A.memory_text(c, package_id, Homes([], []))

    assert len(calls) == 1, len(calls)
    assert text and tokens_estimate(text) <= LIMIT


def _ids_of(c, package_id):
    pkg = rows.get(c, entities.ContextPackage, package_id).entity
    return [it['ref']['id'] for it in pkg.items if it['ref']['kind'] == 'knowledge_item']


def test_trimmed_text_is_a_line_prefix_of_the_one_full_redaction(db, monkeypatch):
    # guard: the kept lines are exactly the head of redact(full render), so a mask that the
    # full text applies is never lost by trimming (fyq1529 row 5; no wrapped line can join
    # across items because every rendered item line starts with "- ")
    texts = ['Keep it short.', 'token=abc123def456', 'Filler text here.'] + ['Use the grid.'] * 40
    package_id, _ = _store_package(db, texts, LIMIT)
    with db.read() as c:
        pkg = rows.get(c, entities.ContextPackage, package_id).entity
        full = '\n'.join([A.MEMORY_HEADER % package_id] + [
            '- %s %s: %s' % (k.entity.type, k.entity.title, k.entity.text)
            for k in (rows.get(c, entities.KnowledgeItem, i['ref']['id']) for i in pkg.items
                      if i['ref']['kind'] == 'knowledge_item')])
        text = A.memory_text(c, package_id, Homes([], []))
    redacted = redact(full).split('\n')
    kept = text.split('\n')
    assert kept == redacted[:len(kept)], (kept, redacted)
    assert 'abc123def456' not in text
    assert tokens_estimate(text) <= LIMIT


def test_a_limit_too_small_for_the_header_warns_and_returns_empty(db, caplog):
    package_id, _ = _store_package(db, ['Use the grid.'], LIMIT, budget_limit=10)
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        text = _render(db, package_id)
    assert text == ''
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1, [r.getMessage() for r in caplog.records]
    msg = warnings[0].getMessage()
    assert package_id in msg and '10' in msg, msg


def test_dropped_item_ids_are_logged_at_info(db, caplog):
    package_id, item_ids = _store_package(db, ['Use the grid.'] * 60, LIMIT)
    with caplog.at_level(logging.INFO, logger='archeus.core'):
        text = _render(db, package_id)
    kept = text.count('\n- ')
    dropped = [i for i in _ids_of_db(db, package_id)][kept:]
    assert dropped, 'the render is trimmed'
    info = ' '.join(r.getMessage() for r in caplog.records if r.levelno == logging.INFO)
    for i in dropped:
        assert i in info, i


def _ids_of_db(db, package_id):
    with db.read() as c:
        return _ids_of(c, package_id)
