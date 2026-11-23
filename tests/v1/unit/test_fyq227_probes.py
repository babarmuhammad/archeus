"""Strict xfail probe (fyq227, owner question 272): tools/claude_tool_drift.py run with no
--home must refuse and start no Claude CLI. The owner's 23 Nov answer makes --home required.
"""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _load(name):
    spec = importlib.util.spec_from_file_location('fyq227_' + name, ROOT / 'tools' / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_no_home_argument_refuses_and_starts_no_cli(monkeypatch):
    mod = _load('claude_tool_drift')
    started = []
    monkeypatch.setattr(mod, 'check', lambda *a, **k: started.append((a, k)) or {'version': '1', 'drift': []})
    try:
        code = mod.main([])
    except SystemExit as exc:
        code = exc.code
    assert code == 2 and started == []
