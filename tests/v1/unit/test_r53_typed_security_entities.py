"""Owner decision 106 (round 53): the security-bearing entity classes refuse a wrong-typed value
on new writes (ValueError naming the class and the field), and a stored row whose security
field has the wrong type decodes as refused: rows.listed skips and logs it, rows.get raises.
Classes whose every field is already checked (Principal, Device) are pinned here too."""

import json
import logging

import pytest

from archeus.core.domain import entities, ids, states
from archeus.core.domain.values import Ref
from archeus.infra.db import connection, migrate, rows

H = 'a' * 64
_TASK, _MISSION = ids.new_id('task'), ids.new_id('mission')
META = {'version': 1, 'created_at': '2026-11-17T10:00:00.000Z',
        'updated_at': '2026-11-17T10:00:00.000Z', 'created_by': 'x', 'updated_by': 'x'}

VALID = {
    'Approval': dict(id=ids.new_id('approval'), kind='route', subject=Ref('task', _TASK),
                     mission_id=_MISSION, task_id=_TASK, requested_by=ids.new_id('principal'),
                     action_hash=H, expires_at='2099-01-01T00:00:00.000Z'),
    'Execution': dict(id=ids.new_id('execution'), task_id=_TASK, mission_id=_MISSION),
    'Plan': dict(id=ids.new_id('plan'), mission_id=_MISSION),
    'PolicyRule': dict(id=ids.new_id('policy_rule'), scope_level='USER',
                       scope_ref=ids.new_id('principal'), action_class='mission.start',
                       decision='DENY'),
    'Principal': dict(id=ids.new_id('principal'), kind='user_device', scopes=()),
    'Device': dict(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                   name='laptop', platform='desktop'),
}

#: (class, field, wrong value): every field the owner's list needs typed and not yet checked
WRONG = [
    ('Approval', 'step_up', 'yes'),
    ('Approval', 'plan_version', '1'),
    ('Approval', 'policy_version', 3),
    ('Approval', 'expires_at', 5),
    ('Approval', 'presented', [1]),
    ('Execution', 'charged', 'no'),
    ('Execution', 'pid', '12'),
    ('Execution', 'hook_token_hash', 5),
    ('Execution', 'broker_token_hash', ['x']),
    ('Execution', 'started_at', 5),
    ('Plan', 'summary', 5),
    ('Plan', 'rollback', ['x']),
    ('PolicyRule', 'locked', 'no'),
    ('PolicyRule', 'note', 5),
    ('PolicyRule', 'scope_ref', 5),
    ('PolicyRule', 'retired_at', 5),
]
CLASSES = {c.__name__: c for c in (entities.Approval, entities.Execution, entities.Plan,
                                   entities.PolicyRule, entities.Principal, entities.Device)}


def _write(cls_name, **changes):
    data = dict(VALID[cls_name], **changes)
    return CLASSES[cls_name](**data)


@pytest.mark.parametrize('cls_name, field, value', WRONG,
                         ids=['%s.%s' % (c, f) for c, f, _ in WRONG])
def test_a_wrong_typed_value_is_refused_on_a_new_write(cls_name, field, value):
    with pytest.raises(ValueError) as err:
        _write(cls_name, **{field: value})
    assert cls_name in str(err.value) and field in str(err.value)


def test_a_valid_baseline_of_each_class_is_accepted():
    for cls_name in VALID:
        _write(cls_name)


def test_principal_and_device_refuse_wrong_types_already():
    for cls_name, field, value in [('Principal', 'kind', 5), ('Principal', 'scopes', 'user'),
                                   ('Device', 'name', 5), ('Device', 'origin', ['local'])]:
        with pytest.raises(ValueError):
            _write(cls_name, **{field: value})


def _body(cls_name, field, value):
    body = dict(VALID[cls_name])
    if cls_name == 'Approval':
        body['subject'] = {'kind': 'task', 'id': _TASK}
    body[field] = value
    if cls_name in ('Approval', 'Execution', 'Plan'):
        body.setdefault('state', states.initial(CLASSES[cls_name]._STATE[1]))
    return json.loads(json.dumps(body, default=lambda o: o.to_wire()
                                 if hasattr(o, 'to_wire') else str(o)))


def _db(tmp_path):
    conn = connection.connect(str(tmp_path / 'archeus.db'))
    migrate.migrate(conn)
    conn.execute('PRAGMA foreign_keys = OFF')
    return conn


def _seed(conn, cls, body, field):
    """A row whose wrong-typed field lives in the body only: a promoted TEXT column would
    turn an int into text on insert, and the wrong type would never reach decode."""
    table = rows.table(cls)
    values = {'id': body['id'], 'body': json.dumps(body), **META}
    cols = {r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)}
    values.update({c: body[c] for c in cols if c in body and c not in values and c != field})
    for r in conn.execute('PRAGMA table_info(%s)' % table):
        name, notnull, dflt = r[1], r[3], r[4]
        if name not in values and notnull and dflt is None and not r[5]:
            values[name] = 1 if r[2].upper() == 'INTEGER' else 'x'
    conn.execute('INSERT INTO %s (%s) VALUES (%s)' % (
        table, ', '.join(values), ', '.join('?' * len(values))), tuple(values.values()))


# Approval.expires_at is a NOT NULL TEXT column: the column holds the stored text and wins over
# the body, so a stored row cannot carry an int there (the new-write refusal covers it)
STORED_CASES = [c for c in WRONG if (c[0], c[1]) != ('Approval', 'expires_at')]


@pytest.mark.parametrize('cls_name, field, value', STORED_CASES,
                         ids=['%s.%s' % (c, f) for c, f, _ in STORED_CASES])
def test_a_stored_row_with_a_wrong_typed_field_is_skipped_by_listed_and_refused_by_get(
        cls_name, field, value, tmp_path, caplog):
    cls = CLASSES[cls_name]
    body = _body(cls_name, field, value)
    conn = _db(tmp_path)
    try:
        _seed(conn, cls, body, field)
        with pytest.raises(ValueError):
            rows.get(conn, cls, body['id'])
        with caplog.at_level(logging.WARNING, logger='archeus.core'):
            assert rows.listed(conn, cls) == []
        assert body['id'] in caplog.text
    finally:
        conn.close()
