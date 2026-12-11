"""fyq1473 (r92b-1): the memory text an execution receives stays within the package's
token budget, header and labels included (p5-design-gate §5.4: used <= limit always).

Real database: a project with CONFIRMED decisions, a package assembled and recorded at
a small limit, rendered by memory_text from that stored row. No row is stubbed.
"""

import re

import pytest

from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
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


def _seed(db, work):
    db.writer.execute(lambda tx: work(tx), {})


def test_rendered_memory_text_fits_the_package_budget_with_its_labels(db):
    pid = ids.new_id('project')

    def work(tx):
        tx.insert(entities.Project(id=pid, workspace_id=ids.GLOBAL_WORKSPACE, name='repo'),
                  actor=USER)
        tx.append(new_event('project.created', Ref('project', pid), USER, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
        for n in range(60):                  # short items: their prefixes outweigh their text
            k = entities.KnowledgeItem(
                id=ids.new_id('knowledge_item'), workspace_id=ids.GLOBAL_WORKSPACE,
                type='DECISION', title='Layout %d' % n, origin='explicit',
                project_id=pid, state='CONFIRMED', text='Use the grid.')
            tx.insert(k, actor=USER)
    _seed(db, work)

    def record(tx):
        body = A.assemble(tx.conn, 'project', pid, limit_tokens=LIMIT, homes=Homes([], []))
        pkg = entities.ContextPackage(id=ids.new_id('context_package'), **body)
        tx.insert(pkg, actor=USER)
        tx.append(new_event('context_package.created', Ref('context_package', pkg.id), USER,
                            payload={}, workspace=pkg.workspace_id, project=pid))
        return pkg.id
    package_id = db.writer.execute(record, {})

    with db.read() as c:
        stored = rows.get(c, entities.ContextPackage, package_id).entity
        assert stored.budget['used_tokens'] <= LIMIT
        assert len(stored.items) > 0
        text = A.memory_text(c, package_id, Homes([], []))

    assert text, 'the package has confirmed decisions, so the text is not empty'
    assert tokens_estimate(text) <= LIMIT, (tokens_estimate(text), LIMIT)
    # trimmed, not cut: the header stays first, every kept line is a whole item, and some survive
    head, *items = text.split('\n')
    assert head.startswith('Project memory Archeus selected for this work')
    assert items and all(re.fullmatch(r'- DECISION Layout \d+: Use the grid\.', i) for i in items)
