import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture
def db(monkeypatch, tmp_path):
    from archeus.infra.db import Database
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr('archeus.core.homes._win_short', lambda path: None)
    d = Database.open()
    yield d
    d.close()


@pytest.fixture
def new_mission(db):
    from archeus.core.application import commands
    from archeus.core.domain import ids
    from archeus.core.domain.values import Ref
    actor = Ref('user_device', ids.new_id('principal'))

    def make():
        return db.writer.execute(commands.create_mission,
                                 {'actor': actor, 'title': 'M', 'objective': 'o'})
    return make


def _age_cursor(tx, *, name, at):
    tx.execute('UPDATE consumer_cursors SET updated_at = ? WHERE name = ?', (at, name))


def test_a_retired_consumer_behind_the_pruned_log_resumes_at_the_floor(db, new_mission):
    from archeus.infra.eventlog import consumers, outbox, retention
    for _ in range(3):
        new_mission()
    consumers.deliver(db, 'retired', lambda e: 'ok', limit=1)
    stale = datetime.now(timezone.utc) - timedelta(days=31)
    db.writer.execute(_age_cursor, {'name': 'retired',
                                    'at': stale.isoformat(timespec='milliseconds')
                                    .replace('+00:00', 'Z')})
    db.writer.execute(retention.prune, {'keep_days': 0})
    with db.read() as r:
        head = outbox.head(r)
    seen = []
    assert consumers.deliver(db, 'retired', lambda e: seen.append(e.seq) or 'ok') == 0
    assert seen == []
    with db.read() as r:
        assert consumers.cursor(r, 'retired') == head


def test_prune_refuses_an_empty_now_instead_of_reading_the_wall_clock(db):
    from archeus.infra.eventlog import retention
    with pytest.raises(ValueError):
        db.writer.execute(retention.prune, {'now': ''})


def test_a_done_callback_that_fails_is_said_on_the_status_line_and_does_not_end_the_tui():
    from archeus.cli._api import endpoints
    from archeus.cli.tui import screens as SC
    from v1.tui.test_acceptance import _StubApp

    def done(out, values):
        raise ValueError('a reply without the field the screen reads')
    app = _StubApp({endpoints.sync(): {'client': {'scopes': ['approve']}}})
    act = SC.Act('A', 'Approve', 'approve', lambda k, v: {}, ident='approve:x', done=done,
                 sent='Sent.')
    app.execute(act, {})
    text, _until, error = app.status
    assert error is True and 'could not' in text


def test_an_account_row_missing_a_required_field_is_skipped_and_counted():
    from archeus.cli.tui import screens as SC
    from claude_sessions import render
    from v1.tui.test_acceptance import _StubApp
    work = {'id': 'acc_1', 'label': 'work', 'harness_id': 'fake', 'auth_kind': 'api_key',
            'health': 'ok', 'resource_policy': None, 'why_not': 'policy_missing',
            'usage': None, 'consumers': [], 'ledger': {}}
    policy = {'priority': 1, 'allocation_pct': 50, 'reserve_pct': 10, 'brain_reserve_pct': 5,
              'fallback': 'none'}
    broken = {'id': 'acc_2', 'label': 'broken', 'harness_id': 'fake', 'auth_kind': 'api_key',
              'health': 'ok', 'resource_policy': policy, 'usage': None, 'ledger': {}}
    app = _StubApp({'/v1/harnesses': {'harnesses': []},
                    '/v1/accounts': {'accounts': [work, broken]}})
    doc = SC.Doc(app, 100)
    SC.resources_section(app, doc)
    text = '\n'.join(render.strip_ansi(x['text']) for x in doc.lines)
    assert 'work' in text and 'broken' not in text
    assert '1 rows could not be shown' in text
