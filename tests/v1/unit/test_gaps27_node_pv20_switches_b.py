"""T-2176 (P20 probe, kind=test): archeus/node/pv20_switches.py, probed for fail-open paths.

The module reads no environment variable and no file. Its only live builder is
`activate_pv20` (archeus/core/pv20.py:149), which has no production caller, and the runtime
default is an all-closed bundle (archeus/core/runtime.py:566). So the reachable inputs are
the switch slot of a caller and the `default` a caller passes to `enabled`. No probe here
feeds a switch from env, file or API, and no strict xfail is recorded: no defect in the
module is reachable by a user, env var or file.

Pins (passing, correct behaviour not covered by test_gaps27_node_mxc_pins_schema_a.py):
- test_a_non_bundle_document_in_the_switch_slot_refuses (True, False, [], {}) — pv20_switches.py:23-26
- test_a_closed_bundle_beats_an_open_default — pv20_switches.py:29-32
- test_an_absent_bundle_returns_the_default_for_a_valid_name — pv20_switches.py:29-32
- test_a_validated_bundle_cannot_be_opened_in_place — pv20_switches.py:4-5, 17-20
- test_checked_hands_back_the_same_bundle_object — pv20_switches.py:23-26

Isolation: in-process only. No env, no file, no subprocess, no network. Nothing is written.
"""

from dataclasses import FrozenInstanceError, fields

import pytest

from archeus.node import pv20_switches
from archeus.node.pv20_switches import Pv20Switches

SWITCH_NAMES = [f.name for f in fields(Pv20Switches)]


# ── a JSON-shaped value in the switch slot is refused, never read as closed or open ──

@pytest.mark.parametrize('document', [True, False, [], {}])
def test_a_non_bundle_document_in_the_switch_slot_refuses(document):
    with pytest.raises(TypeError):
        pv20_switches.checked(document)
    with pytest.raises(TypeError):
        pv20_switches.enabled(document, 'native_run', True)


# ── precedence: a present bundle decides, the default only applies when the bundle is absent ──

@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_a_closed_bundle_beats_an_open_default(name):
    assert pv20_switches.enabled(Pv20Switches(), name, True) is False


@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_an_absent_bundle_returns_the_default_for_a_valid_name(name):
    assert pv20_switches.enabled(None, name, True) is True
    assert pv20_switches.enabled(None, name) is False


# ── a validated bundle cannot be opened in place after construction ──

@pytest.mark.parametrize('name', SWITCH_NAMES)
def test_a_validated_bundle_cannot_be_opened_in_place(name):
    bundle = Pv20Switches()
    with pytest.raises(FrozenInstanceError):
        setattr(bundle, name, True)
    assert pv20_switches.enabled(bundle, name, True) is False


# ── the gate hands back the bundle it checked, so readers see the validated object ──

def test_checked_hands_back_the_same_bundle_object():
    bundle = Pv20Switches()
    assert pv20_switches.checked(bundle) is bundle
