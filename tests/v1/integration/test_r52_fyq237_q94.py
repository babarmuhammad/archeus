"""Owner round 52, Q94: `archeus route why <task>` is a "latest" lookup. When the newest
decision about the task is unreadable it must fail (exit 2, nothing printed), not print the
explanation of an older decision with exit 0.
"""

import pytest

from archeus.cli import main as cli
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import rows
from v1.integration.test_routing_http import _post, _wait, core  # noqa: F401  (fixture)


def _store_unreadable_decision(db, task_id):
    purpose = entities.RouteDecision._CHOICES['purpose'][0]
    result = entities.RouteDecision._CHOICES['result'][0]
    newer = entities.RouteDecision(id=ids.new_id('route_decision'),
                                   subject=Ref('task', task_id), purpose=purpose,
                                   decided_by='router', result=result)
    table = rows.table(entities.RouteDecision)
    with db.read() as conn:
        promoted, body = rows.encode(newer, rows.columns(conn, table))
    stamp = '2026-10-30T10:00:00.000Z'
    record = dict(promoted, body=body, version=1, created_at=stamp, updated_at=stamp,
                  created_by='p', updated_by='p', purpose='not-a-purpose')

    def put(tx, *, rows):
        for name, row in rows:
            tx.execute('INSERT INTO %s (%s) VALUES (%s)' % (
                name, ','.join(row), ','.join('?' * len(row))), list(row.values()))
    db.writer.execute(put, {'rows': [(table, record)]})
    return newer.id


@pytest.mark.xfail(strict=True, reason='main.py route why takes the last of the listing, and '
                   'the listing skips the unreadable newest decision, so the older explanation '
                   'is printed with exit 0; owner Q94: a latest lookup fails instead')
def test_q94_a_route_why_fails_when_the_newest_decision_is_unreadable(core, capsys):
    mid = _post(core, '/v1/missions', {'title': 'Latest', 'objective': 'o'}).json()['id']
    _wait(lambda: core.http('GET', '/v1/missions/%s' % mid).json()['state'] == 'COMPLETED',
          'mission completed')
    got = core.http('GET', '/v1/route-decisions?source=%s' % mid).json()['route_decisions']
    (task_rd,) = [d for d in got if d['subject']['kind'] == 'task']
    _store_unreadable_decision(core.core.db, task_rd['subject']['id'])
    capsys.readouterr()
    assert cli.main(['route', 'why', task_rd['subject']['id']]) == 2
    assert capsys.readouterr().out == ''
