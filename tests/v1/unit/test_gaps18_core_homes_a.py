"""T-1582: the home-path alternatives and scrub of archeus/core/homes.py, lines 131-200
(_short, _alts, _spellings, scrub_text). Made-up paths only: HOME and USERPROFILE point at
a fake home so expanduser never reads a real one. The drive and UNC alternatives are
case-insensitive on every OS, so the assertions do not depend on the platform.
"""

import os
import re
from types import SimpleNamespace

import pytest

from archeus.core import homes as H

FAKE_HOME = '/fakehome'


@pytest.fixture
def fake_home(monkeypatch):
    monkeypatch.setenv('HOME', FAKE_HOME)
    monkeypatch.setenv('USERPROFILE', FAKE_HOME)
    return FAKE_HOME


def probe_free(shorts=None):
    return H.Homes(shorts=shorts or (lambda p: None))


def matches(home, text, *, probe=True):
    alts = probe_free()._alts(home, probe=probe)
    return re.search('(?:%s)' % '|'.join(alts), text) is not None


def test_alts_drive_prefixes_match_only_their_drive():
    home = 'C:/Users/me'
    for text in ('C:/Users/me', '/C/Users/me', '/cygdrive/C/Users/me', '/mnt/C/Users/me',
                 '\\\\?\\C:\\Users\\me', 'file:///C:/Users/me', 'c:/users/me'):
        assert matches(home, text), text
    for text in ('D:/Users/me', '/D/Users/me', '/cygdrive/D/Users/me', 'file:///D:/Users/me'):
        assert not matches(home, text), text


def test_alts_unc_prefixes_escape_server_and_share():
    home = r'\\srv.local\my$share\dir'
    for text in (r'\\srv.local\my$share\dir', '//srv.local/my$share/dir',
                 'file://srv.local/my$share/dir', r'\\?\UNC\srv.local\my$share\dir'):
        assert matches(home, text), text
    assert not matches(home, r'\\srvXlocal\my$share\dir')
    assert not matches(home, r'\\srv.local\myXshare\dir')


def test_alts_tilde_needs_a_subpath(fake_home):
    assert not matches('~', '~')
    assert matches('~/proj', '~/proj')
    assert matches('~/proj', r'~\proj')
    assert matches('~/proj', FAKE_HOME + '/proj')
    assert not matches('~/a.b', '~/axb')


def test_alts_root_home_needs_a_separator():
    home = H.Homes(registered_homes=['C:\\'], shorts=lambda p: None).patterns[0]
    assert home.search('C:\\x').group(0) == 'C:'
    assert home.search('C:x') is None


def test_alts_probe_false_never_asks_the_shell():
    asked = []
    h = H.Homes(shorts=lambda p: asked.append(p))
    h._alts('C:/Users/me', probe=False)
    assert asked == []
    h._alts('C:/Users/me', probe=True)
    assert asked


def test_short_swallows_probe_errors():
    def boom(prefix):
        raise OSError('no shell')
    assert H.Homes(shorts=boom)._short('C:/Users') is None
    assert H.Homes(shorts=lambda p: None)._short('C:/x') is None
    assert H.Homes(shorts=lambda p: 'C:\\PROGRA~1\\USERNA~1')._short('C:/Users/me') == 'USERNA~1'


def test_spellings_order_and_dedup(fake_home):
    assert H._spellings('C:foo') == ['C:foo']
    assert H._spellings('  /fakehome/x  ') == ['/fakehome/x']
    assert H._spellings('~/proj') == ['~/proj', os.path.expanduser('~/proj')]
    rel = 'relative/dir'
    assert H._spellings(rel) == [rel, os.path.abspath(rel)]


def test_scrub_text_keys_before_patterns(monkeypatch):
    monkeypatch.setattr(H, 'public_account_id', lambda key: 'account:' + key.encode().hex())
    h = H.Homes(default_accounts=[
        ('claude_code', 'claude_code:/fakehome', '/fakehome'),
        ('claude_code', 'claude_code:/fakehome/work', '/fakehome/work')], shorts=lambda p: None)
    short_id = 'account:' + 'claude_code:/fakehome'.encode().hex()
    long_id = 'account:' + 'claude_code:/fakehome/work'.encode().hex()
    got = H.scrub_text('run claude_code:/fakehome/work/x and claude_code:/fakehome/y', h)
    assert got == 'run %s/x and %s/y' % (long_id, short_id)
    assert H.scrub_text('open /fakehome/z', h) == 'open %s/z' % H.REPLACEMENT


def test_scrub_text_passes_non_text_and_empty_through():
    h = SimpleNamespace(_key_rx=None, keys={}, patterns=[re.compile('x')])
    assert H.scrub_text(None, h) is None
    assert H.scrub_text(5, h) == 5
    assert H.scrub_text('', h) == ''
