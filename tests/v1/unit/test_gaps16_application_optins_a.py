"""Gap probes for optins.py (digest re-approval PREMISE, branches, scope, pins).
Fake tx; no database, no clock."""

import dataclasses
from types import SimpleNamespace

import pytest

from archeus.core.application import authorization as A, lifecycle, optins
from archeus.core.domain import entities, ids
from archeus.core.domain.values import Ref
from archeus.infra.db import rows as rows_module

NOW = '2026-11-13T12:00:00+00:00'
DIGEST = 'a' * 64


def Row(entity, version=1):
    return SimpleNamespace(entity=entity, version=version, created_at=NOW, updated_at=NOW)


class FakeTx:

    def __init__(self, *rows):
        self.rows, self.calls, self.events = list(rows), [], []

    def get(self, cls, entity_id):
        self.calls.append(('get', cls))
        return next((r for r in self.rows
                     if isinstance(r.entity, cls) and r.entity.id == entity_id), None)

    def where(self, cls, **eq):
        self.calls.append(('where', cls))
        return [r for r in self.rows if isinstance(r.entity, cls) and all(
            getattr(r.entity, k, None) == v for k, v in eq.items())]

    def insert(self, entity, *, actor):
        self.calls.append(('insert', entity))
        row = Row(entity)
        self.rows.append(row)
        return row

    def update(self, cls, entity_id, fields, *, actor, expected_version=None):
        self.calls.append(('update', dict(fields)))
        row = self.get(cls, entity_id)
        new = Row(dataclasses.replace(row.entity, **fields), row.version + 1)
        self.rows[self.rows.index(row)] = new
        return new

    def append(self, event):
        self.calls.append(('append', event))
        self.events.append(event)

    def writes(self):
        return [c for c in self.calls if c[0] in ('insert', 'update', 'append')]


def project(pid=None, workspace=ids.GLOBAL_WORKSPACE):
    return entities.Project(id=pid or ids.new_id('project'), workspace_id=workspace, name='p')


def account(aid=None):
    return entities.Account(id=aid or ids.new_id('account'), harness_id='fake', label='A',
                            auth_kind='api_key')


def opt(owner, owner_id, name, *, kind='mcp', opted_in=True, digest=None, version=1):
    row = entities.OptIn(id=ids.new_id('opt_in'), kind=kind, name=name, opted_in=opted_in,
                         digest=digest, **{owner + '_id': owner_id})
    return Row(row, version)


def set_opt(tx, owner_id, *, opted_in=True, digest=None, expected_version=None,
            actor=None, kind='mcp', name='gh'):
    return optins.set_opt_in(tx, actor=actor or Ref('user_device', ids.new_id('principal')), owner_id=owner_id, kind=kind,
                             name=name, opted_in=opted_in, digest=digest,
                             expected_version=expected_version)


@pytest.mark.xfail(strict=True, reason=(
    "PREMISE, owner not ruled: optins.py:66 wipes the pinned digest on a digest-less "
    "re-approval (optins.py:61-68); docstring 43-44 says only a new digest changes the row"))
def test_digestless_reapproval_keeps_the_pinned_digest():
    """optins.py:66: a digest-less re-approval of a pinned row must keep the digest."""
    p = project()
    pinned = opt('project', p.id, 'gh', digest=DIGEST)
    tx = FakeTx(Row(p), pinned)
    set_opt(tx, p.id, opted_in=True, digest=None)
    assert tx.rows[-1].entity.digest == DIGEST


def test_same_pinned_digest_again_writes_nothing():
    """optins.py:61-64 the no-change branch: changed False, no insert, update or append."""
    p = project()
    tx = FakeTx(Row(p), opt('project', p.id, 'gh', digest=DIGEST))
    out = set_opt(tx, p.id, opted_in=True, digest=DIGEST)
    assert out['changed'] is False and tx.writes() == []


def test_stale_version_on_an_unchanged_pinned_row_raises_before_any_write():
    """optins.py:62-63 the version check runs before the no-change return."""
    p = project()
    tx = FakeTx(Row(p), opt('project', p.id, 'gh', digest=DIGEST, version=2))
    with pytest.raises(lifecycle.VersionConflict):
        set_opt(tx, p.id, opted_in=True, digest=DIGEST, expected_version=1)
    assert tx.writes() == []


def test_opt_out_of_a_never_opted_in_name_inserts_nothing():
    """optins.py:56-57 the opt-out of an absent row is write-free."""
    p = project()
    tx = FakeTx(Row(p))
    out = set_opt(tx, p.id, opted_in=False)
    assert out == {'opt_in': None, 'changed': False}
    assert tx.writes() == []


def test_opt_out_of_a_pinned_row_writes_only_the_flag():
    """optins.py:66: an opt-out writes the flag only, so the digest survives."""
    p = project()
    tx = FakeTx(Row(p), opt('project', p.id, 'gh', digest=DIGEST))
    set_opt(tx, p.id, opted_in=False)
    updates = [c[1] for c in tx.calls if c[0] == 'update']
    assert updates == [{'opted_in': False}]


def test_project_owner_event_scopes_to_its_workspace_and_project():
    ws = ids.new_id('workspace')
    """optins.py:70-71: the project scope carries workspace and project."""
    p = project(workspace=ws)
    tx = FakeTx(Row(p))
    set_opt(tx, p.id, opted_in=True, digest=DIGEST)
    ev = tx.events[-1]
    assert (ev.workspace, ev.project) == (ws, p.id)
    assert ev.payload['owner'] == 'project'


def test_account_owner_event_carries_no_scope():
    """optins.py:69-71: the account owner's event has no scope."""
    a = account()
    tx = FakeTx(Row(a))
    set_opt(tx, a.id, opted_in=True)
    ev = tx.events[-1]
    assert (ev.workspace, ev.project) == (ids.GLOBAL_WORKSPACE, None)
    assert ev.payload['owner'] == 'account'


def test_a_non_device_actor_is_refused_before_any_read():
    """optins.py:45-47 refused on actor.kind alone, before the owner is loaded."""
    p = project()
    tx = FakeTx(Row(p))
    with pytest.raises(A.NotPermitted):
        set_opt(tx, p.id, actor=Ref('agent', ids.new_id('principal')))
    assert tx.calls == []


@pytest.mark.parametrize('owner_kind, kind', [('account', 'mcp'), ('project', 'source')])
def test_a_digest_for_an_account_or_a_non_mcp_project_is_refused(owner_kind, kind):
    """optins.py:51-53 only a project MCP opt-in pins a digest."""
    row = account() if owner_kind == 'account' else project()
    tx = FakeTx(Row(row))
    with pytest.raises(ValueError, match='only a project MCP opt-in pins a digest'):
        set_opt(tx, row.id, digest=DIGEST, kind=kind)
    assert tx.writes() == []


def test_an_owner_id_that_is_neither_an_account_nor_a_project_raises():
    """optins.py:23-28 _owner has no branch for a foreign id prefix."""
    tx = FakeTx()
    with pytest.raises(ValueError, match='neither'):
        set_opt(tx, 'ws_' + 'c' * 26)


def _where(conn, cls, **eq):
    return [r for r in conn if all(getattr(r.entity, k, None) == v for k, v in eq.items())]


def test_applying_takes_only_this_accounts_and_projects_opted_in_rows(monkeypatch):
    """optins.py:86-92: exact owner ids, opted-in rows only, None project skipped."""
    monkeypatch.setattr(rows_module, 'where', _where)
    acc, other, prj = ids.new_id('account'), ids.new_id('account'), ids.new_id('project')
    conn = [opt('account', acc, 'mine'),
            opt('account', other, 'theirs'),
            opt('account', acc, 'off', opted_in=False),
            opt('project', prj, 'proj'),
            opt('project', ids.new_id('project'), 'elsewhere')]
    got = optins.effective(conn, account_id=acc, project_id=prj)
    assert got == (('account', 'mcp', 'mine'), ('project', 'mcp', 'proj'))
    assert optins.effective(conn, account_id=acc, project_id=None) == (
        ('account', 'mcp', 'mine'),)


def test_pins_drops_a_row_with_no_digest(monkeypatch):
    """optins.py:103-108: an opted-in row with digest None is absent from pins."""
    monkeypatch.setattr(rows_module, 'where', _where)
    prj = ids.new_id('project')
    conn = [opt('project', prj, 'old'), opt('project', prj, 'new', digest=DIGEST)]
    assert optins.pins(conn, account_id=None, project_id=prj) == (
        ('project', 'mcp', 'new', DIGEST),)
