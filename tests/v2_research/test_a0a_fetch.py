"""Tests for tools/v2_research/a0a_fetch.py (V2-A0a clip fetch skeleton). No network, no downloads."""
import importlib.util
import pathlib
import re
import sys

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_FETCH = _ROOT / "tools" / "v2_research" / "a0a_fetch.py"
_MANIFEST = _ROOT / "tools" / "v2_research" / "a0a_clips.json"
_NET_MODULES = ("urllib", "http", "socket", "requests")


def _import_fetch():
    spec = importlib.util.spec_from_file_location("a0a_fetch", _FETCH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_import_adds_no_network_module():
    before = {m for m in _NET_MODULES if m in sys.modules}
    _import_fetch()
    after = {m for m in _NET_MODULES if m in sys.modules}
    assert after - before == set()


def test_source_has_no_network_import():
    src = _FETCH.read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from)\s+(urllib|http|socket|requests)\b", src, re.M)


def test_manifest_loads_and_every_entry_has_licence():
    fetch = _import_fetch()
    manifest = fetch.load(_MANIFEST)
    entries = manifest["entries"]
    assert entries
    for e in entries:
        assert e["licence"].strip(), e["id"]
        assert e["attribution"].strip(), e["id"]
        assert e["sha256"] is None, e["id"]


def test_plan_lists_every_entry_under_dest():
    fetch = _import_fetch()
    plan = fetch.plan(pathlib.PurePosixPath("clips"))
    assert len(plan["items"]) == len(fetch.load()["entries"])
    for item in plan["items"]:
        assert str(item["dest"]).replace("\\", "/").startswith("clips/")


@pytest.mark.parametrize("bad", [
    "../escape.wav",
    "clips/../../escape.wav",
    "/abs/escape.wav",
    "\\abs\\escape.wav",
    "C:/escape.wav",
    "C:escape.wav",
    "clips\\..\\escape.wav",
])
def test_bad_target_path_is_refused(tmp_path, bad):
    fetch = _import_fetch()
    entry = {"id": "x", "corpus": "x", "language": "en", "condition": "clean", "kind": "archive",
             "url": "https://example.invalid/x", "file": "x.tar.gz", "bytes": None,
             "licence": "CC BY 4.0", "attribution": "x", "target": bad, "clips_wanted": 1,
             "selection": "x", "selection_status": "PROPOSED", "sha256": None}
    path = tmp_path / "m.json"
    import json
    path.write_text(json.dumps({"entries": [entry]}), encoding="utf-8")
    with pytest.raises(ValueError, match="target"):
        fetch.load(path)


def test_main_without_approval_exits_2_and_touches_no_file(tmp_path, monkeypatch, capsys):
    fetch = _import_fetch()
    monkeypatch.chdir(tmp_path)
    rc = fetch.main([])
    assert rc == 2
    assert list(tmp_path.iterdir()) == []
    assert "approv" in (capsys.readouterr().err).lower()


def test_main_with_approval_still_does_nothing(tmp_path, monkeypatch, capsys):
    fetch = _import_fetch()
    monkeypatch.chdir(tmp_path)
    rc = fetch.main(["--approved"])
    out = capsys.readouterr()
    assert rc == 2
    assert "download step not built: needs owner approval A0a-clips" in out.out + out.err
    assert list(tmp_path.iterdir()) == []
