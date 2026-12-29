"""fyq1798: Delete on one of two records of a conversation removes only that record
(Q485); a control device adds a conversation whose folder is in no project (Q490)."""

import os
import threading

import pytest

from archeus.core.application import sessions as S
from archeus.core.application.world import Conflict
from archeus.core.domain.values import Ref
from archeus.core.domain import ids

from v1.integration.test_execution_http import _post
from v1.integration.test_fyq1787_outside import x  # noqa: F401
from v1.integration.test_session_delete import (
    REF,
    USER,
    _ask,
    _closed,
    _delete,
    _file,
    _get,
    _row,
    _seed,
    _service,
    _sides,
    _stored,
    _transcript,
    db,  # noqa: F401
)
from v1.integration.test_sessions_http import core  # noqa: F401

KEPT = {'file': 'kept'}


def _two(db, tmp_path, ref=REF, **kw):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, ref + '.jsonl')
    a, b = (_row(cwd, ref, **kw) for _ in range(2))
    _seed(db, a, b)
    return mine, a, b


def test_one_of_two_records_goes_alone_and_the_last_one_takes_the_files(db, tmp_path):
    mine, a, b = _two(db, tmp_path)
    sides = _sides(mine)
    got = _ask(db, a)
    assert got['deleted_at'] and got['deleting_at'] is None and got['only_entry']
    assert mine.is_file() and all(p.exists() for p in sides)
    assert _stored(db, b).entity.deleted_at is None and _stored(db, b).version == 1
    # asked again, with its file there for the other record: nothing is removed
    again = _ask(db, a, version=_stored(db, a).version)
    assert again['deleted_at'] and mine.is_file()
    last = _ask(db, b)
    assert last['deleted_at'] and 'only_entry' not in last
    assert not mine.exists() and not any(p.exists() for p in sides)


@pytest.mark.parametrize('first', [0, 1])
def test_of_two_intents_one_takes_the_entry_and_the_other_the_file(db, tmp_path, first):
    _mine, a, b = _two(db, tmp_path)
    one, two = (a, b) if not first else (b, a)
    said = [db.writer.execute(S.request_delete, {
        'actor': USER, 'session_id': r.id, 'expected_version': 1}) for r in (one, two)]
    assert said[0].get('only_entry') and said[0]['deleted_at']
    assert not said[1].get('only_entry') and said[1]['deleting_at'] and not said[1]['deleted_at']


@pytest.mark.parametrize('_round', range(5))
def test_two_deletes_at_once_leave_no_file_and_no_record(db, tmp_path, _round):
    mine, a, b = _two(db, tmp_path)
    service, got, gate = _service(db), [], threading.Barrier(2)

    def go(row):
        gate.wait(10)
        got.append(_ask(db, row, service))
    threads = [threading.Thread(target=go, args=(r,)) for r in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert sorted(bool(g.get('only_entry')) for g in got) == [False, True], got
    assert all(g['deleted_at'] for g in got) and not mine.exists()


def test_a_confirmation_that_said_only_the_entry_never_removes_the_file(db, tmp_path):
    mine, a, b = _two(db, tmp_path)
    service = _service(db)
    assert service.delete(USER, session_id=a.id, expected_version=1,
                          only_entry=True)['only_entry']
    with pytest.raises(Conflict, match='would now remove the conversation'):
        service.delete(USER, session_id=b.id, expected_version=1, only_entry=True)
    assert mine.is_file() and _stored(db, b).entity.deleting_at is None
    assert service.delete(USER, session_id=b.id, expected_version=1)['deleted_at']
    assert not mine.exists()


def test_a_delete_left_at_its_intent_still_counts_as_another_record(db, tmp_path):
    cwd = tmp_path / 'work'
    mine = _transcript(tmp_path, cwd, REF + '.jsonl')
    a, b = _row(cwd, REF), _row(cwd, REF)
    _seed(db, b)
    db.writer.execute(S.request_delete, {'actor': USER, 'session_id': b.id,
                                         'expected_version': 1})     # then Core stopped
    _seed(db, a)
    service = _service(db)
    assert _ask(db, a, service)['only_entry'] and mine.is_file()
    service.system = Ref('system', ids.new_id('principal'))
    service._settle_interrupted()
    stuck = _stored(db, b)
    assert stuck.entity.deleted_at is None and stuck.entity.delete_error and mine.is_file()
    assert _ask(db, b, service, version=stuck.version)['deleted_at'] and not mine.exists()


def test_a_tool_whose_files_archeus_cannot_remove_still_drops_a_duplicate(db, tmp_path):
    a, b = (_row(tmp_path, 'abc', harness='pi') for _ in range(2))
    _seed(db, a, b)
    assert _ask(db, a)['only_entry']
    with pytest.raises(Conflict, match='archive'):
        _ask(db, b)


def test_over_http_the_record_says_beforehand_and_the_answer_says_after(core, tmp_path):
    s = _closed(core, tmp_path)
    assert _get(core, s['id'])['shared_conversation'] is False
    other = _post(core, '/v1/sessions', {'harness_id': 'fake_a', 'cwd': str(tmp_path),
                                         'provider_session_ref': s['provider_session_ref']})
    assert other.status == 200, other.body
    s = _get(core, s['id'])
    assert s['shared_conversation'] is True
    got = _delete(core, s, only_entry=True)
    assert got.status == 200 and got.json()['only_entry'] is True, got.body
    assert os.path.isfile(_file(s))
    assert _get(core, other.json()['id'])['shared_conversation'] is False
    events = [e for e in core.client().events(0) if e['type'] == 'session.deleted']
    assert [e['payload'] for e in events] == [KEPT]


def test_a_record_that_cannot_be_read_does_not_hide_the_others(db):
    from archeus.core.domain.events import new_event
    good, bad = _row('/work', REF), _row('/work', 'other')
    _seed(db, good, bad)

    def garble(tx, *, actor):
        tx.conn.execute('UPDATE sessions SET body = ? WHERE id = ?', ('{not json', bad.id))
        tx.append(new_event('session.state_changed', Ref('session', bad.id), actor, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(garble, {'actor': USER})
    with db.read() as conn:
        assert S.view(conn, good.id)['shared_conversation'] is False
        with pytest.raises(ValueError):
            S.view(conn, bad.id)


# ── Q490 ────────────────────────────────────────────────────────────────────

def test_control_adds_a_conversation_in_no_project_and_still_opens_nothing_there(x):  # noqa: F811
    loose = x.tmp / 'loose'
    loose.mkdir()
    x.make('abc', cwd=loose)
    token = x.token('observe', 'control')
    body = {'harness_id': 'claude_code', 'account_id': x.account, 'cwd': str(loose)}
    for extra in ({}, {'provider_session_ref': ''},
                  {'provider_session_ref': 'abc', 'launch': True},
                  {'launch': True}):
        r = _post(x.tc, '/v1/sessions', dict(body, **extra), token=token)
        assert r.status == 403 and r.json()['detail']['scope'] == 'admin', (extra, r.body)
    assert not x.tc.http('GET', '/v1/sessions').json()['sessions']
    r = x.add('abc', project=False, token=token)
    assert r.status == 200 and r.json()['project_id'] is None, r.body


def test_a_hand_over_outside_every_project_opens_a_session_so_it_needs_admin(x):  # noqa: F811
    loose = x.tmp / 'loose'
    loose.mkdir()
    x.make('abc', cwd=loose)
    x.make('def')
    token = x.token('observe', 'control')
    outside, inside = (x.add(ref, project=p, token=token).json()
                       for ref, p in (('abc', False), ('def', True)))
    assert (outside['project_id'], bool(inside['project_id'])) == (None, True)

    def hand_over(s, **kw):
        return _post(x.tc, '/v1/sessions/%s/handoff' % s['id'],
                     {'request_id': 'h-' + s['id'], 'harness_id': 'claude_code'}, **kw)
    r = hand_over(outside, token=token)
    assert r.status == 403 and r.json()['detail']['scope'] == 'admin', r.body
    assert len(x.tc.http('GET', '/v1/sessions').json()['sessions']) == 2
    assert hand_over(inside, token=token).status == 200
    assert hand_over(outside).status == 200
    assert hand_over({'id': 'ses_none'}, token=token).status == 404
