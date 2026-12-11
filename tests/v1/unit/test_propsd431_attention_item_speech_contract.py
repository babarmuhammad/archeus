"""T-3318 (V2-A3b · PV-15): the document an Attention item is, as a V2 client reads it aloud.

Every item the Attention endpoint returns is built in exactly one place, `_item`
(archeus/core/application/attention.py:53-58), by the seven arms of `attention()`
(:61-113), and the listing order is the `order` map and sort at :115-116. A V2-A3b
client speaks that document itself, so this pins it as the shipped builder writes it:
the eight base keys, `since` as the row's own stamp, the JSON-serialisability of the
extras each arm passes (:69-70, :98, :113), and the closed, total kind order.

Pure unit tests: rows are `SimpleNamespace` stand-ins (the style of
tests/v1/unit/test_v2_seams_pin.py:32), nothing is seeded, no connection is opened,
no DB, no network, no subprocess, and `attention.attention` is never called — the
arms are covered by reproducing their extras sets at `_item`, the only builder.
"""

import json
from types import SimpleNamespace

import pytest

from archeus.core.application import attention

#: The slots a spoken item must never be missing, whatever its kind (:55-58).
BASE = {'kind', 'ref', 'state', 'reason_code', 'reason', 'mission_id', 'project_id', 'since'}

#: The ref kind each arm names the row with (:66, :77, :89, :95, :100, :104, :108, :112).
REF_KIND = {'approval': 'approval', 'verification': 'verification', 'mission': 'mission',
            'knowledge': 'knowledge_item', 'drift': 'repository', 'automation': 'automation',
            'account': 'account'}

#: The extras the arms actually pass: approval (:69-70), the `no_resource` mission arm
#: (:98) and the LIMITED account arm (:113). Values are the plain JSON the columns hold.
ARMS_EXTRAS = ({'eligible': True, 'expires_at': '2999-01-01T00:00:00.000Z', 'step_up': False},
               {'unblock_at': '2026-12-04T00:00:00.000Z'},
               {'until': '2026-12-05T00:00:00.000Z'})


def _row(rid='r1', updated_at='2026-12-03T00:00:00Z'):
    """A read-row stand-in: `_item` reads only `row.entity.id` and `row.updated_at`."""
    return SimpleNamespace(entity=SimpleNamespace(id=rid), updated_at=updated_at)


def test_an_item_always_carries_the_eight_base_keys():
    """PV-15: the renderer reads eight slots, and `_item` always fills all eight."""
    row = _row()
    item = attention._item('approval', 'approval', row, 'PENDING', 'kind_code', 'why', 'm1', 'p1')
    assert len(BASE) == 8
    assert set(item) >= BASE


def test_since_is_the_rows_own_stamp_and_the_ref_names_the_row():
    """PV-15: "waiting since" is `row.updated_at` itself (:58), and `ref` is the row's
    own kind and id (:55) — the id a tap on the spoken item resolves to."""
    row = _row()
    item = attention._item('approval', 'approval', row, 'PENDING', 'kind_code', 'why', 'm1', 'p1')
    assert item['since'] is row.updated_at
    assert set(item['ref']) == {'kind', 'id'}
    assert item['ref']['kind'] == 'approval'
    assert item['ref']['id'] == 'r1'
    # two rows, two stamps: the builder never substitutes a shared "now" for the row's own
    other = _row(rid='r2', updated_at='2020-01-01T00:00:00Z')
    a = attention._item('approval', 'approval', row, 'PENDING', 'kind_code', 'why')
    b = attention._item('approval', 'approval', other, 'PENDING', 'kind_code', 'why')
    assert (a['since'], b['since']) == ('2026-12-03T00:00:00Z', '2020-01-01T00:00:00Z')


def test_the_reason_may_be_none_but_the_key_never_disappears():
    """PV-15: several arms hand `_item` a `None` reason (:79 when the state is not
    ERROR, :88-90 with no question, :95-97 when the route says nothing) — the slot is
    still there to speak from — and the account arm's reason codes (:22-24, used at
    :112) are usable non-empty strings, never a silent `None`."""
    row = _row()
    for kind, ref_kind in REF_KIND.items():
        item = attention._item(kind, ref_kind, row, 'STATE', 'code', None, 'm1', 'p1')
        assert 'reason' in item and item['reason'] is None
    for pair in attention.ACCOUNT:
        assert isinstance(pair, tuple) and len(pair) == 2
        health, code = pair
        assert isinstance(health, str) and health.strip()
        assert isinstance(code, str) and code.strip()


def test_every_arms_extras_are_additive_and_json_clean():
    """PV-15: the SSE/HTTP leg serialises the document and a voice client parses it, so
    every arm's extras (:69-70, :98, :113) must only ADD JSON-clean keys and leave the
    eight base slots intact — never an entity, a Row, a datetime or a set."""
    row = _row()
    for kind in attention.KINDS:
        item = attention._item(kind, REF_KIND[kind], row, 'STATE', 'code', 'why', 'm1', 'p1')
        assert set(item) >= BASE
        assert json.loads(json.dumps(item)) == item
    for extra in ARMS_EXTRAS:
        item = attention._item('approval', 'approval', row, 'PENDING', 'code', 'why',
                               'm1', 'p1', **extra)
        assert set(item) == BASE | set(extra)     # additive: nothing replaced, nothing lost
        assert item['ref'] == {'kind': 'approval', 'id': 'r1'}
        assert item['since'] is row.updated_at
        assert json.loads(json.dumps(item)) == item
        for key, value in item.items():
            json_native = (str, int, float, bool, list, dict)
            assert value is None or isinstance(value, json_native), (key, type(value))


def test_an_arm_cannot_shadow_an_item_slot():
    """PV-15: a future arm cannot quietly overwrite a base slot the renderer reads —
    `_item`'s own signature (:53-54) refuses one already passed positionally."""
    row = _row()
    with pytest.raises(TypeError):
        attention._item('drift', 'repository', row, 'DRIFTED', 'drifted', 'p', state='X')
    with pytest.raises(TypeError):
        attention._item('drift', 'repository', row, 'DRIFTED', 'drifted', 'p', kind='X')


@pytest.mark.xfail(strict=True,
                   reason="`since` is not a parameter of _item (archeus/core/application/"
                          "attention.py:53-54): a `since=` kwarg lands in **extra and "
                          "dict({... 'since': row.updated_at}, **extra) at :55-58 lets the "
                          "extra win, so the shipped builder accepts it and the item carries "
                          "since='X' instead of raising TypeError - kind/state are closed by "
                          "the signature, the stamp a voice client reads is not")
def test_an_arm_cannot_shadow_the_since_slot():
    """PV-15: the companion of the probe above — `since` is the one base slot an arm's
    extras could still overwrite, so it is pinned as RED exactly as the source stands."""
    row = _row()
    with pytest.raises(TypeError):
        attention._item('drift', 'repository', row, 'DRIFTED', 'drifted', 'p', since='X')


def test_the_kind_order_is_closed_and_total():
    """PV-15 (beyond S19's "tuple containing 'mission'"): the sort at :115-116 is keyed
    on `order[i['kind']]`, so every kind in KINDS must be in `order` (a missing one is a
    KeyError at sort time, not a mis-sort) and the listed order IS KINDS, approval first —
    what waits on the user most is what a "what's waiting?" prompt speaks."""
    kinds = attention.KINDS
    assert isinstance(kinds, tuple) and kinds
    assert all(isinstance(k, str) and k.strip() for k in kinds)
    assert len(set(kinds)) == len(kinds)                  # no kind listed twice
    order = {k: i for i, k in enumerate(kinds)}            # :115
    assert set(order) == set(kinds)
    # stamps and ids run against the kind order, so only the kind key can produce KINDS
    items = [attention._item(k, REF_KIND[k], _row(rid='r%d' % i,
                                                  updated_at='2026-12-0%dT00:00:00Z' % (9 - i)),
                             'STATE', 'code', 'why') for i, k in enumerate(kinds)]
    ordered = sorted(items, key=lambda i: (order[i['kind']], i['since'], i['ref']['id']))
    assert tuple(i['kind'] for i in ordered) == kinds
    assert ordered[0]['kind'] == 'approval'
