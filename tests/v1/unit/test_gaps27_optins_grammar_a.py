"""Gap probes for optins.py and grammar.py, branches not pinned elsewhere.

optins.py (fake tx, no database):
  - pre-pin row re-approved with a digest gets pinned (optins.py:61, 66)
  - a new digest on a pinned row replaces the pin (optins.py:61, 66)
  - an opt-out of a pinned row: event carries the new version (optins.py:72-74)
  - a project MCP opt-out of an absent row refuses nothing and writes nothing,
    digest or not (optins.py:51-57)

grammar.py (real database, resolve reads one snapshot):
  - `don't use harness X` in a thread: ambiguous scope (grammar.py:123-133)
  - `remember that.` is no verb; a trailing dot goes, the lead-in goes (grammar.py:63-66)
  - `PAUSE   ALL!` is the all-scope verb (grammar.py:34, 137-138)
  - `use for M` names no resource and is the brain's (grammar.py:126-131)
  - `_FOR` splits at the first ` for `, so a mission titled `Ship for Bob` keeps its title (grammar.py:46, 126-133)
"""

import dataclasses
from types import SimpleNamespace

import pytest

from archeus.core.application import grammar, optins
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database, rows

NOW = '2026-11-13T12:00:00+00:00'
DIGEST_A = 'a' * 64
DIGEST_B = 'b' * 64


def Row(entity, version=1):
    return SimpleNamespace(entity=entity, version=version, created_at=NOW, updated_at=NOW)


class FakeTx:

    def __init__(self, *rows_):
        self.rows, self.calls, self.events = list(rows_), [], []

    def where(self, cls, **eq):
        return [r for r in self.rows if isinstance(r.entity, cls) and all(
            getattr(r.entity, k, None) == v for k, v in eq.items())]

    def get(self, cls, entity_id):
        return next((r for r in self.rows
                     if isinstance(r.entity, cls) and r.entity.id == entity_id), None)

    def insert(self, entity, *, actor):
        row = Row(entity)
        self.rows.append(row)
        self.calls.append(('insert', entity))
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


def project(workspace=ids.GLOBAL_WORKSPACE):
    return entities.Project(id=ids.new_id('project'), workspace_id=workspace, name='p')


def opt(owner_id, *, digest=None, opted_in=True, version=1):
    row = entities.OptIn(id=ids.new_id('opt_in'), kind='mcp', name='gh', opted_in=opted_in,
                         digest=digest, project_id=owner_id)
    return Row(row, version)


def set_opt(tx, owner_id, **kw):
    return optins.set_opt_in(tx, actor=Ref('user_device', ids.new_id('principal')),
                             owner_id=owner_id, kind='mcp', name='gh', **kw)


def test_a_pre_pin_row_re_approved_with_a_digest_gets_pinned():
    """optins.py:61 and 66: a row written before the pin has digest None, so a
    re-approval with a digest is a change: it writes that digest and reports it."""
    p = project()
    tx = FakeTx(Row(p), opt(p.id, digest=None))
    out = set_opt(tx, p.id, opted_in=True, digest=DIGEST_A)
    assert out['changed'] is True
    assert [c[1] for c in tx.calls if c[0] == 'update'] == [{'opted_in': True, 'digest': DIGEST_A}]
    assert tx.rows[-1].entity.digest == DIGEST_A


def test_a_new_digest_on_a_pinned_row_replaces_the_pin():
    """optins.py:61 and 66: a new approval (a new digest) is a change of the same
    row, and the update carries the new digest, not the old one."""
    p = project()
    tx = FakeTx(Row(p), opt(p.id, digest=DIGEST_A))
    out = set_opt(tx, p.id, opted_in=True, digest=DIGEST_B)
    assert out['changed'] is True
    assert [c[1] for c in tx.calls if c[0] == 'update'] == [{'opted_in': True, 'digest': DIGEST_B}]
    assert tx.rows[-1].entity.digest == DIGEST_B
    assert len([r for r in tx.rows if isinstance(r.entity, entities.OptIn)]) == 1


def test_an_opt_out_of_a_pinned_row_reports_its_new_version_in_the_event():
    """optins.py:72-74: the event payload carries the version after the update
    (2 here), the opt-out flag, and the project scope."""
    ws = ids.new_id('workspace')
    p = project(workspace=ws)
    tx = FakeTx(Row(p), opt(p.id, digest=DIGEST_A))
    set_opt(tx, p.id, opted_in=False)
    ev = tx.events[-1]
    assert ev.payload['version'] == 2
    assert ev.payload['opted_in'] is False
    assert (ev.workspace, ev.project) == (ws, p.id)


def test_a_project_mcp_opt_out_of_an_absent_row_writes_nothing_even_with_a_digest():
    """optins.py:51-57: a digest is allowed on a project MCP opt-in, and an
    opt-out of a row that was never opted in returns before any write."""
    p = project()
    tx = FakeTx(Row(p))
    out = set_opt(tx, p.id, opted_in=False, digest=DIGEST_A)
    assert out == {'opt_in': None, 'changed': False}
    assert tx.writes() == []


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


ACTOR = Ref('user_device', ids.new_id('principal'))
_SEED_EVENT = {'mission': 'mission.updated', 'account': 'account.registered'}


def _write(db, *new):
    def run(tx, **_):
        for e in new:
            tx.insert(e, actor=ACTOR)
        kind = type(new[0])._ID
        tx.append(new_event(_SEED_EVENT[kind], Ref(kind, new[0].id), ACTOR, payload={},
                            workspace=ids.GLOBAL_WORKSPACE))
    db.writer.execute(run, {})


def mission(title):
    return entities.Mission(id=ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                            title=title, objective='o', state='CREATED')


def account(label):
    return entities.Account(id=ids.new_id('account'), harness_id='claude_code', label=label,
                            auth_kind='api_key')


def resolve(db, text, **kw):
    with db.read() as conn:
        return grammar.resolve(conn, text, **kw)


def test_a_dont_use_harness_in_a_thread_is_the_ambiguous_scope(db):
    """grammar.py:123-133: `don't use <harness>` in a mission's thread takes the
    thread's mission with scope 'ambiguous', as `use` does."""
    m = mission('M')
    _write(db, m)
    assert resolve(db, "don't use harness fake", mission=m.id, harnesses=('fake',)) == (
        grammar.Control('dont_use', {'kind': 'mission', 'id': m.id},
                        {'resource': {'kind': 'harness', 'id': 'fake'}, 'scope': 'ambiguous'}))


def test_remember_that_with_a_trailing_dot_is_no_verb_and_the_lead_in_goes():
    """grammar.py:63-66: the trailing dot is stripped before the lead-in `that`
    is removed, so `remember that.` has nothing to remember, and `that` is only
    dropped as the first word."""
    assert grammar.parse('remember that.') is None
    assert grammar.parse('remember  that   tabs.') == grammar.Parsed('remember', 'tabs')


def test_the_all_scope_verb_is_case_and_spacing_blind(db):
    """grammar.py:34, 137-138: `PAUSE   ALL!` normalises to the pause_all verb
    (the arg is `ALL` after the `!` strip, and key() folds it)."""
    assert resolve(db, 'PAUSE   ALL!') == grammar.Control('pause_all', None, '')


def test_use_for_with_no_resource_name_is_the_brains(db):
    """grammar.py:126-131: `use for M` has no resource before `for` (_FOR needs
    leading whitespace), so the whole text is read as one name that resolves to
    nothing, and the brain takes it, even in a thread that has a mission."""
    m = mission('M')
    _write(db, m)
    assert resolve(db, 'use for M', mission=m.id) is None


def test_use_for_splits_at_the_first_for_so_a_mission_title_keeps_its_for(db):
    """grammar.py:46, 126-133: _FOR's first group is lazy, so the resource is
    the text before the first ` for ` and the mission is the rest, `Ship for Bob`."""
    a = account('A')
    m = mission('Ship for Bob')
    _write(db, a, m)
    with db.read() as conn:
        aid = next(r.entity.id for r in rows.where(conn, entities.Account)
                   if r.entity.label == 'A')
    assert resolve(db, 'use A for Ship for Bob') == grammar.Control(
        'use', {'kind': 'mission', 'id': m.id},
        {'resource': {'kind': 'account', 'id': aid}, 'scope': 'mission'})
