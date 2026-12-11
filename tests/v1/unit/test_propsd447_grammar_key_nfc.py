"""T-3347: what "the same title" means to the control grammar.

`grammar.key` (grammar.py:52-53) is the ONLY folder of a control verb's
object — mission titles (`_mission`), project names (`_project`), resource
names (`resource`) all pass through it — and its docstring contract is "the
exact title (case and spacing aside) of one open mission / one project".
Under a bare `casefold()` a combining sequence survives, so `cafe\u0301`
(e + U+0301, what an macOS client or a voice transcript hands back) and
`caf\u00e9` (U+00E9) are two different keys: one spelling resolves and the
other goes to the brain, and a title pair that differs only in normalisation
is two distinct missions. `knowledge.key` (knowledge.py:32) already composes
with NFC; the product must not have one rule for a title in the wiki and
another for a title obeyed as a command.

Style and seams identical to tests/v1/unit/test_gaps_core_application_
grammar.py: the real database on the test's own ARCHEUS_HOME, rows written
directly with the writer — `resolve` reads one snapshot and writes nothing,
so no command layer, no brain, no process, no network, no sleep, nothing
Windows-specific. The two spellings are built with unicodedata.normalize,
never as literals, so no editor's encoding can change them.
"""

import unicodedata

import pytest

from archeus.core.application import grammar
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.infra.db import Database

ACTOR = Ref('user_device', ids.new_id('principal'))

#: entity kind -> a registered event type whose subject kind matches, for the
#: writer's event audit (see `_note`)
_SEED_EVENT = {'mission': 'mission.updated', 'project': 'project.created',
               'account': 'account.registered'}


def _note(tx, kind, entity_id):
    """The writer's one-law audit (writer.py:441-443): a transaction that mutates
    must record an event. Seeding rows for a read-only parse is not a domain
    move, so the seed helper records one registered, subject-matching event per
    transaction (same device as tests/v1/unit/test_gaps_core_application_
    executions.py, which appends a `mission.updated` next to its seed rows)."""
    tx.append(new_event(_SEED_EVENT[kind], Ref(kind, entity_id),
                        ACTOR, payload={}, workspace=ids.GLOBAL_WORKSPACE))


@pytest.fixture
def db():
    d = Database.open()
    yield d
    d.close()


def _write(db, *new):
    def run(tx, **_):
        for e in new:
            tx.insert(e, actor=ACTOR)
        _note(tx, type(new[0])._ID, new[0].id)
    db.writer.execute(run, {})


def mission(title, state='CREATED', mid=None):
    return entities.Mission(id=mid or ids.new_id('mission'), workspace_id=ids.GLOBAL_WORKSPACE,
                            title=title, objective='o', state=state)


def project(name, state='ACTIVE', pid=None):
    return entities.Project(id=pid or ids.new_id('project'), workspace_id=ids.GLOBAL_WORKSPACE,
                            name=name, state=state)


def account(label, aid=None):
    return entities.Account(id=aid or ids.new_id('account'), harness_id='claude_code',
                            label=label, auth_kind='api_key')


def resolve(db, text, **kw):
    with db.read() as conn:
        return grammar.resolve(conn, text, **kw)


#: the same word `caf\u00e9` in the two normalisations, built at runtime so no
#: editor's encoding can change them (a decomposed `e + U+0301` and a composed
#: `U+00E9`; `key` must see them as one word)
_BASE = 'caf\u00e9'
NFD = unicodedata.normalize('NFD', _BASE)               # e + U+0301
NFC = unicodedata.normalize('NFC', _BASE)               # U+00E9


# ── RED: the pin ─────────────────────────────────────────────────────────────

def test_a_decomposed_and_a_composed_title_share_one_key():
    """grammar.py:52-53 — `key` is one casefold and one whitespace collapse, with
    no composition, so key(NFD) != key(NFC) while `knowledge.key`
    (knowledge.py:32, `' '.join(unicodedata.normalize('NFC',
    title.casefold()).split())`) already folds them to one. Today this is red:
    the two keys differ, which is the whole asymmetry of the bug."""
    assert grammar.key(NFD) == grammar.key(NFC)
    assert grammar.key(NFD) == grammar.key('caf\u00e9')


@pytest.mark.parametrize('stored, typed', [(NFC, NFD), (NFD, NFC)],
                         ids=['stored-composed-typed-decomposed',
                              'stored-decomposed-typed-composed'])
def test_a_reference_typed_in_the_other_normalisation_still_resolves(db, stored, typed):
    """grammar.py:89 (`_mission`: `key(m.title) == key(arg)`) through
    grammar.py:155-167 (the mission-verb branch). One direction is stored
    composed and typed decomposed — an macOS Notes title or a dictated
    reference (the V2 line leans on dictated input) — so `pause <typed>` must
    obey the mission stored as <stored>; the parametrization runs the mirror.
    Today both are None: the verb goes to the brain instead of being obeyed,
    and the user sees a chat reply where a control was asked for."""
    m = mission(stored)
    _write(db, m)
    assert resolve(db, 'pause ' + typed) == grammar.Control(
        'pause', {'kind': 'mission', 'id': m.id}, typed)


def test_a_title_that_differs_only_in_normalisation_is_one_title_and_stays_ambiguous(db):
    """grammar.py:83 (`_one`: matches == 1 or nothing) through grammar.py:89 —
    in the exact spirit of test_gaps_core_application_grammar.py:127-139
    ("an inverted `_one` would silently pick whichever was inserted first"):
    two live missions whose titles are the same word in the two
    normalisations are ONE title, so `pause caf\u00e9` is ambiguous and is the
    brain's. Today the two keys differ, exactly one mission matches, and the
    command is obeyed against an arbitrary one of the two — the probe that
    shows the bug is not cosmetic."""
    _write(db, mission(NFC), mission(NFD))
    assert resolve(db, 'pause ' + NFC) is None
    assert resolve(db, 'pause ' + NFD) is None


# ── GREEN controls: the fix must not move anything else ─────────────────────

def test_case_and_spacing_are_still_ignored(db):
    """grammar.py:52's whitespace collapse and `casefold()` stay as they are:
    the shapes the sibling file already proves (its :127-139) keep working —
    `pause ship   IT` resolves to the mission titled `Ship It`, and an
    unknown title is still the brain's. Green before and after."""
    m = mission('Ship It')
    _write(db, m)
    assert resolve(db, 'pause ship   IT') == grammar.Control(
        'pause', {'kind': 'mission', 'id': m.id}, 'ship IT')
    assert resolve(db, 'pause Something else') is None


def test_a_key_is_still_one_spaced_and_folded():
    """grammar.py:52-53 — composition must not re-introduce spaces, must not
    un-casefold, and must keep the Greek folding the existing grammar tests
    rely on (`\u03a9` -> `\u03c9`): `key('  \u00c9COLE  \u03a9  ')` is
    `'\u00e9cole \u03c9'` — one space, accents composed. Green before and after."""
    assert grammar.key('  \u00c9COLE  \u03a9  ') == '\u00e9cole \u03c9'


@pytest.mark.parametrize('stored, typed', [(NFC, NFD), (NFD, NFC)],
                         ids=['stored-composed-typed-decomposed',
                              'stored-decomposed-typed-composed'])
def test_the_project_and_the_use_for_reference_follow_the_same_key(db, stored, typed):
    """grammar.py:101 (`_project`: `key(p.name) == key(arg)`, reached by
    `status <project>`) and grammar.py:132-142 (`use <account> for <mission>`,
    whose `for` object resolves through `_mission`'s key at :89) — the probes
    that force the fix into `key` alone and not into the mission branch: a
    decomposed name resolves where the composed one is stored, and vice
    versa, on both the project path and the `use ... for ...` path.
    Today red on both directions and both paths."""
    p = project(stored)
    _write(db, p)
    assert resolve(db, 'status ' + typed) == grammar.Control(
        'status', {'kind': 'project', 'id': p.id}, typed)

    m = mission(stored)
    a = account('A')
    _write(db, m, a)
    assert resolve(db, 'use A for ' + typed) == grammar.Control(
        'use', {'kind': 'mission', 'id': m.id},
        {'resource': {'kind': 'account', 'id': a.id}, 'scope': 'mission'})
