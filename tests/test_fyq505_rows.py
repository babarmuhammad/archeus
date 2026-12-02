"""Triage r59 rows G137 and G138 (mutation suites for the MXC broker and lifecycle).
Each test reads the mutant table only; no mutant is applied and no container is
launched."""

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _new_text(mod, mutant_id):
    (edits,) = [m[2] for m in mod.MUTATIONS if m[0] == mutant_id]
    assert len(edits) == 1
    return edits[0][2]


# ---- G137 tools/mutate_mxc_broker.py: L02 must not bind every interface ------

def test_g137_broker_mutant_l02_does_not_bind_all_interfaces():
    new = _new_text(_load('mutate_mxc_broker'), 'L02')
    assert '0.0.0.0' not in new


# ---- G138 tools/mutate_mxc_lifecycle.py: ML24 removes the binding, no None ----

def test_g138_lifecycle_mutant_ml24_drops_the_context_binding_not_none():
    new = _new_text(_load('mutate_mxc_lifecycle'), 'ML24')
    assert 'None' not in new
