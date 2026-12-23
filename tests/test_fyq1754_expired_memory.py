"""Knowledge whose validity ended after the package was assembled stays out of the prompt.

A plan can wait days for its approval; the package it carries was checked when it was
planned, and `memory_text` is what an execution really reads."""

from datetime import datetime, timedelta, timezone

import pytest

from archeus.core.context import assemble as A
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from test_fyq1529_memory_trim import USER, _store_package, archeus_home, db  # noqa: F401


def _until(delta):
    return (datetime.now(timezone.utc) + delta).isoformat()


@pytest.mark.parametrize('until,kept', [
    (_until(timedelta(days=-1)), False),
    ('not a date', False),
    (_until(timedelta(days=1)), True),
    (None, True)], ids=['ended', 'unreadable', 'still valid', 'no end'])
def test_validity_is_asked_again_when_the_execution_starts(db, until, kept):  # noqa: F811
    package_id, item_ids = _store_package(db, ['alpha layout', 'beta layout'], 2000)

    def work(tx):
        tx.update(entities.KnowledgeItem, item_ids[0], {'valid_until': until}, actor=USER)
        tx.append(new_event('knowledge_item.created', Ref('knowledge_item', item_ids[0]), USER,
                            payload={}, workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(work, {})
    with db.read() as c:
        text = A.memory_text(c, package_id, Homes([], []))
    assert 'beta layout' in text
    assert ('alpha layout' in text) is kept
