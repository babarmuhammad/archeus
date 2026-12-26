"""tools/gen_ui.py reports a bad token on stderr even when the text is not cp1252."""

import importlib.util
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location('gen_ui', os.path.join(ROOT, 'tools', 'gen_ui.py'))
gen_ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen_ui)


def test_bad_token_key_outside_cp1252_is_reported_not_crashed(monkeypatch):
    bad = ["targets → is not a whole number: 'x'"]
    monkeypatch.setattr(gen_ui, 'outputs', lambda: ({}, bad))
    err = io.TextIOWrapper(io.BytesIO(), encoding='cp1252', errors='strict')
    monkeypatch.setattr(sys, 'stderr', err)
    assert gen_ui.main([]) == 1
