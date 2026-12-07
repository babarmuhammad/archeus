"""Tests for tools/v2_research/a0c_probe.py (V2-A0c shell probe skeleton). Stdlib only: no Qt import, no desktop."""
import importlib.util
import json
import pathlib
import sys
import types

import pytest

_PROBE = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0c_probe.py"
_spec = importlib.util.spec_from_file_location("a0c_probe", _PROBE)
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)

QT_PREFIXES = ("PyQt6", "PySide6", "PyQt5", "PySide2")


def _qt_loaded():
    return sorted(m for m in sys.modules if m.startswith(QT_PREFIXES))


class _Spec:
    def __init__(self, locations):
        self.submodule_search_locations = locations


def _patch_specs(monkeypatch, specs):
    monkeypatch.setattr(probe.importlib.util, "find_spec", lambda name, package=None: specs.get(name))


class _FakeKey:
    def __init__(self, values):
        self.values = values

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_winreg(pv=None, error=None):
    mod = types.SimpleNamespace(HKEY_LOCAL_MACHINE="HKLM", HKEY_CURRENT_USER="HKCU")

    def open_key(hive, path, *args, **kwargs):
        if error is not None:
            raise error
        if pv is None:
            raise FileNotFoundError(path)
        return _FakeKey({"pv": pv})

    mod.OpenKey = open_key
    mod.QueryValueEx = lambda key, name: (key.values[name], 1)
    return mod


@pytest.fixture
def no_qt(monkeypatch, tmp_path):
    _patch_specs(monkeypatch, {})
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg())
    return tmp_path


def test_facts_imports_no_qt_module_when_qt_is_findable(monkeypatch, tmp_path):
    (tmp_path / "QtWebEngineCore.pyd").write_bytes(b"")
    _patch_specs(monkeypatch, {"PyQt6": _Spec([str(tmp_path)]), "PySide6": _Spec([str(tmp_path)])})
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg())
    before = _qt_loaded()
    probe.facts()
    assert _qt_loaded() == before


def test_facts_qt_absent(no_qt):
    qt = probe.facts()["qt_modules"]
    assert qt == {"PySide6": False, "PyQt6": False, "QtWebEngine": False}


def test_facts_qt_present_with_webengine(monkeypatch, tmp_path):
    (tmp_path / "QtWebEngineCore.pyd").write_bytes(b"")
    _patch_specs(monkeypatch, {"PyQt6": _Spec([str(tmp_path)])})
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg())
    qt = probe.facts()["qt_modules"]
    assert qt == {"PySide6": False, "PyQt6": True, "QtWebEngine": True}


def test_facts_qt_present_without_webengine(monkeypatch, tmp_path):
    _patch_specs(monkeypatch, {"PySide6": _Spec([str(tmp_path)])})
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg())
    qt = probe.facts()["qt_modules"]
    assert qt == {"PySide6": True, "PyQt6": False, "QtWebEngine": False}


def test_facts_webview2_present(no_qt, monkeypatch):
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg(pv="120.0.2210.91"))
    assert probe.facts()["webview2_runtime"] == "120.0.2210.91"


def test_facts_webview2_absent_key_is_none(no_qt):
    assert probe.facts()["webview2_runtime"] is None


def test_facts_webview2_oserror_is_none(monkeypatch, no_qt):
    monkeypatch.setitem(sys.modules, "winreg", _fake_winreg(error=OSError("registry denied")))
    assert probe.facts()["webview2_runtime"] is None


def test_facts_webview2_no_winreg_is_none(monkeypatch, no_qt):
    monkeypatch.setitem(sys.modules, "winreg", None)
    assert probe.facts()["webview2_runtime"] is None


def test_facts_python_and_disk(no_qt):
    data = probe.facts()
    assert data["python"]["version"] == ".".join(map(str, sys.version_info[:3]))
    assert data["python"]["bits"] in (32, 64)
    assert isinstance(data["free_disk_gb"], float) and data["free_disk_gb"] > 0


def test_plan_has_five_probes_with_pass_fail_inconclusive(no_qt):
    plan = probe.plan()
    assert [p["id"] for p in plan] == ["Q1", "Q2", "Q3", "Q4", "Q5"]
    for item in plan:
        for key in ("probe", "measures", "pass", "fail", "inconclusive", "needs"):
            assert item[key], f"{item['id']} lacks {key}"


def test_main_prints_valid_json_and_exits_zero(no_qt, capsys):
    assert probe.main() == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {"facts", "plan"}
    assert len(data["plan"]) == 5
    assert "qt_modules" in data["facts"]


def test_free_disk_is_read_from_the_given_venv_path(no_qt, monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(probe.shutil, "disk_usage", lambda p: seen.append(p) or types.SimpleNamespace(free=2 ** 30))
    probe.facts(tmp_path / "scratch-venv")
    assert seen == [tmp_path]
