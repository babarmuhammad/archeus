"""T-3290: a falsy non-list `Mission.success_criteria` must load as NO criteria on read.

The codec (`infra/db/rows.py:decode`) json-loads the body and calls `cls.from_dict`; the
shared coercion loop, the ONE slice this card touches, is `entities.py:126-133` (the
`for f in fields(self): # coerce what JSON flattens` loop of `Entity.__post_init__`).
That loop turns a stored `list` into a tuple and a stored `dict` into a `Ref`/`Action`,
and nothing else. A stored value that is falsy AND not a list — `0`, `None`, `''`, `{}`,
`False` — is left as it is, so the generic tuple guard right below it
(`entities.py:145-146`, `bad(f.name, 'is not a list')`) refuses it. The result:
`rows.get(conn, Mission, id)` raises ValueError on such a legacy row instead of reading
it as "no criteria" (owner Q109), and `rows.listed` merely skips it, which hides the
mission from listings altogether.

The fix is one DECODED-only branch added inside that same loop, after the existing
`list -> tuple` and `dict -> Ref`/`Action` branches:

    elif DECODED.get() and f.type is tuple and not isinstance(v, (list, tuple)) and not v:
        self._set(f.name, ())

It fires only on a read (`rows.decode` is what sets `entities.STORED` and
`entities.DECODED`; nothing here sets them by hand), so the write path keeps refusing a
falsy non-list through the generic guard, a truthy garbage value (`5`, `'nope'`) is not
touched and still reaches that guard, and the ordinary `list -> tuple` coercion is
untouched. Being in the shared loop, it covers the sibling tuple fields
(`requirements`, `constraints`) the same way: falsy on read means no entries.

Passing pins, green before AND after the fix: the write refusal
(`_mission(success_criteria=0)` / `=''`), the read refusal of a truthy non-list, and the
plain list round trip. Closest existing assertions, which pin other things and are not
copied here: tests/v1/unit/test_gaps_core_domain_entities_a.py:149-153 accepts a good
criteria tuple and refuses a bad ELEMENT (`'a success criterion is'`), and
tests/v1/unit/test_gaps27_core_entities_round2_b.py:135-136 refuses
`_mission(success_criteria=5)` on the WRITE half only.

Seam only: `rows.decode` on an in-memory record dict built from `Mission.to_dict()` with
synthetic ids and META keys alone (no promoted columns). No sqlite connection, no real
DB, no migration, no I/O, no clock, no process, no network. The `_mission` idiom is
copied from test_gaps_core_domain_entities_a.py rather than imported, so this file needs
no other test file and no queue order.

Sign: Qwen.
"""

import json

import pytest

from archeus.core.domain import entities, ids
from archeus.infra.db import rows

i = ids.new_id
WS = ids.GLOBAL_WORKSPACE
CRITERION = {'text': 'done', 'check': 'automatic', 'origin': 'explicit'}
#: falsy and not a list: what a legacy body can hold where a list belongs
FALSY_NOT_A_LIST = [0, None, '', {}, False]
FALSY_IDS = ['int-zero', 'none', 'empty-str', 'empty-dict', 'false']


def _mission(**kw):
    return entities.Mission(id=kw.pop('id', i('mission')), workspace_id=WS, title='T',
                            objective='O', **kw)


def _record(mission, **body_overrides):
    """A stored row for `rows.decode`: the body JSON of a valid mission with the named
    field overridden, plus the META keys only (no promoted columns)."""
    body = mission.to_dict()
    body.update(body_overrides)
    return {'body': json.dumps(body), 'version': 1, 'created_at': None, 'updated_at': None,
            'created_by': 'user_x', 'updated_by': 'user_x'}


def _read(**body_overrides):
    """Decode a mission that was written with ONE real criterion, its body carrying the
    override; the read path (`rows.decode` sets STORED and DECODED) is what runs."""
    return rows.decode(entities.Mission,
                       _record(_mission(success_criteria=(CRITERION,)), **body_overrides))


# ── the defect: entities.py:126-133 does not coerce a falsy non-list on read ──

@pytest.mark.xfail(strict=True,
                   reason='entities.py:126-133: a falsy non-list success_criteria on read '
                          'is not coerced to no criteria; Q109 read path missing')
@pytest.mark.parametrize('stored', FALSY_NOT_A_LIST, ids=FALSY_IDS)
def test_a_falsy_non_list_success_criteria_loads_as_no_criteria(stored):
    """rows.py:117-137 -> entities.py:126-133 -> entities.py:145-146: the loop leaves
    the falsy non-list alone, the generic tuple guard refuses it, so reading the row
    raises instead of reading it as no criteria (Q109)."""
    assert _read(success_criteria=stored).entity.success_criteria == ()


# ── passing pins: correct edges that must stay green before and after the fix ──

@pytest.mark.parametrize('stored', [0, ''], ids=['int-zero', 'empty-str'])
def test_a_write_still_refuses_a_falsy_non_list_success_criteria(stored):
    """entities.py:145-146 on the WRITE path (constructor, DECODED unset): the read-side
    leniency must not loosen this; a mission written with `0` as its criteria is a bug,
    and no mission gets stored that way. Mirrors the write half at
    test_gaps27_core_entities_round2_b.py:135-136 (`_mission(success_criteria=5)`)."""
    with pytest.raises(ValueError, match='is not a list'):
        _mission(success_criteria=stored)


@pytest.mark.parametrize('stored', [5, 'nope'], ids=['int-five', 'non-empty-str'])
def test_a_truthy_non_list_success_criteria_is_still_refused_on_read(stored):
    """Only a FALSY value is lenient: a stored `5` or `'nope'` is corruption, not an old
    way of saying "nothing", so the generic guard must still refuse it (and `listed`
    still skip it) rather than invent criteria out of it."""
    with pytest.raises(ValueError, match='is not a list'):
        _read(success_criteria=stored)


def test_a_stored_list_of_criteria_still_round_trips_as_a_tuple():
    """entities.py:127-128: the existing `list -> tuple` coercion is the untouched
    normal path — a body carrying one criterion loads as a one-element tuple."""
    assert _read(success_criteria=[CRITERION]).entity.success_criteria == (CRITERION,)
