"""T-1674: gap probes for claude_sessions/ccsettings.py at worktree tip pv20-fxe3.

Probes: the json kind refusing non-JSON and non-object text, a hand-broken
settings.json moved aside instead of erased, a settings.json that parses to a
list, an atomic write that fails midway, and read_all across accounts.

Already pinned, not repeated: failed save reported (test_gaps3_claude_sessions_ccsettings.py:94),
unknown key refused before I/O (:112), dotted read below a scalar block (:148),
json object passthrough (:237), int/enum/list/bool coercion and NaN (test_gaps7_claude_sessions_ccsettings.py),
sibling-preserving nested write (test_clientstate.py:325).

Seams: hooks._save is spied where a refusal must not save; events.record is
faked so the quarantine log writes nothing; os.replace is faked for the failed
atomic write. Every file lives under tmp_path.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

from harness import Sandbox  # noqa: E402
from claude_sessions import ccsettings, events, hooks  # noqa: E402


@pytest.fixture
def acct(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    d = tmp_path / 'cfg'
    d.mkdir()
    return d


def _no_save(monkeypatch):
    saves = []

    def save(payload, cfgdir=None):
        saves.append(cfgdir)
        return False
    monkeypatch.setattr(hooks, '_save', save)
    return saves


@pytest.mark.parametrize('text', ['{"coAuthoredBy": ', 'not json at all'])
def test_json_setting_refuses_text_that_does_not_parse(acct, monkeypatch, text):
    seed = json.dumps({'theme': 'x'})
    (acct / 'settings.json').write_text(seed, encoding='utf-8')
    saves = _no_save(monkeypatch)
    ok, msg = ccsettings.write('attribution', text, str(acct))
    assert ok is False
    assert msg.startswith('not valid JSON: ')
    assert saves == []
    assert (acct / 'settings.json').read_text(encoding='utf-8') == seed


@pytest.mark.parametrize('text', ['"just a string"', '42', 'null', 'true'])
def test_json_setting_refuses_a_scalar_that_parses(acct, monkeypatch, text):
    saves = _no_save(monkeypatch)
    ok, msg = ccsettings.write('env', text, str(acct))
    assert (ok, msg) == (False, 'expected a JSON object or array')
    assert saves == []


def test_hand_broken_settings_is_refused_and_left_byte_identical(acct, monkeypatch):
    broken = '{"theme": "dark", "hooks": {'
    (acct / 'settings.json').write_text(broken, encoding='utf-8')
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    ok, msg = ccsettings.write('effortLevel', 'high', str(acct))
    assert (ok, msg) == (False, 'settings.json could not be read; nothing was written')
    assert (acct / 'settings.json').read_text(encoding='utf-8') == broken
    assert not [p for p in acct.iterdir() if p.name.startswith('settings.json.corrupt-')]


def test_settings_that_parses_to_a_list_reads_as_empty_and_is_left_in_place(acct, monkeypatch):
    (acct / 'settings.json').write_text('["theme", "dark"]', encoding='utf-8')
    monkeypatch.setattr(events, 'record', lambda *a, **k: True)
    assert ccsettings.read(str(acct)) == {}
    assert (acct / 'settings.json').read_text(encoding='utf-8') == '["theme", "dark"]'
    assert not any(p.name.startswith('settings.json.corrupt-') for p in acct.iterdir())


def test_a_settings_write_that_fails_midway_keeps_the_old_file_and_no_temp(acct, monkeypatch):
    seed = json.dumps({'theme': 'old', 'permissions': {'deny': ['Bash(rm -rf *)']}}, indent=2)
    (acct / 'settings.json').write_text(seed, encoding='utf-8')

    def no_space(src, dst):
        raise OSError(28, 'No space left on device')
    monkeypatch.setattr(os, 'replace', no_space)
    ok, msg = ccsettings.write('theme', 'new', str(acct))
    assert (ok, msg) == (False, 'set theme')
    assert (acct / 'settings.json').read_text(encoding='utf-8') == seed
    assert list(acct.glob('*.tmp')) == []


def test_read_all_reports_each_account_on_its_own(tmp_path, monkeypatch):
    Sandbox(monkeypatch, tmp_path)
    a, b, c = tmp_path / 'a', tmp_path / 'b', tmp_path / 'c'
    for d in (a, b, c):
        d.mkdir()
    (a / 'settings.json').write_text(
        json.dumps({'effortLevel': 'high', 'model': 'opus', 'hooks': {}}), encoding='utf-8')
    (b / 'settings.json').write_text(json.dumps({'effortLevel': 'low'}), encoding='utf-8')
    monkeypatch.setattr(hooks, 'account_dirs',
                        lambda: [('default', str(a)), ('work', str(b)), ('fresh', str(c))])
    assert ccsettings.read_all() == {
        'default': {'effortLevel': 'high', 'model': 'opus'},
        'work': {'effortLevel': 'low'},
        'fresh': {},
    }
