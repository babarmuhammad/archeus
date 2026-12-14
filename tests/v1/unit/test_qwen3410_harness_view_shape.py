"""T-3410: one adapter's malformed capability object must not break the whole
snapshot (fyq1487 / P24, triage .collab/runs/triage-qwen-r73-1471.md row T-2728 J7).

`harness_view` guarded only the CALL `adapter.capabilities(None)`. Everything it
then does with the answer — `sorted(caps.capabilities)`, `list(caps.efforts)`,
`_models(caps)` — ran outside that guard, so an adapter that answers with an
object of the wrong shape raised out of `harness_view`, out of the snapshot
gatherer, and took every OTHER harness's row down with it. The comment on the
existing guard already promises that a failing capability probe keeps what
discover() answered; these tests hold the shaping to the same promise: the
harness stays in the snapshot as installed with no capabilities, and one line is
logged naming the harness id and the exception TYPE only (never its message,
which may hold a path).
"""

import logging
from types import SimpleNamespace

import pytest

from archeus.core.application import resources

HARNESS = 'malformed'
#: what a bad adapter must never get into the log: a path in the exception's own
#: message. Only the type name is allowed out.
SECRET = '/home/owner/.archeus/credentials/token-x'


class Adapter:
    """A scripted harness adapter: `discover()` says installed and at a version,
    `capabilities()` answers whatever shape the test hands it, or raises what the
    test hands it. Nothing else, and it never runs anything."""

    id = HARNESS

    def __init__(self, caps=None, raises=None):
        self.caps, self.raises = caps, raises

    def discover(self):
        return SimpleNamespace(installed=True, version='1.2.3')

    def capabilities(self, account):
        if self.raises is not None:
            raise self.raises
        return self.caps


def caps(**kw):
    """The five fields `harness_view` shapes. Every default is the empty answer
    of a harness that declares nothing, so each test bends exactly one field
    into the bad shape it is about to hand the shaping."""
    shape = {'capabilities': (), 'enforcement': None, 'structured_output': None,
             'efforts': (), 'models': ()}
    shape.update(kw)
    return SimpleNamespace(**shape)


def assert_keeps_discovery(out):
    """What the guard already promises for a probe that raises, and now promises
    for a shaping that cannot: discover()'s answer survives, the capability
    fields fall back to 'declares nothing'."""
    assert out['id'] == HARNESS
    assert out['installed'] is True
    assert out['installed_version'] == '1.2.3'
    assert out['capabilities'] == [] and out['efforts'] == [] and out['models'] == []
    assert out['enforcement'] is None and out['structured_output'] is None


def test_a_capability_list_that_is_none_keeps_the_harness_in_the_snapshot():
    """The trigger from the field, and the red case: `sorted(None)` is a
    TypeError raised outside the guard, so it escaped `harness_view` and killed
    the snapshot for every harness. The shaping belongs inside the same guard."""
    out = resources.harness_view(Adapter(caps=caps(capabilities=None)), False)
    assert_keeps_discovery(out)
    assert out['exempt'] is False


@pytest.mark.parametrize('field,bad', [
    ('capabilities', caps(capabilities=None)),          # sorted(None) -> TypeError
    ('capabilities', caps(capabilities=7)),             # sorted(7) -> TypeError
    ('efforts', caps(efforts=7)),                       # list(7) -> TypeError
    ('models', caps(models=None)),                      # for m in None -> TypeError
    ('models', caps(models=[3.5])),                     # 3.5 has no .id -> AttributeError
    ('models', caps(capabilities=('net',), efforts=('low',), models=None)),
    ('the whole object', SimpleNamespace()),            # nothing shaped is there
])
def test_any_field_the_shaping_cannot_read_falls_back_to_declaring_nothing(field, bad):
    """One adapter's wrong shape is that adapter's problem: the same five
    fallbacks for every field the shaping touches, including a bad last field
    behind fields that would have shaped fine."""
    out = resources.harness_view(Adapter(caps=bad), False)
    assert_keeps_discovery(out)


def test_a_capability_row_is_never_half_shaped():
    """Move the shaping back out of the guard, or fill the row field by field,
    and this is the test that says so: an answer that shapes four fields and
    trips on the fifth declares NOTHING, rather than leaving a row that claims
    a sandbox and a capability list no one proved."""
    out = resources.harness_view(Adapter(caps=caps(
        capabilities=('net', 'shell'), enforcement='sandbox', structured_output=True,
        efforts=('low',), models=None)), True)
    assert_keeps_discovery(out)
    assert out['exempt'] is True


def test_a_well_shaped_capability_object_is_still_shaped_exactly_as_before():
    """The fix must not soften the happy path: sorted capabilities, a version,
    a declared enforcement, a model list of both strings and model objects, and
    the key set of the row itself."""
    model = SimpleNamespace(id='m2', tier='high', context_window=200000,
                            efforts=('low', 'high'))
    good = caps(capabilities=('net', 'shell'), enforcement='sandbox', structured_output=True,
                efforts=('low',), models=('m1', model))
    assert resources.harness_view(Adapter(caps=good), True) == {
        'id': HARNESS, 'installed': True, 'installed_version': '1.2.3',
        'capabilities': ['net', 'shell'], 'enforcement': 'sandbox',
        'structured_output': True, 'efforts': ['low'],
        'models': [{'id': 'm1', 'tier': None, 'context_window': None},
                   {'id': 'm2', 'tier': 'high', 'context_window': 200000,
                    'efforts': ['low', 'high']}],
        'exempt': True, 'unprobed': False}


def test_a_malformed_shape_is_logged_once_by_harness_id_and_exception_type(caplog):
    """One line, through the module logger, naming the harness and the TYPE:
    enough to find the adapter in the log, nothing of what it said."""
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        out = resources.harness_view(Adapter(caps=caps(capabilities=None)), False)
    assert out['capabilities'] == []
    notes = [r for r in caplog.records if r.name == 'archeus.core']
    assert len(notes) == 1, caplog.text
    line = notes[0].getMessage()
    assert HARNESS in line and 'TypeError' in line
    assert 'NoneType' not in line            # the exception's own message, not quoted


def test_a_probe_that_raises_keeps_its_message_out_of_the_log(caplog):
    """The already-guarded case, held to the same logging rule: a crashing
    capabilities() may carry a path in its message, and the log must not repeat
    it. The row still keeps what discover() answered."""
    with caplog.at_level(logging.WARNING, logger='archeus.core'):
        out = resources.harness_view(Adapter(raises=RuntimeError(SECRET)), False)
    assert_keeps_discovery(out)
    notes = [r for r in caplog.records if r.name == 'archeus.core']
    assert len(notes) == 1, caplog.text
    line = notes[0].getMessage()
    assert HARNESS in line and 'RuntimeError' in line
    assert SECRET not in line and 'credentials' not in line
