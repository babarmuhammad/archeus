"""Subscription usage limits (5-hour window / weekly) for the main screen.

Queries the same OAuth usage endpoint Claude Code's /usage command uses,
authenticated with the local Claude Code OAuth token. Fetched once per run
on a background thread; absent/expired credentials degrade to no line.
"""

import os
import json
import math
import time
import threading
import urllib.request
import urllib.error
from datetime import datetime, timezone

from archeus.core.domain.instants import instant

from . import config as _c
from . import netsafe
from . import render

netsafe.install()

USAGE_URL = 'https://api.anthropic.com/api/oauth/usage'

_REFRESH_SEC = 300   # re-poll cadence on success (usage changes slowly; avoid rate limits)
_RETRY_BASE  = 30    # first backoff after a failed fetch; doubles each fail
_RETRY_MAX   = 600   # backoff ceiling
_MAX_FAILS   = 3     # give up (blank line) only after this many failures with no data yet

STATUS_TEXT = {
    'pending':      'checking…',
    'expired':      'session expired — run claude login for this account',
    'rate_limited': 'rate-limited by the API',
    'no_creds':     'not logged in',
    'error':        'usage unavailable',
    #: the two a NON-Claude harness answers with. Neither is a failure: they are
    #: what that CLI's billing actually is, which is why each states the reason
    #: rather than leaving a bar at 0% for a window nobody has.
    'no_window':    'no plan window recorded yet',
    'per_provider': 'bills per provider — no single plan window',
}

_lock       = threading.Lock()
_refresh_lock = threading.Lock()
_started    = False
_gen = 0          # bumped per start: a poller of an older generation exits
_ready      = False
_data       = None   # active account's usage (back-compat: single-account + stats)
_acct_state = {}     # cfgdir -> {'name','email','data','status',...} per account
#: Claude homes `windows_snapshot` was asked to poll: an account registered only with
#: Archeus V1 is in no settings roster
_asked      = set()


def _creds(cfgdir=None):
    """The account's stored OAuth block, read-only. archeus NEVER writes this
    file: refreshing an access token can rotate the refresh token, and a bad
    write-back would log the account out of Claude Code itself."""
    try:
        p = os.path.join(cfgdir or _c.config_dir, '.credentials.json')
        with open(p, 'r', encoding='utf-8-sig') as f:
            oauth = json.load(f).get('claudeAiOauth')
            return oauth if isinstance(oauth, dict) else {}
    except Exception:
        return {}


def _read_token(cfgdir=None):
    return _creds(cfgdir).get('accessToken')


def _token_expired(cfgdir=None):
    """True when the stored access token is past its expiry — an idle account
    whose token Claude Code hasn't refreshed. Saves a doomed HTTP call."""
    exp = _creds(cfgdir).get('expiresAt')
    try:
        return bool(exp) and float(exp) / 1000.0 <= time.time()
    except (TypeError, ValueError):
        return False


def _account_email(cfgdir=None):
    """Best-effort account email/label from the account's stored credentials."""
    oauth = _creds(cfgdir)
    acc = oauth.get('account')
    if not isinstance(acc, dict):
        acc = {}
    for k in ('email_address', 'emailAddress', 'email'):
        if oauth.get(k):
            return oauth[k]
        if acc.get(k):
            return acc[k]
    return ''


def account_meta(cfgdir=None):
    """Plan labels shown next to the meters ('Max 20x')."""
    oauth = _creds(cfgdir)
    return {'plan': oauth.get('subscriptionType') or '',
            'tier': oauth.get('rateLimitTier') or ''}


def _spend_of(data):
    """Pay-as-you-go credit spend, when the account has it enabled."""
    sp = (data or {}).get('spend') or {}
    if not isinstance(sp, dict) or not sp.get('enabled'):
        return None
    used = sp.get('used') or {}
    if not isinstance(used, dict):
        used = {}
    exp = used.get('exponent')
    try:
        amount = (used.get('amount_minor') or 0) / (10 ** (2 if exp is None else exp))
    except (TypeError, ValueError, ZeroDivisionError, OverflowError):
        amount = 0.0
    if not math.isfinite(amount):
        amount = 0.0
    pct = sp.get('percent')
    if (isinstance(pct, bool) or not isinstance(pct, (int, float))
            or (isinstance(pct, float) and not math.isfinite(pct))):
        pct = 0
    return {'used': round(amount, 2), 'pct': pct,
            'currency': used.get('currency') or 'USD'}


def _targets():
    """[(name, cfgdir)] to poll — every CLAUDE account, default first.

    A third copy of `all_config_dirs()`'s dedup lived here and has been deleted
    rather than widened. Deleting it is what guarantees a Codex or pi home can
    never reach this module: everything below polls Anthropic's OAuth usage
    endpoint with a token read out of the directory, and `quota.worst_window`
    then decides whether archeus's own headless calls may spend by walking the
    `_acct_state` this fills. A non-Claude home in that dict would be an
    Anthropic request against a directory that has no Anthropic login, and a
    window nothing can refill.
    """
    roster = _c.all_config_dirs()
    if not roster:          # a failed settings read, which _forget_departed must still see
        return roster
    seen = {_home_key(d) for _, d in roster}
    with _lock:
        more = [d for d in sorted(_asked) if _home_key(d) not in seen]
    return roster + [(os.path.basename(d), d) for d in more]


def _home_key(d):
    return os.path.normcase(os.path.abspath(d))


def _ask_for(d):
    """Poll *d* from now on. A poller already between two passes reads it at once, on a
    thread of its own, so a new account does not wait minutes for its first reading."""
    with _lock:
        if _home_key(d) in {_home_key(x) for x in _asked}:
            return
        _asked.add(d)
        late = _started and _home_key(d) not in {_home_key(k) for k in _acct_state}

    def first():
        with _refresh_lock:
            _poll_account(os.path.basename(d), d, _home_key(_c.config_dir))
    if late:
        threading.Thread(target=first, daemon=True).start()


def fetch_usage(cfgdir=None):
    """GET the OAuth usage endpoint for an account.
    Returns (status, data|None) where status is one of
    'ok' | 'expired' | 'rate_limited' | 'no_creds' | 'error', plus the seconds
    a 429 asked us to wait (0 when it didn't)."""
    token = _read_token(cfgdir)
    if not token:
        return 'no_creds', None, 0
    if _token_expired(cfgdir):
        return 'expired', None, 0       # doomed call — skip it entirely
    req = urllib.request.Request(USAGE_URL, headers={
        'Authorization': f'Bearer {token}',
        'anthropic-beta': 'oauth-2025-04-20',
        'Content-Type': 'application/json',
        'User-Agent': 'archeus',
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode('utf-8', 'replace'))
            return ('ok', data, 0) if isinstance(data, dict) else ('error', None, 0)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return 'expired', None, 0
        if e.code == 429:                      # honor Retry-After; don't hammer
            try:
                return 'rate_limited', None, int(e.headers.get('Retry-After') or 0)
            except (TypeError, ValueError):
                return 'rate_limited', None, 0
        return 'error', None, 0
    except Exception:
        return 'error', None, 0


def _poll_account(name, d, active):
    """One account: fetch, record status, keep the last good data. Returns True
    on a live fetch. Per-account backoff, so a dead account can't slow the rest."""
    global _data, _ready
    now = time.time()
    with _lock:
        st = _acct_state.setdefault(d, {'status': 'pending'})
        if st.get('retry_at', 0) > now:
            return False
    try:
        status, data, retry_after = fetch_usage(d)
    except Exception:
        _c.log.exception('usage fetch failed')
        status, data, retry_after = 'error', None, 0
    meta = account_meta(d)              # credential file reads stay outside _lock
    email = '' if _acct_state.get(d, {}).get('email') else _account_email(d)
    with _lock:
        st = _acct_state.setdefault(d, {})
        st['name'] = name
        st['status'] = status
        st.update(meta)
        if not st.get('email'):
            st['email'] = email
        if status == 'ok':
            st['data'] = data                      # never clobbered by a failure
            st['spend'] = _spend_of(data)
            st['fetched_at'] = now
            st.pop('retry_at', None)
            if os.path.normcase(os.path.abspath(d)) == active:
                _data = data
        else:
            back = max(retry_after, _RETRY_BASE if status != 'expired' else _REFRESH_SEC)
            st['retry_at'] = now + min(back, _RETRY_MAX)
        _ready = True
    return status == 'ok'


#: set by stop_background() so server_close() actually ends this loop; every
#: sleep below is a wait on it rather than time.sleep, because a thread parked
#: in sleep(_RETRY_MAX) cannot be told anything
_stop = threading.Event()


def _forget_departed(live):
    """Drop the cached row of every cfgdir that left the roster: its frozen numbers
    would otherwise still be drawn as live in the banner and used for rotation."""
    if not live:      # an empty roster is a failed settings read, not every account leaving
        return
    with _lock:
        for k in [k for k in _acct_state if k not in live]:
            del _acct_state[k]


def _background(gen=None):
    """Poll every configured account until told to stop, recording each one's
    health. A poller from an earlier start exits even after _ensure_started has
    cleared _stop, so a restart never leaves two pollers running."""
    if gen is None:
        gen = _gen

    def current():
        return gen == _gen and not _stop.is_set()

    fails = 0
    while current():
        active = os.path.normcase(os.path.abspath(_c.config_dir))
        any_ok = False
        targets = _targets()
        for name, d in targets:
            if not current():
                return
            with _refresh_lock:      # one fetch in flight, whoever started it
                ok = _poll_account(name, d, active)
            any_ok = ok or any_ok
            _stop.wait(1)           # small gap between accounts (avoid a burst)
        _forget_departed({d for _, d in targets})
        if any_ok:
            fails = 0
            sleep = _REFRESH_SEC
        else:                        # nothing live at all — exponential backoff
            fails += 1
            sleep = min(_RETRY_BASE * (2 ** max(0, fails - 1)), _RETRY_MAX)
        _stop.wait(sleep)


def _ensure_started():
    global _started, _gen
    with _lock:
        if _started:
            return
        _started = True
        _gen += 1
        _stop.clear()
        gen = _gen
        try:
            threading.Thread(target=lambda: _background(gen), daemon=True).start()
        except RuntimeError:
            _started = False
            raise


def stop_background():
    global _started
    with _lock:  # an unlocked set can be erased by a concurrent _ensure_started clear
        _stop.set()
        _started = False


def refresh_now():
    """One synchronous fetch pass over every account (GUI refresh button) —
    ignores the per-account backoff, the user asked explicitly. A second click
    while a pass is running returns at once: the cache is what it reads."""
    if not _refresh_lock.acquire(blocking=False):
        return
    try:
        try:
            _ensure_started()
        except RuntimeError:
            pass    # no poller thread: this pass still fetches; the next start retries
        active = os.path.normcase(os.path.abspath(_c.config_dir))
        targets = _targets()
        for name, d in targets:
            with _lock:
                _acct_state.setdefault(d, {}).pop('retry_at', None)
            _poll_account(name, d, active)
        _forget_departed({d for _, d in targets})
    finally:
        _refresh_lock.release()


def windows_snapshot(cfgdir=None, *, poll=False):
    """(windows, observed_at, status) for one account, from the poller's cache:
    `windows` is [(label, pct, resets_at)] as `_extract_windows` reads them,
    `observed_at` the epoch of the last good fetch (None: never), `status` the
    poller's last answer ('unknown' before it polled this account). Unlike
    `quota.worst_window`, nothing unknown is reported as 0%: the V1 router
    must tell an empty window from one nobody read (archeus P10 seam).
    `poll=True` starts the background poller if it is not running yet, and has it read
    this account too when no settings roster names it."""
    if poll:
        try:
            _ask_for(cfgdir or _c.config_dir)
            _ensure_started()
        except RuntimeError:
            pass    # no poller thread: answer from the cache as it stands
    want = _home_key(cfgdir or _c.config_dir)
    with _lock:
        st = next((dict(v) for k, v in _acct_state.items()
                   if os.path.normcase(os.path.abspath(k)) == want), None)
    if not st:
        return [], None, 'unknown'
    data = st.get('data')
    return (_extract_windows(data) if data else []), st.get('fetched_at'), \
        st.get('status') or 'unknown'


def _fmt_reset(iso):
    """ISO timestamp → short local time ('14:30' today, else 'Tue 09:00')."""
    at = instant(str(iso))
    if at is None:
        return '?'
    dt = at.astimezone()
    now = datetime.now(dt.tzinfo)
    if dt.date() == now.date():
        return dt.strftime('%H:%M')
    return dt.strftime('%a %H:%M')


def _pct_color(pct):
    if pct >= 80:
        return _c.C_ERR
    if pct >= 50:
        return _c.C_WARN
    return _c.C_OK


def _window_label(key):
    k = key.lower()
    if 'five' in k or '5h' in k:
        return 'session'
    if 'seven' in k or 'week' in k:
        return 'weekly'
    return key[:8]


def _limit_label(item):
    """Label a `limits[]` entry. New usage shape: kind = session | weekly_all |
    weekly_scoped (per-model, with scope.model.display_name, e.g. Fable)."""
    k = str(item.get('kind', '')).lower()
    g = str(item.get('group', '')).lower()
    scope = item.get('scope')
    model = scope.get('model') if isinstance(scope, dict) else None
    if not isinstance(model, dict):
        model = {}
    if k == 'weekly_scoped' or model.get('display_name'):
        return model.get('display_name') or 'wk-model'
    if k == 'session' or g == 'session' or 'five' in k or '5h' in k:
        return 'session'
    if k == 'weekly_all' or g == 'weekly' or 'week' in k:
        return 'weekly'
    return (k or g)[:8]


def _extract_windows(data):
    """Find limit windows in the response, tolerant of shape variations.
    Returns [(label, pct, resets_at_iso)] ordered daily-first.

    `utilization`/`percent` are already 0-100 percentages from this endpoint —
    they are NOT divided or rescaled here. (An earlier 0..1 heuristic wrongly
    multiplied small values by 100, pinning low usage to 100%.)"""
    if not isinstance(data, dict):
        return []

    def norm(v):
        try:
            f = float(v)
        except (TypeError, ValueError, OverflowError):
            return None
        return max(0.0, min(f, 100.0)) if math.isfinite(f) else None

    out = []
    # Prefer the authoritative `limits` array (explicit percent + group).
    limits = data.get('limits')
    if isinstance(limits, list):
        for item in limits:
            if not isinstance(item, dict):
                continue
            pct = norm(item.get('percent'))
            if pct is None:
                continue
            out.append((render.clean(_limit_label(item)), pct, item.get('resets_at')))

    # Fallback: top-level per-window dicts carrying `utilization`.
    if not out:
        for key, val in data.items():
            if not isinstance(val, dict):
                continue
            pct = norm(val.get('utilization'))
            if pct is None:
                continue
            out.append((render.clean(_window_label(key)), pct, val.get('resets_at')))

    order = {'session': 0, 'weekly': 1}   # session, all-models weekly, then per-model
    out.sort(key=lambda w: order.get(w[0], 5))
    return out


_METER_W = 8                        # bar width; visible = _METER_W + 2 borders
_RESET_W = 9                        # 'Sat 08:59'
_CELL_W = (_METER_W + 2) + 1 + 5 + 1 + _RESET_W   # meter ' ' pct% ' ' reset


def _account_grid(accts):
    """Aligned multi-account table. Columns = limit windows (session, weekly,
    then per-model) present with any usage; rows = accounts. Each cell shows
    the bar, %, and reset time, padded to a fixed width so columns line up."""
    from . import render
    rows = []                       # (label, {col: (pct, reset)})
    notes = []                      # accounts with no data — named, never silent
    seen_cols, cols = set(), []
    for name, email, adata, status in accts:
        w = _extract_windows(adata)
        if not w:
            if status and status != 'ok':
                notes.append(f"  {_c.C_DIM}{render.clean(email or name)}: "
                             f"{_c.C_WARN}{render.clean(STATUS_TEXT.get(status, status))}{_c.C_RESET}")
            continue
        d = {}
        for lbl, pct, reset in w:
            d[lbl] = (pct, reset)
            if lbl not in seen_cols:
                seen_cols.add(lbl)
                cols.append(lbl)
        rows.append((render.clean(email or name or '?'), d))
    if not rows:
        return '\n'.join(notes)
    cols = [c for c in cols if any(r[1].get(c, (0,))[0] for r in rows)]
    if not cols:
        cols = list(seen_cols)[:1]
    order = {'session': 0, 'weekly': 1}
    cols.sort(key=lambda c: (order.get(c, 5), c))

    name_w = min(22, max(len(r[0]) for r in rows))
    hdr = '  ' + ' ' * name_w + '  ' + '  '.join(
        f"{_c.C_DIM}{c[:_CELL_W]:<{_CELL_W}}{_c.C_RESET}" for c in cols)
    out = [hdr]
    for label, d in rows:
        cells = []
        for c in cols:
            if c in d:
                pct, reset = d[c]
                col = _pct_color(pct)
                r = _fmt_reset(reset) if reset else ''
                cells.append(f"{render.meter(pct, width=_METER_W, color=col)} "
                             f"{col}{pct:>4.0f}%{_c.C_RESET} {_c.C_DIM}{r:<{_RESET_W}}{_c.C_RESET}")
            else:
                cells.append(' ' * _CELL_W)
        out.append(f"  {_c.C_TITLE}{render.trunc(label, name_w):<{name_w}}{_c.C_RESET}  "
                   + '  '.join(cells))
    return '\n'.join(out + notes)


def _one_account_line(windows, prefix=''):
    from . import render
    parts = []
    for label, pct, resets in windows[:4]:
        col = _pct_color(pct)
        seg = (f"{_c.C_DIM}{label}{_c.C_RESET} "
               f"{render.meter(pct, width=10, color=col)} "
               f"{col}{pct:.0f}%{_c.C_RESET}")
        if resets:
            seg += f" {_c.C_DIM}→ {_fmt_reset(resets)}{_c.C_RESET}"
        parts.append(seg)
    body = f'  {_c.C_DIM}·{_c.C_RESET}  '.join(parts)
    return (f"  {prefix}{body}" if prefix else f"  {body}")


def usage_status_line():
    """Plan-usage banner. One bar per configured account (labeled by email/name)
    when 2+ accounts exist; a single unlabeled bar otherwise. Empty until data
    is in (or unavailable)."""
    _ensure_started()
    with _lock:
        ready = _ready
        data = _data
        accts = [(v.get('name', ''), v.get('email', ''), v.get('data'),
                  v.get('status', '')) for v in _acct_state.values()
                 if v.get('data') or v.get('status') not in (None, '', 'ok')]
    if not ready:
        return f'  {_c.C_DIM}Plan usage: checking...{_c.C_RESET}'

    # 2+ accounts → an ALIGNED grid: one row per account, one column per limit
    # window, so session/weekly/per-model line up vertically across accounts.
    if len(accts) >= 2:
        grid = _account_grid(accts)
        if grid:
            return grid

    # single account (back-compat)
    windows = _extract_windows(data)
    if not windows:
        return ''
    line = _one_account_line(windows)
    # optional daily-token alert badge (cache-only, cheap)
    try:
        alert = _c.load_settings().get('daily_token_alert', 0) or 0
        if alert:
            from .stats import today_tokens, fmt_tok
            tot = today_tokens()
            if tot >= alert:
                line += f"  {_c.C_DIM}·{_c.C_RESET}  {_c.C_WARN}today {fmt_tok(tot)} tok ⚠{_c.C_RESET}"
    except Exception:
        pass
    return line
