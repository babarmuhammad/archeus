"""The clip manifest pins every download by sha256 and size (values from the approved run A-A0A-1206)."""
import importlib.util
import pathlib
import re

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("a0a_fetch", _ROOT / "tools" / "v2_research" / "a0a_fetch.py")
fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fetch)


def test_every_entry_with_a_url_has_sha256_and_size():
    entries = fetch.load()["entries"]
    with_url = [e for e in entries if e["url"]]
    assert with_url
    for e in with_url:
        assert re.fullmatch(r"[0-9a-f]{64}", e["sha256"] or ""), e["id"]
        assert isinstance(e["bytes"], int) and e["bytes"] > 0, e["id"]
