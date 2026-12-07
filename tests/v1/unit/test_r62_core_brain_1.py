"""T-3262 (PROPOSED-351-5): `describe()` skips a cited row that is no longer there.

`describe` (archeus/core/brain/intent.py:113-152) reads the row behind every handle the
ContextPackage cites and reaches straight through it, so one stale or pruned citation
raises `AttributeError: 'NoneType' object has no attribute 'entity'` and takes the whole
intent turn down with an unnamed 500. These tests pin what the store's own retention rule
asks for instead (`application/commands.py:370-372`: "Whatever is missing stays unknown,
so the guards that need it refuse: fail closed, never a vacuous pass"): a missing row
costs its handle — no line, and no fact, so `check` (`intent.py:192-196`) refuses anything
raised against that handle through the existing denial path.

Style and fixtures are copied, never imported, from the closest existing test: the `db`
fixture, the `_put` writer helper and the `_describe` package helper of
tests/v1/unit/test_gaps_core_brain_intent.py:341-370, and the row constructions of that
file's describe section. No model, no harness, no process, no network, no clock, no OS
call: the seeded database is in-process and `shorts` is a lambda, so the Windows
short-name probe is never reached and nothing here is platform-specific.
"""

import pytest

from archeus.core.brain import intent as brain
from archeus.core.domain import entities, ids
from archeus.core.domain.events import new_event
from archeus.core.domain.values import Ref
from archeus.core.homes import Homes
from archeus.infra.db import Database

WS = ids.GLOBAL_WORKSPACE
KN = 'knowledge_item'


@pytest.fixture
def db():
    d = Database.open()   # ARCHEUS_HOME is this test's own tmp_path (v1/conftest.py:34-40)
    yield d
    d.close()


def _put(db, *entities_):
    """Insert rows a phase would have written, as one writer command (the writer
    refuses a mutation with no event) — the helper of
    tests/v1/integration/test_graph_query.py:22."""
    def run(tx, **_):
        for x in entities_:
            tx.insert(x, actor=Ref('user_device', ids.new_id('principal')))
        tx.append(new_event('mission.updated', Ref('mission', ids.new_id('mission')),
                            Ref('user_device', ids.new_id('principal')), payload={},
                            workspace=WS))
    db.writer.execute(run, {})


def _describe(db, refs, homes=None, subject_id='none'):
    pkg = {'subject_id': subject_id, 'items': [
        {'ref': {'kind': k, 'id': i}, 'type': 'why-kind', 'reason': 'because'} for k, i in refs]}
    with db.read() as conn:
        return brain.describe(conn, pkg, homes if homes is not None else Homes())


def _reading(**kw):
    """A reading shaped the way `check` receives one (the shape of
    tests/v1/unit/test_gaps_core_brain_intent.py:74-81); override any field. A
    question whose claim cites `k1` is the quiet baseline: adding a citation of a
    handle `describe` dropped is then the only problem left to find."""
    d = {'kind': 'question', 'title': None, 'objective': None, 'target': None,
         'project': None, 'mentions': [], 'requirements': [], 'constraints': [],
         'ambiguities': [], 'conflicts': [], 'feedback': None,
         'answer': [{'text': 'the item says so', 'refs': ['k1']}], 'confidence': None}
    d.update(kw)
    return d


def _kn(db):
    """The one real knowledge item, as the pin at
    tests/v1/unit/test_gaps_core_brain_intent.py:373-378 builds and describes it."""
    kid = ids.new_id('knowledge_item')
    _put(db, entities.KnowledgeItem(id=kid, workspace_id=WS, type='DECISION', title='Use tabs',
                                    text='', state='CANDIDATE', source_kind='import'))
    return kid


def _missing(kind):
    """A handle-shaped id of `kind` that no row carries: what retention or a stale
    package leaves behind."""
    return ids.new_id(kind)


# ── 1. a citation whose row is gone costs that handle, not the turn ─────────
# source: intent.py:123,130,134,138,142,150 (six unguarded `rows.get(...).entity`)

def test_a_citation_whose_row_is_gone_is_left_out_rather_than_bringing_the_turn_down(db):
    """INFERRED before the fix, and it was red: `AttributeError: 'NoneType' object
    has no attribute 'entity'`. The surviving item is described exactly as the pin at
    test_gaps_core_brain_intent.py:378 expects, the dropped row leaves no line and no
    fact, and `check` then refuses the dropped handle."""
    kid = _kn(db)
    gone = _missing(KN)
    lines, facts = _describe(db, [(KN, kid), (KN, gone)])
    assert len(lines) == 1, lines
    assert lines == ['[k1] DECISION not confirmed (candidate): Use tabs'], lines
    assert list(facts) == ['k1'], facts
    # the dropped handle is not a fact, so it is not a legal citation (intent.py:192-196)
    conflict = brain.check(_reading(conflicts=[{'ref': 'k2', 'why': 'it says so'}]), facts)
    assert len(conflict) == 1 and conflict[0].startswith('conflicts[0].ref'), conflict
    assert 'k2' in conflict[0], conflict
    cited = brain.check(_reading(answer=[{'text': 'it does', 'refs': ['k2']}]), facts)
    assert cited == ["answer[0].refs: 'k2' is not a known handle"], cited


def test_a_package_that_cites_only_missing_rows_describes_nothing(db):
    """"Nothing to say" and "crashed" must be tellable apart: the empty package is
    the empty answer, not an exception. INFERRED red before the fix (AttributeError)."""
    lines, facts = _describe(db, [(KN, _missing(KN))])
    assert lines == [] and facts == {}


def test_a_row_that_is_there_is_still_described_as_before(db):
    """The control: the guard may drop unreadable rows and nothing else. Identical
    to the pin at test_gaps_core_brain_intent.py:377-381."""
    kid = _kn(db)
    lines, facts = _describe(db, [(KN, kid)])
    assert lines == ['[k1] DECISION not confirmed (candidate): Use tabs']
    assert facts['k1'] == {'kind': KN, 'id': kid, 'type': 'why-kind', 'reason': 'because',
                           'state': 'CANDIDATE', 'ktype': 'DECISION', 'source_kind': 'import'}


# ── 2. the same guard on the five other branches of the kind ladder ─────────
# source: intent.py:130 (mission), :134 (idea), :138 (project), :142 (message),
# :150 (meeting). Each branch is its own two-line guard, so each is pinned here.

_LETTER = {'mission': 'm', 'idea': 'i', 'project': 'p', 'message': 'u', 'meeting': 'g'}


def _seed(db, kind):
    """One real row of `kind` (the constructions of
    tests/v1/unit/test_gaps_core_brain_intent.py:415-450), written and returned by id."""
    id_ = ids.new_id(kind)
    if kind == 'mission':
        row = entities.Mission(id=id_, workspace_id=WS, title='Ship it',
                               objective='Finish the card', state='EXECUTING')
    elif kind == 'idea':
        row = entities.Idea(id=id_, workspace_id=WS, text='a thought', title='A digest',
                            state='CAPTURED')
    elif kind == 'project':
        row = entities.Project(id=id_, workspace_id=WS, name='Atlas', root_paths=())
    elif kind == 'message':
        conv = ids.new_id('conversation')
        _put(db, entities.Conversation(id=conv, kind='primary'))
        row = entities.Message(id=id_, conversation_id=conv, author='user',
                               text='tabs, never spaces')
    else:
        row = entities.Meeting(id=id_, workspace_id=WS, name='Weekly sync')
    _put(db, row)
    return id_


@pytest.mark.parametrize('kind', ['mission', 'idea', 'project', 'message', 'meeting'])
def test_a_readable_row_is_still_described_beside_a_citation_whose_row_is_gone(db, kind):
    """The readable row keeps its line and its fact whatever the kind; only the
    missing citation disappears. Before the fix every one of these five raised
    `AttributeError` (INFERRED from the same six unguarded look-ups)."""
    id_ = _seed(db, kind)
    lines, facts = _describe(db, [(kind, id_), (kind, _missing(kind))])
    assert list(facts) == [_LETTER[kind] + '1'], facts
    assert len(lines) == 1 and lines[0].startswith('[%s1] ' % _LETTER[kind]), lines
    assert facts[_LETTER[kind] + '1']['id'] == id_, facts
