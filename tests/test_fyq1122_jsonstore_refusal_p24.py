"""P24 fyq1122: a state file read without quarantine is never written over.

S3: load(quarantine=False) on a file that does not parse, or parses to the wrong
type, marks the path unreadable, so a later save() refuses instead of replacing it.
S2: Claude's settings.json is read without quarantine by the hooks writer, so a
half-written file is left byte-identical and the install is refused.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402
from harness import Sandbox  # noqa: E402
from claude_sessions import events, hooks, jsonstore  # noqa: E402


@pytest.fixture
def fresh_unreadable(monkeypatch):
    monkeypatch.setattr(jsonstore, 'unreadable', set())


@pytest.mark.parametrize('text', ['{"half": ', '[1, 2]'], ids=['truncated', 'wrong-type'])
def test_a_partial_read_without_quarantine_blocks_a_later_save(
        tmp_path, fresh_unreadable, text):
    p = tmp_path / 'external.json'
    p.write_text(text, encoding='utf-8')
    assert jsonstore.load(str(p), expect=dict, quarantine=False) == {}
    assert jsonstore.save(str(p), {'workers': {}}) is False
    assert p.read_text(encoding='utf-8') == text


def test_a_successful_read_after_a_partial_one_clears_the_refusal(tmp_path, fresh_unreadable):
    p = tmp_path / 'external.json'
    p.write_text('{"half": ', encoding='utf-8')
    jsonstore.load(str(p), expect=dict, quarantine=False)
    p.write_text('{"ok": 1}', encoding='utf-8')
    assert jsonstore.load(str(p), expect=dict, quarantine=False) == {'ok': 1}
    assert jsonstore.save(str(p), {'ok': 2}) is True


def test_a_truncated_settings_json_is_left_byte_identical_by_a_hook_install(
        monkeypatch, tmp_path, fresh_unreadable):
    Sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    d = tmp_path / 'acct'
    d.mkdir()
    settings = d / 'settings.json'
    original = (b'{"permissions": {"allow": ["keep-me"]}, "outputStyle": "x", '
                b'"hooks": {"Stop": [')
    settings.write_bytes(original)

    assert hooks.install_memory_hook(cfgdir=str(d)) is False
    assert settings.read_bytes() == original
    assert not [n for n in os.listdir(d) if '.corrupt-' in n]
