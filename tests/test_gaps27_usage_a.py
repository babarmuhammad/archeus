"""T-1783: uncovered branches of claude_sessions/usage.py (tip after f483f87b).

Probes, highest risk first. Source lines are those of usage.py as read on this branch.

  1. usage.py:179 + :96  _poll_account: a 200 whose JSON body is not an object (a list)
     makes _spend_of call .get on it, and the AttributeError escapes the poller. Strict
     xfail: the escape is not inside the try at :165-169, so the poller thread dies.
  2. usage.py:174 + :90  _poll_account: a claudeAiOauth block that is a string makes
     account_meta call .get on it, outside any try. Strict xfail, same escape.
  3. usage.py:55         _creds: a .credentials.json saved with a UTF-8 byte-order mark
     (Windows PowerShell 5.1 Set-Content -Encoding utf8) reads as no login. Strict xfail:
     open uses encoding='utf-8', so the BOM stays in the text and json.load fails.
  4. usage.py:53-58      _creds and the readers above: a credentials path that is a
     directory degrades to no login instead of raising.
  5. usage.py:270-276    _fmt_reset: a reset inside the same local day shows HH:MM, one
     past local midnight shows 'Www HH:MM'.
  6. usage.py:270-272    _fmt_reset: a trailing Z equals the +00:00 form; None and garbage
     answer '?'.
  7. usage.py:287-309    _window_label and _limit_label: weekly_scoped without a model name,
     a non-dict scope, legacy keys and the 8-character fallback.
  8. usage.py:414        _one_account_line shows at most four windows.

Seams: tmp_path for every credentials directory, urllib.request.urlopen replaced by a
recording fake, usage._c.log replaced by a stub, usage module state reset per test, and
a frozen clock (a datetime subclass) for the day-boundary probe. No real home, credential
file, log file, socket or thread is touched. Tokens and emails are invented.
"""

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

import pytest

from claude_sessions import usage as u

TOKEN = 'invent.ed-access-token'
FUTURE_MS = 4102444800000


class _Resp:
    def __init__(self, body):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _Log:
    def __init__(self):
        self.calls = []

    def exception(self, msg, *args, **kwargs):
        self.calls.append(msg)


def _write_creds(cfgdir, raw):
    os.makedirs(cfgdir, exist_ok=True)
    path = os.path.join(cfgdir, '.credentials.json')
    with open(path, 'wb') as f:
        f.write(raw)
    return cfgdir


def _oauth_bytes(oauth):
    return json.dumps({'claudeAiOauth': oauth}).encode('utf-8')


def _poller(monkeypatch, body):
    monkeypatch.setattr(u, '_acct_state', {})
    monkeypatch.setattr(u, '_data', None)
    monkeypatch.setattr(u, '_ready', False)
    monkeypatch.setattr(u.urllib.request, 'urlopen', lambda req, timeout=None: _Resp(body))
    log = _Log()
    monkeypatch.setattr(u._c, 'log', log)
    return log


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: usage.py:179 calls _spend_of (usage.py:96) on a non-object body, outside the try at usage.py:165-169')
def test_poller_survives_a_200_whose_body_is_not_an_object(tmp_path, monkeypatch):
    """usage.py:179 calls _spend_of (:96) on the body. A JSON list has no .get, so
    the AttributeError leaves _poll_account and kills the background thread. The
    poller must record the account and return normally."""
    cfg = _write_creds(str(tmp_path / 'acct'), _oauth_bytes(
        {'accessToken': TOKEN, 'expiresAt': FUTURE_MS}))
    _poller(monkeypatch, b'[1, 2]')
    u._poll_account('acct', cfg, '')
    assert cfg in u._acct_state


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: usage.py:174 calls account_meta (usage.py:90) on a string claudeAiOauth, outside the try at usage.py:165-169')
def test_poller_survives_a_credentials_block_that_is_a_string(tmp_path, monkeypatch):
    """usage.py:174 calls account_meta (:89-90) on claudeAiOauth, which here is a
    string. account_meta runs outside the try at :165-169, so its AttributeError
    escapes _poll_account. The poller must record the account and return normally."""
    cfg = _write_creds(str(tmp_path / 'acct'), b'{"claudeAiOauth": "oops"}')
    _poller(monkeypatch, b'{}')
    u._poll_account('acct', cfg, '')
    assert cfg in u._acct_state


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: usage.py:55 opens credentials with encoding=utf-8, so a BOM makes json.load fail and _creds (usage.py:57-58) returns {}')
def test_a_credentials_file_saved_with_a_byte_order_mark_still_gives_its_token(tmp_path):
    """usage.py:55 opens with encoding='utf-8', so a BOM stays in the text and
    json.load fails, which _creds turns into {} (no login). PowerShell 5.1
    Set-Content -Encoding utf8 writes this BOM, so a hand-saved login reads as
    logged out with no message."""
    raw = b'\xef\xbb\xbf' + _oauth_bytes({'accessToken': TOKEN})
    cfg = _write_creds(str(tmp_path / 'bom'), raw)
    assert u._read_token(cfg) == TOKEN


def test_a_credentials_path_that_is_a_directory_is_no_login_not_an_error(tmp_path):
    """usage.py:53-58: open() on a directory raises, and _creds answers {} for it.
    The token reads as absent and the expiry as not expired (usage.py:68-72)."""
    cfg = str(tmp_path / 'dirty')
    os.makedirs(os.path.join(cfg, '.credentials.json'))
    assert u._creds(cfg) == {}
    assert u._read_token(cfg) is None
    assert u._token_expired(cfg) is False
    assert u._account_email(cfg) == ''


@pytest.fixture
def frozen_now(monkeypatch):
    """Pin usage.datetime.now() to 23:30 local on 2026-11-14."""
    now = datetime(2026, 11, 14, 23, 30).astimezone()

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return now.astimezone(tz)

    monkeypatch.setattr(u, 'datetime', Frozen)
    return now


def test_a_reset_later_today_shows_a_clock_time_and_one_past_midnight_shows_the_weekday(frozen_now):
    """usage.py:275 vs :276. 10 minutes on is the same local day; 40 minutes on is
    past local midnight, so the weekday is shown."""
    same_day = (frozen_now + timedelta(minutes=10)).isoformat()
    next_day = (frozen_now + timedelta(minutes=40))
    assert u._fmt_reset(same_day) == '23:40'
    assert u._fmt_reset(next_day.isoformat()) == next_day.strftime('%a %H:%M')


def test_fmt_reset_reads_a_z_suffix_like_an_explicit_utc_offset_and_refuses_garbage(frozen_now):
    """usage.py:270 rewrites Z to +00:00 before parsing. None and text that is not a
    timestamp fall to the '?' answer at :272."""
    assert u._fmt_reset('2026-11-14T10:00:00Z') == u._fmt_reset('2026-11-14T10:00:00+00:00')
    assert u._fmt_reset('2026-11-14T10:00:00Z') == \
        datetime(2026, 11, 14, 10, 0, tzinfo=timezone.utc).astimezone().strftime('%H:%M')
    assert u._fmt_reset(None) == '?'
    assert u._fmt_reset('next tuesday') == '?'


def test_window_and_limit_labels_fall_back_in_order():
    """usage.py:287-293 and :296-309. A weekly_scoped row without a model name is
    'wk-model'; a model name wins over the kind; a non-dict scope is ignored; an
    unknown kind is cut to eight characters."""
    assert u._window_label('seven_day_opus') == 'weekly'
    assert u._window_label('extra_usage_window') == 'extra_us'
    assert u._limit_label({'kind': 'weekly_scoped'}) == 'wk-model'
    assert u._limit_label({'kind': 'weekly_scoped',
                           'scope': {'model': {'display_name': 'Fable'}}}) == 'Fable'
    assert u._limit_label({'kind': 'weekly_all', 'scope': 'not-a-dict'}) == 'weekly'
    assert u._limit_label({'group': 'session'}) == 'session'
    assert u._limit_label({'kind': 'opus_thing'}) == 'opus_thi'


def test_one_account_line_shows_at_most_four_windows():
    """usage.py:414 takes windows[:4]. A fifth window is dropped from the banner."""
    windows = [(f'w{i}', 10.0 * i, None) for i in range(5)]
    line = u._one_account_line(windows)
    for i in range(4):
        assert f'w{i}' in line
    assert 'w4' not in line
