"""T-1847 · gap probes for claude_sessions/usage.py: payloads of the wrong shape or
type (spend, account, limit scope), corrupt credentials, reset stamps at local
midnight and at odd dates, a stale window after a failed poll, wrong-typed account
state, and whether the token ever reaches a log, an error, the account state or the
request URL.

Source leaned on: usage.py:53-58 (_creds), 62-63 (_read_token), 76-85 (_account_email),
88-92 (account_meta), 95-107 (_spend_of), 125-155 (fetch_usage), 158-190 (_poll_account),
248-266 (windows_snapshot), 269-278 (_fmt_reset), 298-311 (_limit_label), 314-355
(_extract_windows).

Every HTTP call goes through a fake urlopen, every credentials file is written under
tmp_path, usage._c.log is a recording stub and the module's account state is reset per
test. Nothing calls usage_status_line or refresh_now, which would arm the poller thread.
The clock is a datetime subclass. Tokens and account labels are invented.

Not probed here: the BOM case (already pinned in tests/test_gaps27_usage_a.py), and a DST
transition, because Windows has no time.tzset to move the process zone. The midnight probe
is zone-independent since both sides of the comparison use the machine zone.
"""

import io
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime

import pytest

from claude_sessions import usage as u

TOKEN = 'invented-access-token-t1847'
FUTURE_MS = 4102444800000
OK_BODY = b'{"limits": [{"kind": "session", "percent": 12, "resets_at": null}]}'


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

    def __getattr__(self, name):
        return lambda *a, **k: self.calls.append((name, a, k))


class _Clock(datetime):
    frozen = None

    @classmethod
    def now(cls, tz=None):
        return cls.frozen.astimezone(tz) if tz else cls.frozen.replace(tzinfo=None)


@pytest.fixture
def state(monkeypatch):
    monkeypatch.setattr(u, '_acct_state', {})
    monkeypatch.setattr(u, '_data', None)
    monkeypatch.setattr(u, '_ready', False)
    log = _Log()
    monkeypatch.setattr(u._c, 'log', log)
    return log


@pytest.fixture
def net(monkeypatch):
    box = {'calls': [], 'answer': OK_BODY}

    def fake_urlopen(req, timeout=None):
        box['calls'].append(req)
        ans = box['answer']
        if isinstance(ans, BaseException):
            raise ans
        return _Resp(ans)

    monkeypatch.setattr(urllib.request, 'urlopen', fake_urlopen)
    return box


def _oauth(**extra):
    block = {'accessToken': TOKEN, 'expiresAt': FUTURE_MS,
             'subscriptionType': 'max', 'rateLimitTier': 'invented_tier'}
    block.update(extra)
    return block


def _home(tmp_path, name, oauth):
    d = tmp_path / name
    d.mkdir()
    (d / '.credentials.json').write_text(json.dumps({'claudeAiOauth': oauth}), encoding='utf-8')
    return str(d)


def _http(code, body=b''):
    return urllib.error.HTTPError('https://fake.invalid/usage', code, 'fake', {}, io.BytesIO(body))


def _poll(d, name='acct'):
    u._acct_state.setdefault(d, {}).pop('retry_at', None)
    u._poll_account(name, d, os.path.normcase(os.path.abspath(d)))


@pytest.mark.xfail(strict=True, raises=ZeroDivisionError,
                   reason='defect: usage.py:103-104 divides by 10 ** exponent; an exponent of '
                          '-400 makes the divisor 0.0 and :104 catches only TypeError/ValueError, '
                          'so the error leaves _poll_account from :181 with no try around it')
def test_a_spend_exponent_below_minus_308_escapes_the_poll_as_a_zero_division(tmp_path, state, net):
    """usage.py:103 `(used.get('amount_minor') or 0) / (10 ** exp)`. 10 ** -400 underflows
    to 0.0, so the division raises ZeroDivisionError. The except at :104 names TypeError
    and ValueError only. _poll_account (:158-190) sets the data at :180, then calls
    _spend_of at :181 outside any try, so a 200 answer kills the caller. Strict xfail:
    a poll answer must never raise past the poller."""
    d = _home(tmp_path, 'spend-exp', _oauth())
    net['answer'] = json.dumps({'spend': {'enabled': True, 'used': {
        'amount_minor': 250, 'exponent': -400}}}).encode()
    _poll(d)
    assert u._acct_state[d]['status'] == 'ok'


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: usage.py:79-84 _account_email calls .get on a non-dict '
                          '"account" (acc = oauth.get("account") or {}); reached from '
                          'usage.py:177-178 with no try around it')
def test_an_account_block_that_is_a_string_escapes_the_poller_at_the_email_lookup(tmp_path, state, net):
    """usage.py:79 `acc = oauth.get('account') or {}` keeps a non-empty string as is. The
    loop at :80-84 checks oauth.get(k) first, which is None here, then acc.get(k) at :83,
    which raises AttributeError on a str. _poll_account calls _account_email at :178 inside
    the lock and outside any try. Strict xfail: a malformed account label must not stop the
    poll for the rest of the roster."""
    d = _home(tmp_path, 'acct-str', _oauth(account='a-label-not-an-object'))
    net['answer'] = b'{}'
    _poll(d)
    assert u._acct_state[d]['status'] == 'ok'


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: usage.py:97-98 calls .get on a non-dict "spend" (sp = '
                          '... or {}); reached from usage.py:181 with no try around it')
def test_a_spend_block_that_is_a_list_escapes_the_poll(tmp_path, state, net):
    """usage.py:97-98 `sp = (data or {}).get('spend') or {}` then `sp.get('enabled')`. A
    non-empty list passes the `or` and has no .get, so AttributeError. Same escape route as
    the exponent probe: _poll_account stores the data at :180, then calls _spend_of at :181
    with nothing around it. Strict xfail: the poll must answer ok, with no spend figure."""
    d = _home(tmp_path, 'spend-list', _oauth())
    net['answer'] = b'{"spend": ["enabled"]}'
    _poll(d)
    assert u._acct_state[d]['status'] == 'ok'


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='defect: usage.py:305-306 calls .get on a non-dict scope.model; '
                          '_extract_windows is the read behind windows_snapshot (:248-266) '
                          'and has no try around it')
def test_a_limit_whose_scope_model_is_a_string_breaks_the_window_read(state, tmp_path):
    """usage.py:303-305. Only the scope itself is type-checked (`if isinstance(scope, dict)`
    at :304). `model = scope.get('model') or {}` keeps a string, then `model.get(...)` at
    :305-306 raises AttributeError. windows_snapshot, the seam the V1 router reads, lets it
    escape. Strict xfail: a bad scope must fall back to the generic label, as a missing
    model name does (test_gaps27_usage_a.py pins that case)."""
    d = str(tmp_path / 'scope-str')
    u._acct_state[d] = {'status': 'ok', 'fetched_at': 1.0, 'data': {'limits': [{
        'kind': 'weekly_scoped', 'percent': 10, 'resets_at': None,
        'scope': {'model': 'Fable'}}]}}
    windows, _, _ = u.windows_snapshot(d)
    assert [w[0] for w in windows] == ['wk-model']


def test_the_token_reaches_no_log_request_url_status_or_state_on_any_failure(tmp_path, state, net):
    """usage.py:135-140 puts the token in the Bearer header only. fetch_usage (:125-155)
    turns every exception into a status string (:154-155 and the HTTPError arms at
    :145-153) without reading the error body, so the log at :170 is never reached. The
    account state at :173-190 copies only plan and tier (account_meta :88-92) and the
    email. Feeds a transport error carrying the token, a 500 echoing it, a 401, then a
    good 200, and asserts the token is absent from the URLs requested, the log stub, the
    account state and the windows snapshot."""
    d = _home(tmp_path, 'leak', _oauth())
    for answer in (RuntimeError(f'connect failed for {TOKEN}'),
                   _http(500, TOKEN.encode()), _http(401), OK_BODY):
        net['answer'] = answer
        _poll(d, 'leak')
    assert all(TOKEN not in r.full_url for r in net['calls'])
    assert state.calls == []
    assert TOKEN not in repr(u._acct_state)
    assert TOKEN not in repr(u.windows_snapshot(d))


def test_a_poll_never_writes_the_credentials_file(tmp_path, state, net):
    """usage.py:49-59 opens .credentials.json read-only, and its docstring says archeus never
    writes it (a rotated refresh token written back would log Claude Code out). _poll_account
    (:158-190) stores derived fields only. Runs a 200, a 401 and a 429 poll and checks the
    file bytes and the directory listing are unchanged."""
    d = _home(tmp_path, 'readonly', _oauth())
    path = os.path.join(d, '.credentials.json')
    before = open(path, 'rb').read()
    for answer in (OK_BODY, _http(401), _http(429)):
        net['answer'] = answer
        _poll(d)
    assert open(path, 'rb').read() == before
    assert sorted(os.listdir(d)) == ['.credentials.json']


@pytest.mark.parametrize('body', [
    b'',
    b'{"claudeAiOauth": ',
    b'\xff\xfe\x00',
    b'[]',
    b'{"claudeAiOauth": {"accessToken": ""}}',
], ids=['empty', 'truncated', 'undecodable', 'top-level-list', 'empty-token'])
def test_corrupt_credentials_are_no_login_and_make_no_http_call(tmp_path, net, body):
    """usage.py:53-59 answers {} on any read or parse failure (the blanket except at :58),
    and :62-63 then gives no token, so fetch_usage (:130-132) answers no_creds before any
    request. Each body is a corrupt credentials file a half-written login could leave."""
    d = tmp_path / 'corrupt'
    d.mkdir(exist_ok=True)
    (d / '.credentials.json').write_bytes(body)
    assert u.fetch_usage(str(d)) == ('no_creds', None, 0)
    assert net['calls'] == []


@pytest.mark.parametrize('stamp', [None, 'yesterday', {}, True, float('nan'),
                                   '2000-02-30T00:00:00Z'],
                         ids=['none', 'word', 'dict', 'bool', 'nan', 'bad-day'])
def test_reset_stamps_that_are_not_a_time_show_a_question_mark(stamp):
    """usage.py:270-273 `datetime.fromisoformat(str(iso).replace('Z', ...))` inside a blanket
    except answers '?'. str() gives the text for each of these and none parses, so the
    banner shows '?' instead of a made-up time."""
    assert u._fmt_reset(stamp) == '?'


@pytest.mark.parametrize('stamp', ['9999-12-31T23:59:59+00:00', '0001-01-01T00:00:00Z',
                                   '2099-06-01T12:00:00-12:00', '1999-01-01T00:00:00'],
                         ids=['far-future', 'year-one', 'far-offset', 'naive-past'])
def test_reset_stamps_at_the_edges_of_the_calendar_never_raise(stamp):
    """usage.py:271-278. astimezone() can overflow at the calendar edges depending on the
    machine's offset, which the except at :273 turns into '?'. A past, future or naive
    stamp formats as HH:MM or 'Www HH:MM'. Either way the answer is a string, never a raise."""
    assert re.fullmatch(r'\?|\d\d:\d\d|[A-Z][a-z]{2} \d\d:\d\d', u._fmt_reset(stamp))


def test_a_reset_is_clock_time_on_the_same_local_day_and_a_weekday_past_midnight(monkeypatch):
    """usage.py:275-278. dt.date() == now.date() picks HH:MM. One minute past local midnight
    flips to 'Www HH:MM'. Clock frozen at 23:30 local, reset stamps written from local
    datetimes, so the check holds in any zone."""
    monkeypatch.setattr(u, 'datetime', _Clock)
    _Clock.frozen = datetime(2026, 11, 14, 23, 30).astimezone()
    same_day = datetime(2026, 11, 14, 23, 40).astimezone().isoformat()
    next_day = datetime(2026, 11, 15, 0, 10).astimezone().isoformat()
    assert u._fmt_reset(same_day) == '23:40'
    assert re.fullmatch(r'[A-Z][a-z]{2} 00:10', u._fmt_reset(next_day))


@pytest.mark.parametrize('data', [[], 'text', {'limits': 'x'}, {'limits': [None, 'row', 5]},
                                  {'session': 'x'}],
                         ids=['list', 'string', 'limits-string', 'limits-of-junk', 'legacy-string'])
def test_wrong_typed_account_data_reads_as_no_windows_not_a_crash(state, tmp_path, data):
    """usage.py:264-266 hands the stored data to _extract_windows, which answers [] for a
    non-dict (:316-317), a limits value that is not a list (:333-334 skips it), and rows that
    are not dicts (:335-336). The legacy fallback (:344-351) skips non-dict values. The
    snapshot must keep the poller's status and time and show no windows."""
    d = str(tmp_path / 'typed')
    u._acct_state[d] = {'status': 'ok', 'fetched_at': 5.0, 'data': data}
    assert u.windows_snapshot(d) == ([], 5.0, 'ok')


def test_a_failed_poll_keeps_the_last_good_windows_marked_with_the_failure(tmp_path, state, net):
    """usage.py:172-190. A good 200 stores data and fetched_at. A later 500 changes the status
    and sets retry_at, but :180 never clobbers the data. windows_snapshot (:264-266) therefore
    serves the old windows with the old fetched_at and the new status, so the router can tell
    a stale reading from a fresh one."""
    d = _home(tmp_path, 'stale', _oauth())
    net['answer'] = b'{"limits": [{"kind": "session", "percent": 40, "resets_at": null}]}'
    _poll(d)
    good_at = u._acct_state[d]['fetched_at']
    net['answer'] = _http(500)
    _poll(d)
    windows, fetched_at, status = u.windows_snapshot(d)
    assert windows == [('session', 40.0, None)]
    assert fetched_at == good_at
    assert status == 'error'
