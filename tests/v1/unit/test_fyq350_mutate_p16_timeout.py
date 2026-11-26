import contextlib
import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _load():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq350_mutate_p16', os.path.join(ROOT, 'tools', 'mutate_p16.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_timed_out_baseline_says_the_run_timed_out(monkeypatch):
    mod = _load()
    m11 = mod.mutate_p11
    monkeypatch.setattr(m11, 'tree_lock', lambda: contextlib.nullcontext())
    monkeypatch.setattr(m11, 'pick', lambda mutants, selected: [])
    monkeypatch.setattr(mod, '_run', lambda tests, fail_fast=False: (None, m11.TIMED_OUT))
    with pytest.raises(SystemExit, match='timed out'):
        mod.run()
