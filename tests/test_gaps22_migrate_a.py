"""T-1704 gap probes for claude_sessions/migrate.py.

Covers the hand-edited old settings file (wrong top-level shape, a non-string
account dir, a BOM, an empty file, CRLF, an accounts object instead of a list),
a BOM-prefixed CLAUDE.md through the sweep, and the stale env warning's name
boundary. Every location is faked under tmp_path.
"""

import json
import os

import pytest

from claude_sessions import config as _c
from claude_sessions import migrate


@pytest.fixture
def home(tmp_path, monkeypatch):
    base = tmp_path / 'home'
    base.mkdir()
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('USERPROFILE', str(tmp_path))
    monkeypatch.setattr(_c, 'settings_file', str(base / 'archeus.json'))
    old = base / 'claudectl.json'
    monkeypatch.setattr(migrate, 'OLD_SETTINGS', str(old))
    return base


def _default(home):
    return os.path.normpath(os.path.dirname(_c.settings_file))


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="migrate.py:297-298 calls .get on the parsed top level and "
                          "catches only OSError/ValueError, so a list top level raises; "
                          "config.load_settings avoids this via jsonstore.load(expect=dict)")
def test_a_top_level_list_in_the_old_settings_file_is_treated_as_no_accounts(home):
    (home / 'claudectl.json').write_text('[{"dir": "x"}]', encoding='utf-8')
    out = migrate._old_config_dirs()
    assert [os.path.normpath(p) for p in out] == [_default(home)]


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="migrate.py:302-303 passes a non-string account dir straight "
                          "to os.path.expanduser, which raises TypeError; the except at "
                          ":298 does not catch it, so one bad entry aborts the account list")
def test_a_non_string_account_dir_is_skipped_and_the_rest_still_found(home, tmp_path):
    good = str(tmp_path / 'acct-good')
    (home / 'claudectl.json').write_text(json.dumps({'accounts': [
        {'name': 'numeric', 'dir': 5},
        {'name': 'good', 'dir': good},
    ]}), encoding='utf-8')
    out = [os.path.normpath(p) for p in migrate._old_config_dirs()]
    assert os.path.normpath(good) in out
    assert _default(home) in out


@pytest.mark.xfail(strict=True,
                   reason="migrate.py:296 opens the old settings file as utf-8, not "
                          "utf-8-sig; the BOM makes json.load raise ValueError, which is "
                          "swallowed at :298, so every other account is silently skipped "
                          "and run() still closes its gate")
def test_a_bom_in_the_old_settings_file_does_not_hide_the_other_accounts(home, tmp_path):
    other = str(tmp_path / 'acct-other')
    body = json.dumps({'accounts': [{'name': 'other', 'dir': other}]})
    (home / 'claudectl.json').write_bytes(b'\xef\xbb\xbf' + body.encode('utf-8'))
    out = [os.path.normpath(p) for p in migrate._old_config_dirs()]
    assert os.path.normpath(other) in out


def test_an_empty_old_settings_file_leaves_only_the_default_account(home):
    (home / 'claudectl.json').write_bytes(b'')
    assert [os.path.normpath(p) for p in migrate._old_config_dirs()] == [_default(home)]


def test_a_crlf_old_settings_file_still_yields_every_account(home, tmp_path):
    other = str(tmp_path / 'acct-crlf')
    text = json.dumps({'accounts': [{'name': 'crlf', 'dir': other}]}, indent=2)
    (home / 'claudectl.json').write_bytes(text.replace('\n', '\r\n').encode('utf-8'))
    out = [os.path.normpath(p) for p in migrate._old_config_dirs()]
    assert os.path.normpath(other) in out


def test_an_accounts_object_instead_of_a_list_adds_no_accounts(home):
    (home / 'claudectl.json').write_text(
        json.dumps({'accounts': {'name': 'x', 'dir': '/nowhere'}}), encoding='utf-8')
    assert [os.path.normpath(p) for p in migrate._old_config_dirs()] == [_default(home)]


def test_a_bom_prefixed_claude_md_is_renamed_and_keeps_its_bom(home, tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    legacy = ('<!-- CLAUDECTL:MEMORY:START -->\n'
              'old memory\n'
              '<!-- CLAUDECTL:MEMORY:END -->\n')
    (proj / 'CLAUDE.md').write_bytes(b'\xef\xbb\xbf' + legacy.encode('utf-8'))
    fixed, failed = [], []
    migrate._sweep_claude_md(str(proj), fixed, failed)
    assert failed == []
    raw = (proj / 'CLAUDE.md').read_bytes()
    assert raw.startswith(b'\xef\xbb\xbf')
    text = raw.decode('utf-8')
    assert '<!-- ARCHEUS:MEMORY:START -->' in text
    assert 'CLAUDECTL' not in text


def test_the_env_warning_matches_the_prefix_and_not_a_lookalike(monkeypatch):
    for k in list(os.environ):
        if k.startswith('CLAUDECTL'):
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv('CLAUDECTLX_FOO', '1')
    monkeypatch.setenv('CLAUDECTL', '1')
    monkeypatch.setenv('OTHER_CLAUDECTL_A', '1')
    assert migrate.stale_env_warning() == ''
    monkeypatch.setenv('CLAUDECTL_DEBUG', '1')
    msg = migrate.stale_env_warning()
    assert 'CLAUDECTL_DEBUG is now ARCHEUS_DEBUG' in msg
    assert 'CLAUDECTLX_FOO' not in msg
