"""The Claude model catalogue, read from Anthropic instead of hand-edited.

Four things worth knowing before changing this:

- **The credential already exists.** archeus holds no Anthropic API key and
  deliberately strips one from every launch env (accounts._env_for), but Claude
  Code's own OAuth token — the one `usage.py` reads for the plan meters — is
  accepted by `GET /v1/models` (scope `user:inference`). So a live catalogue
  costs no new secret, no new setting and no new prompt.

- **The API owns facts; this repo owns editorial.** `/v1/models` returns ids,
  display names, release dates, context windows, output caps and which effort
  levels each model accepts. It does NOT return pricing, capability rank, SWE
  scores or "best for" prose, and it has never heard of `ultracode` (a Claude
  Code setting, not an API one). Those stay in `config.py`, matched by family,
  so a model nobody has profiled yet still appears in the picker with blanks
  where the editorial has not caught up. Visible and unprofiled beats absent.

- **The roster stays short.** Ten models are listed today and six of them are
  previous generations. `roster()` returns the newest per family and nothing
  else; the rest are reachable through `all_models()` behind a "show all" row.
  A picker that grows by two rows per release is the "too complicated to use"
  complaint restated.

- **The bundled table is the floor, never the ceiling.** An empty cache, a dead
  network, an expired login and `auto_update: off` all land on `config.MODELS`
  unchanged. Nothing here can empty the launch picker.
"""

import http.client
import json
import math
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import config as _c
from . import jsonstore
from . import netsafe

netsafe.install()

__all__ = ['fetch', 'roster', 'all_models', 'notices', 'retired_pins',
           'catalogue', 'alias', 'family', 'refresh_in_background', 'status',
           'FAMILY_ORDER', 'CATALOG_TTL']

CATALOG_URL = 'https://api.anthropic.com/v1/models?limit=100'
#: a day. Anthropic ships a model every few weeks, and this runs unattended on
#: a startup daemon thread rather than when a screen opens, so there is nothing
#: to be gained by asking more often.
CATALOG_TTL = 86400
_TIMEOUT = 20
_MAX_CATALOG_BYTES = 8 * 1024 * 1024

#: Cheapest to most capable — the order the launch picker has always used.
#: FAMILIES change far less often than the models inside them, and a family this
#: list has never heard of is appended rather than dropped, so a genuinely new
#: line shows up at the end instead of silently going missing.
FAMILY_ORDER = ['haiku', 'sonnet', 'opus', 'fable']

_DATED = re.compile(r'-\d{8}$')


def _cache_path():
    return os.path.join(_c.config_dir, 'archeus-models.json')


def alias(model_id):
    """'claude-haiku-4-5-20251001' -> 'claude-haiku-4-5'.

    The API answers with the pinned snapshot id; Claude Code's --model takes the
    alias, and that is what archeus has always stored in settings. Stripping a
    trailing -YYYYMMDD is the whole rule — dateless ids from the 4.6 generation
    on are already their own alias.
    """
    return _DATED.sub('', str(model_id or ''))


def family(model_id):
    """'claude-opus-4-5-20251101' -> 'opus', 'claude-3-haiku-20240307' -> 'haiku'.
    The name is the run of words between the leading and the trailing numbers,
    which is what distinguishes a generation from a line."""
    parts = [p for p in alias(model_id).split('-') if p and p != 'claude']
    out = []
    for p in parts:
        if p.isdigit():
            if out:
                break
            continue
        out.append(p)
    return '-'.join(out)


def _num(v, kind=int):
    """A cache or API number, or 0 when it is not one. A JSON boolean and an
    infinity are not counts, so both read as 0."""
    if isinstance(v, bool):
        return kind()
    try:
        out = kind(v or 0)
    except (TypeError, ValueError, OverflowError):
        return kind()
    if isinstance(out, float) and not math.isfinite(out):
        return kind()
    return out


def _fresh(stamp):
    """True when a cached 'fetched' is within the TTL: not in the future, not absent."""
    age = time.time() - _num(stamp, float)
    return 0 <= age < CATALOG_TTL


def _pin(v):
    return v.strip() if isinstance(v, str) else ''


def _token():
    """Claude Code's OAuth access token for the active account, or ''."""
    from . import usage
    if usage._token_expired():
        return ''                       # a doomed call; skip it entirely
    return usage._read_token() or ''


def _row(m):
    """One API model object reduced to what archeus renders."""
    mid = alias(m.get('id'))
    caps = m.get('capabilities')
    eff = caps.get('effort') if isinstance(caps, dict) else None
    eff = eff if isinstance(eff, dict) else {}
    return {
        'id': mid,
        'snapshot': str(m.get('id') or ''),
        'label': mid[7:] if mid.startswith('claude-') else mid,
        'display': str(m.get('display_name') or ''),
        'created': str(m.get('created_at') or ''),
        'family': family(mid),
        'context': _num(m.get('max_input_tokens')),
        'max_out': _num(m.get('max_tokens')),
        'efforts': [k for k in ('low', 'medium', 'high', 'xhigh', 'max')
                    if isinstance(eff.get(k), dict) and eff[k].get('supported')],
    }


def _failed(keep, why):
    """Keep the cached catalogue and save why the fetch failed, so status() can
    report it after a restart; the next good fetch clears it."""
    keep = dict(keep, error=why)
    jsonstore.save(_cache_path(), keep)
    return keep


def fetch(refresh=False):
    """{'models','fetched','error'} — the catalogue, from a daily disk cache.

    Never called from a render path: `ui.menu()` re-polls its banner twice a
    second and every reader below takes the cache. A failed fetch keeps what was
    cached and reports the error beside it, the same contract `versions.released`
    uses, and for the same reason: a stale answer with a note beats an empty one.
    """
    cached = jsonstore.load(_cache_path(), {})
    if isinstance(cached, dict) and not isinstance(cached.get('models'), list):
        cached = {}
    fresh = (isinstance(cached, dict) and cached.get('models')
             and _fresh(cached.get('fetched')))
    if fresh and not refresh:
        return dict(cached, error='')
    keep = dict(cached) if isinstance(cached, dict) else {}
    keep.setdefault('models', [])
    if str(_c.load_settings().get('auto_update') or 'notify').strip().lower() == 'off':
        return dict(keep, error='')
    token = _token()
    if not token:
        return _failed(keep, 'not logged in — run `claude login`')
    try:
        req = urllib.request.Request(CATALOG_URL, headers={
            'Authorization': 'Bearer %s' % token,
            'anthropic-beta': 'oauth-2025-04-20',
            'anthropic-version': '2023-06-01',
            'User-Agent': 'archeus',
        })
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
            raw = resp.read(_MAX_CATALOG_BYTES + 1)
        if len(raw) > _MAX_CATALOG_BYTES:
            raise ValueError('model catalog too large')
        doc = json.loads(raw.decode('utf-8', 'ignore'))
        if not isinstance(doc, dict):
            raise ValueError('the catalogue is not a JSON object')
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError,
            RecursionError) as e:       # a deeply nested body parses to RecursionError
        return _failed(keep, str(e)[:200])
    rows = [_row(m) for m in (doc.get('data') or []) if isinstance(m, dict)]
    rows = [r for r in rows if r['id']]
    if not rows:
        return _failed(keep, 'the catalogue came back empty')
    rows.sort(key=lambda r: r['created'], reverse=True)      # newest first
    out = {'models': rows, 'fetched': time.time()}
    jsonstore.save(_cache_path(), out)
    return dict(out, error='')


def catalogue():
    """The cached catalogue, or {} — a pure disk read, safe on any path."""
    c = jsonstore.load(_cache_path(), {})
    if not isinstance(c, dict) or not isinstance(c.get('models'), list):
        return {}
    rows = [r for r in c['models'] if isinstance(r, dict) and 'id' in r]
    return dict(c, models=rows) if rows else {}


def all_models():
    """Every model the account can reach, newest first."""
    return list(catalogue().get('models') or [])


def roster():
    """The launch picker's models: the newest of each family, cheapest family
    first. [] when there is no catalogue, which is what makes config fall back
    to its bundled table rather than show an empty picker."""
    best = {}
    for r in all_models():                       # already newest-first
        if isinstance(r.get('family'), str):
            best.setdefault(r['family'], r)
    order = {f: i for i, f in enumerate(FAMILY_ORDER)}
    return sorted(best.values(),
                  key=lambda r: (order.get(r['family'], len(order)), r['family']))


def _pins():
    """[(where, model_id)] — every model id pinned in settings, and by what."""
    s = _c.load_settings()
    pins = []
    for key in ('default_model', 'plan_model', 'exec_model', 'extract_model',
                'default_subagent_model', 'review_model'):
        mid = _pin(s.get(key))
        if mid:
            pins.append((key, mid))
    defaults = s.get('project_defaults')
    for enc, d in (defaults.items() if isinstance(defaults, dict) else ()):
        mid = _pin((d or {}).get('model')) if isinstance(d, dict) else ''
        if mid:
            pins.append(('project %s' % enc, mid))
    # Three more pins live outside the six keys, and each reader coerces what
    # settings holds: launch.py's fallback chain, memory.py's headless model,
    # config.failover_models_of per provider profile. Mirror those coercions
    # here, or a retired id in one of them stays invisible until an API error
    # that names no field says otherwise. A value starting with '-' is not a
    # model anywhere archeus passes one, so it reads as unset.
    def usable(v):
        mid = _pin(v)
        return '' if mid.startswith('-') else mid

    v = s.get('launch_fallback_models')
    if isinstance(v, str):                       # a str is one model, never a set of characters
        v = [v]
    elif not isinstance(v, list):
        v = []
    for i, item in enumerate(v):
        mid = usable(item)
        if mid:
            pins.append(('launch_fallback_models[%d]' % i, mid))
    mid = usable(s.get('headless_harness_model'))
    if mid:
        pins.append(('headless_harness_model', mid))
    for prof in _c.provider_profiles(s):
        for i, item in enumerate(_c.failover_models_of(prof)):
            mid = usable(item)
            if mid:
                who = prof.get('name') or prof.get('id') or '?'
                pins.append(('failover %s[%d]' % (who, i), mid))
    return pins


def retired_pins():
    """Pinned model ids the catalogue no longer offers — the DATA, not prose.

    Each surface says it its own way: the Updates screen names what pinned it,
    the launch picker only cares whether the one model in front of you is gone.
    Shipping the sentence instead of the ids meant the launch payload carried a
    string nothing could use, which is how a field starts rotting.

    Empty when there is no catalogue: without one, a pin is UNKNOWN rather than
    retired, and reporting those would turn a failed fetch into a screen of
    false warnings.
    """
    have = {r['id'] for r in all_models()}
    if not have:
        return []
    seen, out = set(), []
    for where, mid in _pins():
        # headless and failover slots may hold another provider's model: against the Anthropic catalogue it would always read as retired
        if (where == 'headless_harness_model' or where.startswith('failover ')) \
                and not str(mid).lower().startswith('claude'):
            continue
        if alias(mid) in have or mid in seen:
            continue
        seen.add(mid)
        out.append(mid)
    return out


def notices():
    """One sentence per retired pin, naming what pinned it.

    Only this case is reported. A newly released model needs no announcement —
    it is simply in the picker, which is the entire point of the feature — but a
    retired one is pinned in settings and will fail at launch with an API error
    that says nothing about where the id came from.
    """
    retired = set(retired_pins())
    if not retired:
        return []
    seen, out = set(), []
    for where, mid in _pins():
        if mid not in retired or mid in seen:
            continue
        seen.add(mid)
        out.append('%s is set to %s, which Anthropic no longer offers' % (where, mid))
    return out


_bg_started = False
_bg_lock = threading.Lock()


def refresh_in_background():
    """Refresh the catalogue once per launch, on a daemon thread, if stale.

    Same shape and same reasoning as `versions.start_background_check`: one
    TTL-gated call at startup, never a re-poll loop, and every reader below
    takes the cache. It is a separate thread rather than a call inside that
    one because neither module should have to import the other to start.
    """
    global _bg_started
    with _bg_lock:  # check and set in one step, so two launches never both fetch
        if _bg_started:
            return
        _bg_started = True

    def _work():
        try:
            fetch()
        except Exception:
            pass       # a catalogue refresh must never be why archeus misbehaves

    try:
        threading.Thread(target=_work, daemon=True).start()
    except RuntimeError:
        with _bg_lock:
            _bg_started = False
        raise


def status():
    """{'count','families','fetched','age','error','live'} for the Updates screen.

    CACHE ONLY — no fetch, so this is safe from a render path. `live` is False
    when the picker is running on the bundled floor, which is the one fact a
    user needs to interpret everything else on the row.
    """
    c = catalogue()
    rows = list(c.get('models') or [])
    fetched = _num(c.get('fetched'), float)
    raw = jsonstore.load(_cache_path(), {})
    err = raw.get('error') if isinstance(raw, dict) else ''
    return {
        'count': len(rows),
        'families': len({r['family'] for r in rows if isinstance(r.get('family'), str) and r['family']}),
        'fetched': fetched,
        'age': (time.time() - fetched) if fetched else 0.0,
        'live': bool(rows),
        'error': err if isinstance(err, str) else '',
    }
