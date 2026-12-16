"""archeus GUI — a local web app served from the stdlib, zero deps.

Runs a ThreadingHTTPServer bound to 127.0.0.1 on a free port, opens the
default browser, and serves a single-page app (markup in gui_html.py).
All data comes from the same pure helpers the TUI uses; launching a session
spawns claude.exe in a NEW console window (a browser can't host a terminal),
reusing main.build_launch_command for exact TUI parity.

Security: the server binds loopback only, and _guard() enforces three things
on every /api request — an allowlisted Host, no cross-site fetch-metadata, and a
per-run secret in X-Archeus. A custom header alone is NOT enough: it stops a
plain cross-origin fetch, but under DNS rebinding the attacker's own origin IS
this server, so it may send any header it likes with no preflight. The Host
check is what actually closes that, and TOKEN closes the case of another local
process that guessed the port.

TOKEN only closes that case if the server does not GIVE it away. `/` used to be
served on the Host check alone, and `/` is the page the token is substituted
into — so any process that could open a socket to the port could just ask for it,
which on Windows includes a process running as a DIFFERENT user, because loopback
is not a user-identity boundary. `/` now takes the token in its query string, the
way `/graph` always has, and the launcher puts it there.

The token therefore stays in the address bar, and the obvious tidy-up is a trap:
having app.js strip it with history.replaceState breaks RELOAD, because F5
re-requests whatever the address bar holds and the answer to a bare `/` is 403.
A cookie does not rescue it either — cookies ignore the port, so any other
loopback server the user visits would be handed it. What is left is a URL in the
user's own browser history carrying a secret that dies with the process, which
is the cheaper half of the trade against giving it to anyone who asks.
"""

import contextlib
import hmac
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from . import config as _c
from . import proc as _proc
from . import themes as _themes
from . import session_menu as _session_menu
from .config import (load_settings, save_settings,
                     EFFORTS, PERMS, PERM_LABELS,
                     THINKING_CAPS, THINKING_LABELS)
from .sessions import _is_anthropic_model, _used_provider   # noqa: F401 (re-exported)
from . import store
from . import harnesses as _harnesses


def all_config_dirs():
    # via the module (not by-value) so the test sandbox's patch is honored
    return _c.all_config_dirs()


# ── data assembly (pure, reused by tests) ────────────────────

def list_projects():
    """Grouped project rows across all accounts, newest-first.
    [{'path','name','encoded','mtime','accounts':[names],'primary_cfgdir'}]"""
    from . import harnesses
    entries = store.all_projects()
    homes = harnesses.instances()
    order = {d: i for i, (_n, d, _h) in enumerate(homes)}
    names = {d: n for n, d, _h in homes}
    groups = {}
    for mtime, actual, enc, acct_dir in entries:
        g = groups.setdefault(enc, {'path': actual, 'dirs': set(), 'mtime': mtime})
        g['dirs'].add(acct_dir)
        g['mtime'] = max(g['mtime'], mtime)
    _s = load_settings()
    pd = _s.get('project_defaults') or {}
    hidden = _c.hidden_projects(_s)
    from .sessions import format_age
    out = []
    for enc, g in groups.items():
        dirs = sorted(g['dirs'], key=lambda d: order.get(d, 999))
        out.append({'path': g['path'],
                    'name': os.path.basename(g['path']) or g['path'],
                    'encoded': enc, 'mtime': g['mtime'],
                    'last_active': format_age(g['mtime']).strip(),
                    'accounts': [names.get(d, os.path.basename(d)) for d in dirs],
                    'primary_cfgdir': dirs[0],
                    'auto_memory': (pd.get(enc) or {}).get('auto_memory') is True,
                    # archived out of the lists, not off the disk — the sidebar
                    # filters on this and the TUI reads the same flag
                    'hidden': enc in hidden,
                    # the TUI's `!` badge condition, verbatim (session_menu.py):
                    # two isfile() per project, negligible beside find_actual_path
                    'set_up': (os.path.isfile(os.path.join(g['path'], 'CLAUDE.md'))
                               or os.path.isfile(store.workfile(
                                   g['path'], 'memory', 'graph.json')))})
    out.sort(key=lambda r: r['mtime'], reverse=True)
    return out


def list_sessions(encoded):
    """Sessions of a project across every account, newest-first.
    [{'sid','title','preview','age','count','account','cfgdir','tokens','provider'}]"""
    from .sessions import (account_folders_for, scan_sessions, load_name,
                           get_session_title, format_age,
                           load_session_providers, resolve_provider)
    from .stats import get_session_stats_cached, _sum_usage, fmt_tok
    out = []
    for acct_name, folder in account_folders_for(encoded):
        cfgdir = os.path.dirname(os.path.dirname(folder))
        rec = load_session_providers(folder)
        for mtime, sid, preview, count in scan_sessions(folder):
            jsonl = store.transcript_path(folder, sid)
            title = load_name(folder, sid) or get_session_title(jsonl) or ''
            tokens = ''
            provider = False
            try:
                st = get_session_stats_cached(jsonl)
                tot = sum(_sum_usage(st).values())
                if tot:
                    tokens = fmt_tok(tot)
                provider = resolve_provider(rec, sid, st)
            except Exception:
                pass
            out.append({'sid': sid, 'title': title, 'preview': preview,
                        'age': format_age(mtime).strip(), 'mtime': mtime,
                        'count': count, 'account': acct_name,
                        'cfgdir': cfgdir, 'tokens': tokens, 'provider': provider})
    out.sort(key=lambda r: r['mtime'], reverse=True)
    return _harnesses.with_home_keys(out)


def _harness_payload():
    """[{id, label, available, homes, caps}] for every harness archeus knows.

    `caps` is the FULL table, not only what is off: the page gating it drives
    reads one key by name, and making it look up a default would put the
    "unlisted means supported" rule in two languages.
    """
    from . import harnesses
    out = []
    for hid in harnesses.ids():
        d = harnesses.descriptor(hid)
        homes = [home for h, home in harnesses._homes() if h == hid]
        out.append({
            'id': hid,
            'label': d['label'],
            'available': bool(harnesses.exe(hid)),
            # can it run archeus's own headless calls (memory, lessons, gen)
            'headless': hid == harnesses.DEFAULT or bool(d.get('headless_argv')),
            'homes': homes,
            # the key the page compares each home by (harnesses.home_key), one per home
            'home_keys': {home: harnesses.home_key(home) for home in homes},
            'caps': {k: list(harnesses.cap(hid, k)) for k in harnesses.CAPS},
        })
    return out


def theme_palettes():
    """Full GUI palette per theme, straight from the authored hex tables.

    Nothing is derived here any more: themes.PALETTES holds every surface as
    real hex, so a named scheme actually looks like itself. The metadata keys
    (label/family/mode/motion) ride along for the settings gallery and the
    ambient motion layer."""
    return {name: dict(pal) for name, pal in _themes.PALETTES.items()}


#: profile fields that are secrets. Reported as `<name>_set: bool` and never
#: sent — the page is readable by anything that reaches the port, so the only
#: safe answer to "what is the key" is that the payload does not carry one.
_PROFILE_SECRETS = ('api_key', 'gateway_target_api_key')


def _public_profile(prof):
    """One profile as the SPA may see it: every field except the credentials,
    plus a boolean saying whether each is set so the form can say 'leave blank
    to keep' instead of silently clearing it."""
    out = {k: v for k, v in prof.items() if k not in _PROFILE_SECRETS}
    for k in _PROFILE_SECRETS:
        out[k + '_set'] = bool(prof.get(k))
    return out


def _clean_profile(body, prev=None):
    """A profile dict from untrusted JSON, or raise BadRequest.

    This is the trust boundary `failover_models` already named: the values land
    in a settings file that two DETACHED daemons read back, and they decide
    which host archeus connects to and which credential it forwards. Validating
    in the daemon instead would be validating after the damage.

    *prev* is the stored profile when editing: an omitted or blank secret KEEPS
    the stored one rather than clearing it, which is how a form that never
    receives the key can still be saved.
    """
    from .gui_api import BadRequest
    from urllib.parse import urlsplit
    prev = prev or {}

    def _url(v, field):
        v = str(v or '').strip()
        if not v:
            return ''
        u = urlsplit(v)
        if u.scheme not in ('http', 'https') or not u.hostname:
            raise BadRequest('%s must be an http:// or https:// URL' % field)
        return v.rstrip('/')

    kind = str(body.get('kind') or '').strip()
    if kind not in ('generic', 'omniroute'):
        raise BadRequest("kind must be 'generic' or 'omniroute'")
    name = str(body.get('name') or '').strip()[:60]
    if not name:
        raise BadRequest('a provider needs a name')
    gw_kind = str(body.get('gateway_kind') or '').strip()
    if gw_kind not in ('', 'openai'):
        raise BadRequest("gateway_kind must be '' or 'openai'")
    raw = body.get('failover_models')
    if isinstance(raw, str):
        raw = raw.replace(',', '\n').split('\n')
    if raw is not None and not isinstance(raw, list):
        raise BadRequest('failover_models must be a list or a string')
    try:
        context_tokens = max(0, min(10_000_000, int(body.get('context_tokens') or 0)))
    except (TypeError, ValueError):
        raise BadRequest('context_tokens must be a number')
    base = _url(body.get('base_url'), 'Base URL')
    if base.lower().endswith('/v1'):
        # the client adds /v1 itself; a base ending in it forwards /v1/v1/...
        raise BadRequest('Base URL must be the host root, without the trailing /v1')
    prof = _c.new_profile(
        id=str(prev.get('id') or body.get('id') or ''),
        name=name, kind=kind,
        base_url=base,
        model=str(body.get('model') or '').strip()[:120],
        context_tokens=context_tokens,
        tool_search=bool(body.get('tool_search')),
        gateway_kind=gw_kind,
        gateway_target_base_url=_url(body.get('gateway_target_base_url'),
                                     'Gateway target URL'),
        failover_models=[str(m).strip() for m in (raw or []) if str(m).strip()][:8],
        failover_quiet=bool(body.get('failover_quiet')),
        # never from the wire: one allocator, and moving a live profile's port
        # would strand the session already talking to it
        port=int(prev.get('port') or 0),
    )
    # a stored key goes with the URL it was saved for: on a new URL it is cleared, never sent
    for k, url in (('api_key', 'base_url'), ('gateway_target_api_key', 'gateway_target_base_url')):
        same_url = prof[url] == str(prev.get(url) or '').rstrip('/')
        prof[k] = str(body.get(k) or '').strip() or (prev.get(k, '') if same_url else '')
    return prof


def _api_provider_save(q, body):
    """Create or update one profile. The ONLY writer of `providers`, which is in
    INTERNAL_SETTINGS precisely so the generic settings loop cannot be it."""
    from .gui_api import BadRequest
    s = load_settings()
    existing = _c.provider_profiles(s)
    prev = next((p for p in existing if p['id'] == str(body.get('id') or '')), None)
    prof = _clean_profile(body, prev)
    if not prof['port']:
        prof['port'] = _c.free_profile_port(s)
    if prev:
        s['providers'] = [prof if p['id'] == prof['id'] else p for p in existing]
    else:
        if len(existing) >= 12:
            raise BadRequest('12 provider profiles is already more than anyone needs')
        s['providers'] = existing + [prof]
        if not s.get('provider_active'):
            s['provider_active'] = prof['id']
    save_settings(s)
    return {'ok': True, 'id': prof['id']}


def _api_provider_delete(q, body):
    """Remove a profile, and drop every pointer to it.

    A dangling `provider_active` or `headless_provider_id` would be read as
    Anthropic by `provider_profile`, which is the right FAILURE but the wrong
    STATE — the setting would keep naming something that does not exist and
    reappear the moment an id was reused."""
    pid = str(body.get('id') or '')
    s = load_settings()
    s['providers'] = [p for p in _c.provider_profiles(s) if p['id'] != pid]
    for k in ('provider_active', 'headless_provider_id'):
        if s.get(k) == pid:
            s[k] = ''
    save_settings(s)
    return {'ok': True}


def state_payload():
    """Everything the SPA needs on load."""
    from .sessions import load_recent_sessions, load_name, get_session_title, format_age
    s = load_settings()
    recent = []
    for r in load_recent_sessions(5):
        enc = r.get('encoded_name', '')
        pf = store.project_folder(r.get('cfgdir'), enc) if enc else ''
        jsonl = store.transcript_path(pf, r['session_id'])
        recent.append({'project': os.path.basename(r['project_path']) or r['project_path'],
                       'path': r['project_path'], 'encoded': r.get('encoded_name', ''),
                       'sid': r['session_id'],
                       'name': (load_name(pf, r['session_id'])
                                or get_session_title(jsonl)
                                or r.get('preview', '') or r['session_id'][:8]),
                       'age': format_age(r['timestamp']).strip() if r.get('timestamp') else '',
                       'cfgdir': r.get('cfgdir') or _c.config_dir})
    from . import models as _m
    _models, _model_labels = _c.models(s.get('default_model', ''),
                                       s.get('default_subagent_model', ''),
                                       s.get('extract_model', ''))
    return {
        'projects': list_projects(),
        'recent': _harnesses.with_home_keys(recent),
        'accounts': [{'name': r['name'], 'dir': r['cfgdir'], 'key': r['cfgdir_key']}
                     for r in _harnesses.with_home_keys(
                         [{'name': n, 'cfgdir': d} for n, d in all_config_dirs()])],
        'active_cfgdir': _c.config_dir,
        'options': {
            # LIVE roster (models.py), floor-backed. The three saved pins ride
            # along so a retired model still renders in the picker instead of
            # reading back as 'default' — the GUI writes ids[idx] on save too.
            'efforts': EFFORTS, 'models': _models, 'model_labels': _model_labels,
            'perms': PERMS, 'perm_labels': PERM_LABELS,
            'perm_profiles': _c.PERM_PROFILES,
            # (level, message) per mode x model — the pair the TUI renders under
            # the permission row. Small enough to precompute; unlike advise() it
            # does not multiply by effort.
            'perm_notes': {p: {m: list(_c.perm_note(p, m)) for m in _models}
                           for p in PERMS},
            'thinking': THINKING_CAPS, 'thinking_labels': THINKING_LABELS,
            'model_cards': _c.model_card_rows(*_models),
            'effort_profiles': _c.EFFORT_PROFILES,
            'presets': [[n, d, f] for n, d, f in _c.launch_presets()],
            'advice': {m: {e: list(_c.advise(m, e)) for e in EFFORTS} for m in _models},
            # ids, not sentences: the launch picker asks only whether the
            # one model in front of you is still offered.
            'model_retired': _m.retired_pins(),
            'frontier': [list(r) for r in _c.frontier_rows()],
        },
        'defaults': {'effort': s.get('default_effort', ''),
                     'model': s.get('default_model', ''),
                     'perm': s.get('default_permission', ''),
                     'max_thinking': s.get('default_max_thinking', ''),
                     'subagent_model': s.get('default_subagent_model', '')},
        'ui_mode': s.get('ui_mode', 'tui'),
        'claude_config_dir': s.get('claude_config_dir', ''),
        'headless_budget_usd': s.get('headless_budget_usd', 0),
        'memory_budget': s.get('memory_budget', 600),
        'gui_shell': s.get('gui_shell', 'auto'),
        'auto_update': s.get('auto_update', 'notify'),
        'notifications': bool(s.get('notifications', True)),
        'plan_model': s.get('plan_model', ''),
        'exec_model': s.get('exec_model', ''),
        'extract_model': s.get('extract_model', ''),
        # Every backend, with BOTH credentials replaced by a boolean. Same
        # treatment otel_headers gets, for the same reason: this payload is
        # readable by anything that reaches the page, and a key that is never
        # sent cannot be read back out of it.
        'providers': [_public_profile(p) for p in _c.provider_profiles(s)],
        'provider_active': s.get('provider_active', ''),
        'headless_provider_id': s.get('headless_provider_id', ''),
        'headless_harness': s.get('headless_harness', ''),
        'headless_harness_model': s.get('headless_harness_model', ''),
        # Which agent CLI each account belongs to, and what that CLI can do.
        # Shipped in the boot payload rather than on its own endpoint: every
        # page needs it before it draws, and a second round trip to learn what
        # to grey out would flash the wrong chrome first.
        'harnesses': _harness_payload(),
        # Everything a new session can start ON, already in picker order, with
        # the capability table each target gates its own controls by. Derived in
        # `harnesses.launch_targets` rather than assembled in the page, because
        # the terminal UI has to open on the same default.
        'launch_targets': _harnesses.launch_targets(),
        'launch_default': _harnesses.default_target(),
        'harnesses_disabled': _harnesses._name_list(s.get('harnesses_disabled')),
        'providers_disabled': _harnesses._name_list(s.get('providers_disabled')),
        'theme': s.get('theme', 'default'),
        'motion': _motion_level(s),
        # 0 = never dragged; the CSS default stays in charge
        'side_w': int(s.get('side_w') or 0),
        'nav_h': int(s.get('nav_h') or 0),
        # '' = wear whatever skin the selected palette names as its default
        'skin': s.get('skin', ''),
        # '' = classic mode (palette x skin). A name = that world, locked.
        'world': s['world'] if isinstance(s.get('world'), str) and s['world'] in _themes.WORLDS else '',
        'stage': _stage_tier(s),
        # 0 = follow whatever the look asks for; 40..100 = an explicit override
        'surface': _surface(s),
        # same convention, for how bright the background is allowed to be
        'brightness': _brightness(s),
        # Flat, and named exactly as /api/settings takes them back. Nested under
        # an 'otel' key they did not match what the settings page read
        # (`ST.otel_enabled`), so every field showed its default however it was
        # configured, and Save wrote those defaults back over the real values.
        'otel_enabled': bool(s.get('otel_enabled')),
        'otel_endpoint': s.get('otel_endpoint', ''),
        'otel_protocol': s.get('otel_protocol', 'http/protobuf'),
        # `otel_headers` is documented as carrying "Authorization=Bearer <token>"
        # and is WRITE-ONLY: a boolean goes out, never the value. It is the same
        # treatment `provider_api_key` gets and the one secret in this payload
        # that had been missed — readable by injected script until the handler
        # escaping was fixed.
        'otel_has_headers': bool(s.get('otel_headers')),
        'themes': theme_palettes(),
        'skins': {n: dict(v) for n, v in _themes.SKINS.items()},
        'worlds': {n: dict(v) for n, v in _themes.WORLDS.items()},
        'classic_skins': list(_themes.CLASSIC_SKINS),
        # the terminal UI's own key list, shipped so the GUI help page and
        # ui._session_key_lines are two renderings of ONE list instead of two
        # hand-typed tables that drift (the GUI's already had).
        'tui_keys': [list(r) for r in _session_menu.key_rows()],
    }


def _motion_level(s):
    """How much motion the GUI runs: 'full' | 'subtle' | 'off'.

    One knob replacing four (theme_motion = which of 26 background renderers,
    theme_motion_scope, theme_motion_bg, theme_motion_intensity). Those keys are
    still *read* so a settings.json written before the overhaul resolves to
    something sensible instead of silently switching a user who had turned the
    old animation off back on. Only 'motion' is written from here on."""
    if s.get('motion') in ('full', 'subtle', 'off'):
        return s['motion']
    # legacy: either off-switch meant "I don't want this moving"
    if s.get('theme_motion') == 'off' or s.get('theme_motion_scope') == 'off':
        return 'off'
    # legacy 'panels' scope = the band only, no gauges in the chrome — the
    # nearest equivalent now is informational motion without the flourishes
    if s.get('theme_motion_scope') == 'panels':
        return 'subtle'
    return 'full'


def _surface(s):
    """How opaque the panels are, as a percentage — or 0 for "ask the look".

    Every look ships an `op` chosen for its own scene, but how much background
    you want showing through your working surfaces is a taste question and a
    per-monitor one, so it is exposed. Clamped at 40: below that the text starts
    fighting the scene behind it whatever the look says."""
    try:
        v = int(s.get('surface') or 0)
    except (TypeError, ValueError):
        return 0
    return 0 if v <= 0 else max(40, min(100, v))


def _brightness(s):
    """How bright the animated background may get, as a percentage of what the
    skin asks for — or 0 for "ask the look".

    Every skin ships a `calm` value, and `calm` is a ceiling: it mixes the scene
    back toward the page background so the background stays a ground rather than
    a competitor to the text. That ceiling was tuned once, against one verdict
    ("overstimulating, confonde") and later against the opposite one ("too dim,
    I can't see anything") — which is the signature of a taste question wearing
    a constant's clothes. Two monitors, two rooms, two people.

    So it is exposed, and it SCALES rather than replaces: 100 means exactly what
    the skin authored, so the looks keep their relative brightness at every
    setting instead of flattening to one number. The clamp is generous at the
    top because the scene's own ceiling (0.95, in stage.js) is the real limit;
    it is 40 at the bottom because below that a scene is indistinguishable from
    `stage: off`, which is its own setting and a cheaper one."""
    try:
        v = int(s.get('brightness') or 0)
    except (TypeError, ValueError):
        return 0
    return 0 if v <= 0 else max(40, min(220, v))


def _stage_tier(s):
    """How much of the animated background runs: 'cinematic' | 'lite' | 'off'.

    Separate from `motion` on purpose. `motion` governs the UI's own
    transitions, which everyone wants some of; the stage is a second GPU surface
    in a shell with a documented surface-tearing history, so it needs its own
    switch that can be turned down without also flattening the interface.

    motion:off still forces it off — someone who has asked for no animation has
    not asked for a 3D background."""
    if _motion_level(s) == 'off':
        return 'off'
    t = s.get('stage')
    # Default is `lite`, not `cinematic`. The first cut shipped bloom on by
    # default and the verdict was "overstimulating, confonde" — both users then
    # picked the one skin with no background at all. The scene still runs; it
    # just stops competing with the text. Bloom is opt-in now.
    return t if t in _themes.STAGE_TIERS else 'lite'


def launch_session(path, encoded, choice, opts, want_pid=False):
    """Spawn claude.exe in a NEW console window. Returns (ok, error).

    `want_pid=True` returns (ok, error, pid) instead — the loops board needs a
    handle on the console it started, because a `/loop` lives inside its session
    and stopping it from outside means ending that process tree. The default
    shape is unchanged so the two existing callers stay as they are."""
    from .main import build_launch_command
    from .gui_api import known_repo_dir
    # `path` arrives in a request body and becomes a subprocess cwd; validate
    # before spawning, not after.
    def _out(ok, err, pid=0):
        return (ok, err, pid) if want_pid else (ok, err)
    resolved = known_repo_dir(path)
    if not resolved:
        return _out(False, 'not a directory: %s' % (path or '(empty)'))
    path = resolved
    try:
        args, env, proj_folder = build_launch_command(path, encoded, choice, opts)
    except RuntimeError as e:
        return _out(False, str(e))
    title = f'claude — {os.path.basename(path) or path}'
    # CREATE_NEW_CONSOLE directly (inside proc.spawn_terminal): the old
    # `cmd /c start …` chain, spawned from a windowless GUI process, produced a
    # broken/transparent console window under Windows Terminal.
    from . import proc
    p, err = proc.spawn_terminal(args, cwd=path, env=env, title=title,
                                 keep_open=args is None)
    if err:
        return _out(False, err)
    try:
        from . import workspace
        workspace.update_manifest(path, proj_folder, 'launch', choice=choice,
                                  opts={k: opts.get(k) for k in ('effort', 'model', 'perm')})
    except Exception:
        pass
    return _out(True, '', getattr(p, 'pid', 0) or 0)


def rename_session(encoded, cfgdir, sid, name):
    from .sessions import save_name
    folder = store.project_folder(cfgdir, encoded)
    if not os.path.isdir(folder):
        return False
    save_name(folder, sid, name)
    return True


# ── HTTP layer ───────────────────────────────────────────────

#: Per-run secret. Handed to the SPA by rewriting the page at send time, so it
#: never lands on disk, in a URL the user might paste, or in a previous run's
#: browser history. Tests read this rather than hardcoding a value.
TOKEN = secrets.token_urlsafe(24)

#: a socket read or write that stalls this long drops the connection, so a client
#: that stops mid-request cannot hold one of the MAX_CONNECTIONS slots forever
REQUEST_TIMEOUT_S = 30.0
#: total time from accept until a request is dispatched (request line, headers,
#: body). A per-read timeout alone is reset by every byte a drip client sends.
REQUEST_DEADLINE_S = 10.0
#: most of a refused POST body read before any auth check; a larger one closes the
#: connection after the refusal, so an unauthenticated peer cannot pin a thread on it
REFUSE_DRAIN = 64 * 1024


def _refuse_constant(token):
    """json.loads takes NaN and Infinity by default, and int(Infinity) is an
    OverflowError that the handlers do not map, so it came back as a 500."""
    raise ValueError('non-finite number not accepted: %s' % token)


class _Handler(BaseHTTPRequestHandler):
    timeout = REQUEST_TIMEOUT_S

    def log_message(self, *a):   # silence per-request stderr noise
        pass

    def setup(self):
        super().setup()
        self._deadline = threading.Timer(REQUEST_DEADLINE_S, self._cut)
        self._deadline.daemon = True
        self._deadline.start()

    def _cut(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self._deadline.cancel()
        super().finish()

    def _single(self, name):
        """The one value of a guarded header, '' when absent, None when it is sent
        more than once: a repeated copy is refused whichever one a reader would pick."""
        vals = self.headers.get_all(name) or ['']
        return vals[0] if len(vals) == 1 else None

    def _send(self, code, body, ctype='application/json', cache=None):
        if isinstance(body, bytes):
            data = body
        else:
            try:
                data = json.dumps(body, allow_nan=False).encode('utf-8')
            except ValueError:          # a NaN or Infinity is not JSON: refuse, never write it
                code, data = 500, b'{"error":"the reply held a non-finite number"}'
        self.send_response(code)
        self.send_header('Content-Type', f'{ctype}; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', cache or 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        # Everything the SPA loads is served from this origin; 'unsafe-inline'
        # is needed because app.js/app.css are inlined into the page string and
        # the markup uses onclick= attributes throughout.
        self.send_header('Content-Security-Policy',
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def _drain(self, n):
        """Discard n bytes of request body in fixed-size chunks."""
        left = n
        while left > 0:
            chunk = self.rfile.read(min(65536, left))
            if not chunk:
                return
            left -= len(chunk)

    def _refuse_unframed(self, code, body):
        """Refuse a POST whose body has no usable length, so its end is unknown: take
        what the peer sends (at most REFUSE_DRAIN, 1 s idle) before the reply. Closing
        with bytes unread resets the connection on Windows and the client loses the
        refusal, the same race _refuse drains against."""
        self.close_connection = True
        self.connection.settimeout(1.0)
        try:
            left = REFUSE_DRAIN
            while left > 0:
                chunk = self.rfile.read1(left)
                if not chunk:
                    break
                left -= len(chunk)
        except OSError:
            pass
        self._send(code, body)

    def _host_ok(self):
        """A DNS-rebound request reaches us with the attacker's hostname in Host
        — this is the check that stops it. Runs even on the unguarded routes."""
        host = (self._single('Host') or '').strip().lower()
        port = self.server.server_address[1]
        return host in ('127.0.0.1:%d' % port, 'localhost:%d' % port,
                        '[::1]:%d' % port)

    def _fetch_metadata_ok(self):
        """The middle layer the module doc promises, and the one that still holds
        if the token ever leaks.

        It cannot be `failover.py`'s check — that one rejects Sec-Fetch/Origin
        outright, which is right there (Claude Code's HTTP client sends none of
        them) and fatal here, because the SPA's own fetch() sends both. So this
        is an allowlist rather than a rejection: same-origin only."""
        port = self.server.server_address[1]
        sfs = self._single('Sec-Fetch-Site')
        if sfs is None or (sfs and sfs not in ('same-origin', 'none')):
            return False
        org = self._single('Origin')
        if org is None:
            return False
        return not org or org.lower() in (
            'http://127.0.0.1:%d' % port, 'http://localhost:%d' % port)

    def _token_ok(self, got):
        """latin-1, because that is how http.client decoded the header. A
        non-ASCII byte in it makes compare_digest raise TypeError, which escapes
        into socketserver.handle_error and prints a traceback the log_message
        silencer does not cover — free log noise for an unauthenticated peer."""
        return hmac.compare_digest(str(got or '').encode('latin-1', 'replace'),
                                   TOKEN.encode('latin-1'))

    def _refuse(self, code, body):
        """A refusal. A POST's declared body is read first: a reply sent with bytes
        still unread resets the connection on Windows, and the client then never
        sees the refusal (the same reason proxy_base.deny drains)."""
        if self.command == 'POST':
            lengths = self.headers.get_all('Content-Length') or []
            digits = lengths[0].strip() if len(lengths) == 1 else ''
            if digits.isascii() and digits.isdigit() and len(digits) <= 12:    # no int() on an unbounded digit run
                n = int(digits)
                self._drain(min(n, REFUSE_DRAIN))
                if n > REFUSE_DRAIN:
                    self.close_connection = True
            elif digits:
                self.close_connection = True
        self._send(code, body)

    def _guard(self):
        """Reject anything a cross-origin page could send (see module doc)."""
        if not self._host_ok():
            self._refuse(403, {'error': 'bad host'})
            return False
        if not self._fetch_metadata_ok():
            self._refuse(403, {'error': 'cross-site request'})
            return False
        if not self._token_ok(self._single('X-Archeus')):
            self._refuse(403, {'error': 'missing or bad X-Archeus header'})
            return False
        return True

    def do_GET(self):
        self._deadline.cancel()
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self._host_ok():
            self._send(403, {'error': 'bad host'})
            return
        if u.path == '/':
            # The token is not a header here — a top-level navigation cannot
            # carry one — so it rides the query string, exactly as /graph does.
            # Serving this page unauthenticated would hand TOKEN to any local
            # socket peer, which is the one case TOKEN exists to close.
            if not self._token_ok(q.get('k')):
                self._send(403, {'error': 'missing or bad token'})
                return
            from .gui_html import PAGE
            page = PAGE.replace('__ARCHEUS_TOKEN__', TOKEN)
            self._send(200, page.encode('utf-8'), ctype='text/html')
            return
        if u.path == '/graph':
            # Opened with window.open(), so it cannot carry a header — the token
            # rides the query string instead.
            if not self._token_ok(q.get('k')):
                self._send(403, {'error': 'missing or bad token'})
                return
            self._serve_graph(q)
            return
        if u.path == '/flow':
            # Same position as /graph and for the same reason: window.open()
            # cannot attach the X-Archeus header, so the token rides the query
            # string and is checked here rather than in _guard().
            if not self._token_ok(q.get('k')):
                self._send(403, {'error': 'missing or bad token'})
                return
            self._serve_flow(q)
            return
        if u.path == '/favicon.ico':
            self._serve_icon()
            return
        if u.path.startswith('/vendor/'):
            self._serve_vendor(u.path[len('/vendor/'):])
            return
        if not self._guard():
            return
        if u.path.startswith('/api/job/'):
            from .gui_api import job_status
            st = job_status(u.path.rsplit('/', 1)[1])
            self._send(200 if st else 404, st or {'error': 'no such job'})
            return
        from . import gui_api
        fn = _LOCAL_GET.get(u.path) or gui_api.GET_ROUTES.get(u.path)
        if fn is None:
            self._send(404, {'error': 'not found'})
            return
        self._api('GET', u.path, fn, q, None)

    def _api(self, verb, path, fn, q, body):
        """One place where an endpoint's result — or its failure — becomes a
        response. The hardcoded routes used to bypass this and let an exception
        reach BaseHTTPRequestHandler, which answers with an HTML traceback the
        SPA's resp.json() then chokes on."""
        from . import gui_api
        import time
        t0 = time.time()
        try:
            out = gui_api.call(fn, q, body)
        except gui_api.BadRequest as e:
            self._send(400, {'error': str(e)})
            return
        except gui_api.Conflict as e:
            self._send(409, e.body)
            return
        except ValueError as e:
            # store.project_folder rejecting a name that could not have come
            # from the encoder is the caller's fault, not ours
            self._send(400, {'error': str(e)})
            return
        except Exception:
            _c.log.exception('gui api %s %s failed', verb, path)
            self._send(500, {'error': 'internal error (see archeus log)'})
            return
        dt = time.time() - t0
        if dt > 0.5:
            _c.log.warning('gui api %s %s slow: %.2fs', verb, path, dt)
        self._send(200, out)

    def _serve_icon(self):
        """The app icon, as the page's favicon — which is the ONLY icon most
        installs ever get.

        PyQt6 is optional, so a plain `pip install archeus` opens the GUI as an
        Edge `--app` window instead: a real taskbar entry whose icon is the
        page's favicon, and the page had none, so it took Edge's. A browser tab
        took the default globe. The mark shipped inside the package all along —
        nothing was reading it unless PyQt6 happened to be installed.

        Before `_guard()`, for the same reason `/vendor/` is: a `<link
        rel=icon>` cannot attach the X-Archeus header, and a browser asks for
        `/favicon.ico` on its own with no headers at all. It is a public logo.
        """
        from .config import app_icon_path
        p = app_icon_path()
        try:
            with open(p, 'rb') as f:
                data = f.read()
        except OSError:
            self._send(404, {'error': 'not found'})
            return
        self._send(200, data, ctype='image/x-icon',
                   cache='public, max-age=604800, immutable')

    def _serve_vendor(self, rel):
        """Vendored browser libraries (three.js, anime.js) — see gui_html.

        Deliberately BEFORE _guard(): a <script src> cannot attach the
        X-Archeus header, so a guarded route would 403 every module fetch.
        Nothing is exposed by that — these are public MIT libraries, byte-identical
        to their npm originals, and the allowlist is a dict built by walking
        web/vendor at import, so a traversal attempt is simply a miss.

        Cached hard: ~890KB of pinned, immutable library code should be fetched
        once, not on every reload."""
        from .gui_html import vendor_asset
        got = vendor_asset(rel)
        if got is None:
            self._send(404, {'error': 'not found'})
            return
        data, ctype = got
        self._send(200, data, ctype=ctype,
                   cache='public, max-age=604800, immutable')

    def _serve_graph(self, q):
        try:
            from . import connections
            from .gui_api import known_project_dir
            path, enc = q.get('path', ''), q.get('enc', '')
            path = known_project_dir(path)
            if not path:
                self._send(400, {'error': 'path is not a known project folder'})
                return
            if enc and (os.sep in enc or '/' in enc or enc in ('.', '..')):
                self._send(400, {'error': 'bad enc'})
                return
            proj_folder = store.project_folder(None, enc) if enc else None
            g = connections.build_hierarchy(path, proj_folder)
            try:
                mem = connections.build_memory_hierarchy(path, proj_folder)
            except Exception:
                mem = None
            self._send(200, connections.render_html(g, memory=mem).encode('utf-8'),
                       ctype='text/html')
        except ValueError as e:
            self._send(400, {'error': str(e)})
        except Exception:
            _c.log.exception('gui /graph failed')
            self._send(500, {'error': 'internal error (see archeus log)'})

    def _serve_flow(self, q):
        """One session as a flow graph.

        TWO answers on ONE route: the page, and — when that page's follow poll
        adds `since=` — the events after that offset as JSON. A separate poll
        endpoint would mean a second guard to keep in step with this one, and
        the page is already holding the only credential either would need.

        `_folder` + `transcript_path` is the harness-correct pair (a Codex
        thread is not a file named after its id), and `cfgdir` is validated
        against the enumerated homes because here, outside `gui_api.call`,
        `PARAM_CHECKS` is not doing it for us.
        """
        from . import flowgraph, gui_api
        try:
            enc, sid = q.get('enc', ''), q.get('sid', '')
            cfgdir = q.get('cfgdir') or None
            if not store.is_encoded(enc) or not store.is_encoded(sid):
                self._send(400, {'error': 'bad enc or sid'})
                return
            if cfgdir and not gui_api._cfgdir_ok(cfgdir):
                self._send(400, {'error': 'unknown config dir'})
                return
            path = store.transcript_path(gui_api._folder(cfgdir, enc), sid)
            if not path or not os.path.isfile(path):
                self._send(404, {'error': 'no transcript for that session'})
                return
            hid = flowgraph.harness_of(path)
            if 'since' in q:
                try:
                    since = max(0, int(q['since']))
                except ValueError:
                    since = 0
                evs, nxt = flowgraph.tail_events(path, since, harness=hid)
                self._send(200, {'events': evs, 'offset': nxt})
                return
            evs, _nxt = flowgraph.tail_events(path, 0, harness=hid)
            meta = flowgraph.session_meta(path, evs, harness=hid, sid=sid,
                                          project=q.get('project') or '')
            self._send(200, flowgraph.render_flow_html(evs, meta, poll='1')
                       .encode('utf-8'), ctype='text/html')
        except ValueError as e:
            self._send(400, {'error': str(e)})
        except Exception:
            _c.log.exception('gui /flow failed')
            self._send(500, {'error': 'internal error (see archeus log)'})

    def do_POST(self):
        if not self._guard():
            return
        if self.headers.get_all('Transfer-Encoding'):
            self._refuse_unframed(400, {'error': 'chunked or transfer-encoded body is not accepted'})
            return
        lengths = self.headers.get_all('Content-Length') or ['0']
        try:
            n = int(lengths[0]) if len(lengths) == 1 else -1
        except ValueError:
            n = -1
        if n < 0:
            self._refuse_unframed(400, {'error': 'bad content-length'})
            return
        if n > MAX_BODY:
            # Content-Length was trusted verbatim and read unbounded: one
            # request could pin as much memory as it liked.
            #
            # The oversized body still has to be drained in bounded chunks
            # before answering. Replying and closing while the client is still
            # writing resets the connection, and the client then sees a socket
            # error instead of the 413 — which is how this first showed up: the
            # test passed alone and failed in a full run.
            self._drain(min(n, MAX_DRAIN))
            self.close_connection = True
            self._send(413, {'error': 'body too large'})
            return
        try:
            body = json.loads(self.rfile.read(n) or b'{}', parse_constant=_refuse_constant)
        except Exception:
            self._send(400, {'error': 'bad json'})
            return
        self._deadline.cancel()
        if not isinstance(body, dict):
            self._send(400, {'error': 'body must be a JSON object'})
            return
        u = urlparse(self.path)
        if u.path.startswith('/api/job/') and u.path.endswith('/decide'):
            from .gui_api import job_decide
            jid = u.path.split('/')[3]
            ok = job_decide(jid, bool(body.get('apply')))
            self._send(200 if ok else 404, {'ok': ok})
            return            # without this the 404 below is written too, on the
                              # same socket — one request, two responses
        elif u.path.startswith('/api/job/') and u.path.endswith('/cancel'):
            from .gui_api import job_cancel
            jid = u.path.split('/')[3]
            ok = job_cancel(jid)
            self._send(200 if ok else 404, {'ok': ok})
            return
        from . import gui_api
        fn = _LOCAL_POST.get(u.path) or gui_api.POST_ROUTES.get(u.path)
        if fn is None:
            self._send(404, {'error': 'not found'})
            return
        self._api('POST', u.path, fn, {}, body)


# ── the endpoints that live here rather than in gui_api ──────
# Same (q, body) -> dict shape as every other route, so they go through the
# same parameter checks and the same error mapping. Held apart from gui_api's
# tables only because they call this module's launch/rename/settings helpers.

def _api_state(q, body):
    return state_payload()


def _api_sessions(q, body):
    return {'sessions': list_sessions(q.get('enc', ''))}


def _api_launch(q, body):
    # 'provider' is the routed model id the launch modal offers. It was missing
    # from this allowlist for as long as the field has existed, so the GUI
    # posted it and this line dropped it — the session opened on Anthropic with
    # the picker having said otherwise. Same failure the bat launcher had for
    # its own reason (no field in the choice line); two paths, one symptom.
    opts = {'effort': '', 'model': '', 'perm': '', 'sandbox': '', 'name': '',
            'worktree': '', 'agent': '', 'agents_json': '', 'cfgdir': '',
            'max_thinking': '', 'subagent_model': '',
            'provider': '', 'provider_model': ''}
    raw_opts = body.get('opts') or {}
    if not isinstance(raw_opts, dict):
        from .gui_api import BadRequest
        raise BadRequest('opts must be an object')
    opts.update({k: str(v) for k, v in raw_opts.items() if k in opts})
    from .gui_api import BadRequest, _cfgdir_ok
    if opts['cfgdir'] and not _cfgdir_ok(opts['cfgdir']):
        raise BadRequest('not a known home folder')
    from . import harnesses as _h
    # perm and effort are validated by the harness builder on both the TUI and GUI paths
    vocab = _h.of(opts['cfgdir'] or None)
    if opts['sandbox'] and opts['sandbox'] not in vocab['sandboxes']:
        raise BadRequest('unknown sandbox')
    ok, err = launch_session(body.get('path', ''), body.get('enc', ''),
                             body.get('choice', 'new'), opts)
    if not ok:
        # a bad path or an unlaunchable choice is the caller's mistake; it used
        # to come back as a 500 that read like the server had broken
        from .gui_api import BadRequest
        raise BadRequest(err)
    return {'ok': True, 'error': ''}


def _api_rename(q, body):
    # cfgdir is the caller's, and store.project_folder joins it as given: this is
    # the one cfgdir-consuming route on this surface that WRITES, so it takes the
    # same two lines the launch route has (gui.py:1004-1006) before it gets there.
    from .gui_api import BadRequest, _cfgdir_ok
    if body.get('cfgdir') and not _cfgdir_ok(body['cfgdir']):
        raise BadRequest('not a known home folder')
    ok = rename_session(body.get('enc', ''), body.get('cfgdir', ''),
                        body.get('sid', ''), body.get('name', ''))
    if not ok:
        raise BadRequest('could not rename that session')
    return {'ok': True}


#: DERIVED from the one canonical registry, minus the keys with an explicit
#: owner. A sixth hand-maintained table would be a copy of _DEFAULT_SETTINGS
#: that falls behind it — `claude_config_dir` and the paths were accepted here
#: and had no control for exactly that reason.
#: TUI only (owner decision Q220): the editor and every *_exe name a program
#: that archeus later runs, so they are set in the TUI and never cross the GUI
#: wire, in either direction.
_TUI_ONLY_SETTINGS = ('editor', 'claude_exe', 'codex_exe', 'pi_exe')
_SETTING_KEYS = tuple(sorted(set(_c._DEFAULT_SETTINGS) - _c.INTERNAL_SETTINGS
                             - set(_TUI_ONLY_SETTINGS)))


def _check_setting_type(k, v):
    """A key whose default fixes a type (int, float, bool or str) refuses a value of
    another type: stored as-is it breaks whatever reads it later. A None default
    stays free-form. bool is refused for int and float, since it is an int here."""
    want = type(_c._DEFAULT_SETTINGS[k])
    if want not in (int, float, bool, str):
        return
    if want in (int, float):
        ok = isinstance(v, (int, float) if want is float else int) and not isinstance(v, bool)
    else:
        ok = isinstance(v, want)
    if not ok:
        from .gui_api import BadRequest
        raise BadRequest('%s must be %s' % (k, want.__name__))

#: settings that name a directory: refused when it does not exist, the way the
#: TUI refuses it (ui.py), so a save cannot silently pin something broken.
_PATH_SETTINGS = {'claude_config_dir': 'dir'}


@_c.edits_settings
def _api_settings(q, body):
    from .gui_api import BadRequest
    for k in _TUI_ONLY_SETTINGS:
        if k in body:
            raise BadRequest('%s is set in the TUI, not from the GUI' % k)
    s = load_settings()
    if body.get('ui_mode') in ('tui', 'gui'):
        s['ui_mode'] = body['ui_mode']
    for k, kind in _PATH_SETTINGS.items():
        v = os.path.expanduser(os.path.expandvars(str(body.get(k) or '').strip()))
        if v and not (os.path.isfile(v) if kind == 'file' else os.path.isdir(v)):
            raise BadRequest('%s: no such %s — %s' % (k, kind, v[:120]))
    for k in _SETTING_KEYS:
        if k in body:
            _check_setting_type(k, body[k])
            s[k] = body[k]
    # a dollar cap on archeus's own headless calls: its own owner because it
    # is the one float, and an unclamped one silently disables the cap
    if 'headless_budget_usd' in body:
        try:
            budget = float(body['headless_budget_usd'] or 0)
        except (TypeError, ValueError):
            raise BadRequest('headless_budget_usd must be a number')
        if not budget >= 0:
            raise BadRequest('headless_budget_usd must be zero or more')
        s['headless_budget_usd'] = min(1000.0, budget)
    # memory limits are read by the detached memory worker and bound what it
    # may SPEND, so they are clamped here rather than trusted off the wire.
    # 0/blank means "no cap", which the backend spells as None.
    if 'memory_max_calls' in body:
        try:
            n = int(body['memory_max_calls'] or 0)
        except (TypeError, ValueError):
            raise BadRequest('memory_max_calls must be a whole number')
        s['memory_max_calls'] = max(1, min(500, n)) if n > 0 else None
    if 'memory_max_entities' in body:
        try:
            s['memory_max_entities'] = max(50, min(20000,
                                                   int(body['memory_max_entities'] or 500)))
        except (TypeError, ValueError):
            raise BadRequest('memory_max_entities must be a whole number')
    # Chrome geometry is user input that decides layout on the NEXT boot, so a
    # junk value would render an unusable window with no obvious way back.
    # Clamped and typed here rather than trusted from the client.
    for key, lo, hi in (('side_w', 210, 520), ('nav_h', 34, 900)):
        if key in body:
            try:
                v = int(body[key] or 0)
            except (TypeError, ValueError):
                v = 0
            s[key] = 0 if v <= 0 else max(lo, min(hi, v))
    # api_key only overwritten when the user actually typed a new one — never
    # blanked by a settings-save round-trip that omits it because the frontend
    # never receives the raw key back to resubmit
    if not save_settings(s):
        return {'ok': False, 'error': 'settings.json could not be written; not saved'}
    # The rotation mode chip IS the switch for the StopFailure hook — a second
    # toggle for the mechanism that implements a policy is a second thing to get
    # out of step with it.
    if 'rotate_mode' in body:
        from . import rotate
        rotate.ensure_hook()
    return {'ok': True}


_LOCAL_GET = {'/api/state': _api_state, '/api/sessions': _api_sessions}
_LOCAL_POST = {'/api/launch': _api_launch, '/api/rename': _api_rename,
               '/api/settings': _api_settings,
               '/api/provider/save': _api_provider_save,
               '/api/provider/delete': _api_provider_delete}


#: the biggest thing the SPA legitimately posts is an edited system prompt or a
#: plan; a megabyte is far above that and far below "pin all the memory"
MAX_BODY = 1024 * 1024

#: how much of an over-sized body is drained before the connection is dropped.
#: Bounded, so this is not itself the unbounded read it exists to prevent.
MAX_DRAIN = 8 * 1024 * 1024

#: ThreadingHTTPServer starts one thread per connection with no ceiling. The
#: SPA opens a handful; anything past this is a client that has gone wrong.
MAX_CONNECTIONS = 32
#: Connections waiting up to 5 s for a slot; past this they are dropped at once.
MAX_WAITERS = 64


#: How to close the window, registered by whichever shell owns it and read by
#: POST /api/quit. It exists for one caller: finishing a staged self-upgrade,
#: which cannot install while the console script it replaces is the running
#: process. None means there is nothing a request can close — which is also
#: what makes the endpoint inert under test, where no shell ever runs.
QUIT_HOOK = None


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    # Same policy as proxy_base.Server: on Windows SO_REUSEADDR would let a local
    # process take this port first, so the bind is exclusive instead.
    allow_reuse_address = not sys.platform.startswith('win')

    def server_bind(self):
        if sys.platform.startswith('win'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        _c.log_request_error('gui', client_address)

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self._slots = threading.BoundedSemaphore(MAX_CONNECTIONS)
        self._waiters = threading.BoundedSemaphore(MAX_WAITERS)
        self._parked = 0
        self._parked_lock = threading.Lock()

    def _park(self, delta):
        with self._parked_lock:
            self._parked += delta

    def server_close(self):
        # The two background loops outlive the server otherwise: closing the
        # socket says nothing to a thread parked in a sleep.
        # each stop on its own: one that raises, or whose module fails to import, must not skip the others
        stops = []
        try:
            from .gui_api import cancel_running_jobs, stop_auto_memory_scheduler
            stops += [cancel_running_jobs, stop_auto_memory_scheduler]
        except Exception:
            _c.log.exception('gui: importing gui_api stops failed')
        try:
            from .usage import stop_background
            stops.append(stop_background)
        except Exception:
            _c.log.exception('gui: importing usage stop failed')
        for stop in stops:
            try:
                stop()
            except Exception:
                _c.log.exception('gui: stopping background loops failed')
        super().server_close()

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def process_request(self, request, client_address):
        # Runs on the accept thread: never wait here. A full house hands the
        # connection to a waiter thread that keeps the old 5 s queue. A freed
        # slot goes to a parked waiter first, or new arrivals starve it.
        if not self._parked and self._slots.acquire(blocking=False):
            self._start_request(request, client_address)
        elif self._waiters.acquire(blocking=False):
            self._park(1)
            try:
                threading.Thread(target=self._queue_request,
                                 args=(request, client_address), daemon=True).start()
            except BaseException:
                self._park(-1)
                self._waiters.release()     # no waiter thread, so its finally never releases
                self.shutdown_request(request)
                raise
        else:
            self.shutdown_request(request)      # past the waiter queue a connection is dropped, not given a thread

    def _queue_request(self, request, client_address):
        try:
            got = self._slots.acquire(timeout=5)
        finally:
            self._park(-1)
            self._waiters.release()
        if not got:
            self.shutdown_request(request)
            return
        self._start_request(request, client_address)

    def _start_request(self, request, client_address):
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.shutdown_request(request)
            self._slots.release()   # no thread started, so its finally never releases
            raise


def make_server(port=0):
    """Bind 127.0.0.1:<port> (0 = ephemeral). Returns the server object."""
    return _Server(('127.0.0.1', port), _Handler)


#: a Chromium that accepts --app=<url>, for the chromeless standalone window.
#: Absolute paths on Windows (Edge is not on PATH there); a name lookup
#: elsewhere. Falls back to a plain browser tab when none is found.
if os.name == 'nt':
    _EDGE_PATHS = (
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    )
elif sys.platform == 'darwin':
    _EDGE_PATHS = (
        '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
        '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    )
else:
    import shutil as _shutil
    _EDGE_PATHS = tuple(p for p in (
        _shutil.which('microsoft-edge'), _shutil.which('google-chrome'),
        _shutil.which('chromium'), _shutil.which('chromium-browser')) if p)


#: a second --gui waits this long for a first instance that has no url recorded yet
_CLAIM_WAIT_S = 5.0
#: a claim with no pid or url this young is a holder still writing it, not a stale one
_CLAIM_WRITING_S = 5.0
#: a busy holder can miss one probe of its page: a second probe this much later decides
_PROBE_GAP_S = 2.0
#: one probe of a recorded page waits this long; a page that still misses two probes gets
#: a third at three times this (Q150)
_PROBE_TIMEOUT_S = 0.5
#: a refused claim older than this is named as safe to delete by hand (Q156); never removed here
_GARBLED_HINT_S = 3600
#: the claim this process holds while run_gui runs
_CLAIM_PATH = None


def _claim_path():
    """`<ARCHEUS_HOME>/gui.claim`: one archeus GUI per home (Q113)."""
    from archeus.infra import paths
    return os.path.join(paths.archeus_home(), 'gui.claim')


def _read_claim(path):
    try:
        with open(path, encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) else None


class _ClaimRefused(Exception):
    """A claim that proves neither a live nor a gone holder: start nothing, evict nothing.
    holder_alive: the claim's pid is alive, so the 'safe to delete' hint must not be given."""

    def __init__(self, msg, holder_alive=False):
        super().__init__(msg)
        self.holder_alive = holder_alive


def _url_ok(url):
    if not isinstance(url, str):
        return False
    try:
        u = urlparse(url)
        port = u.port        # ValueError for a non-numeric or out-of-range port
    except ValueError:
        return False
    # only the shape _record_url writes: anything else would be probed, fail, and evict a live holder
    return u.scheme == 'http' and u.hostname == '127.0.0.1' and port is not None


def _holder_verdict(rec, path):
    """The one verdict both holder checks read: 'live', 'gone', 'silent' (a recorded
    page that refuses; only the probes in _holder_gone can call it gone), or 'unknown'
    (no stat, or a malformed url: not proof the holder is live, not proof it is gone)."""
    pid = rec.get('pid')
    # no pid: liveness is unknown, not 'gone' (a hand-edited or still-writing claim)
    alive = _proc.pid_alive(pid) if pid is not None else None
    if alive is False:
        return 'gone'
    if 'url' in rec and not _url_ok(rec['url']):
        return 'unknown'
    if rec.get('url'):
        return 'live' if _answers(rec['url']) else 'silent'
    if alive is not None:
        return 'live'
    if path is None:      # no claim file to stat: not proof either way
        return 'unknown'
    try:
        return 'live' if time.time() - os.path.getmtime(path) < _CLAIM_WRITING_S else 'gone'
    except OSError:
        return 'unknown'


def _take_claim(path, evicted=False):
    """None when this process now holds the claim, else the live holder's record
    ({} when the claim changed hands twice during this call, or a young empty claim is
    still being written). Raises _ClaimRefused when the claim cannot be read or created,
    or proves neither a live nor a gone holder (Q150). evicted: a stale claim was
    evicted before this call, so the refusal says so instead of 'nothing evicted'."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tail = ('the stale claim was evicted and another one took its place' if evicted
            else 'nothing evicted')
    for _ in range(2):
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL
                         | getattr(os, 'O_BINARY', 0), 0o600)
        except FileExistsError:
            rec = _read_claim(path)
            if rec is None:
                if not os.path.exists(path):
                    continue
                if _claim_is_writing(path):
                    return {}     # a holder has just created it and is still writing it
                raise _ClaimRefused(f'archeus GUI not started: claim {path} cannot be read, '
                                    f'its holder is unknown; {tail}')
            verdict = _holder_verdict(rec, path)
            if verdict == 'unknown':
                raise _ClaimRefused(f'archeus GUI not started: claim {path} has no usable pid '
                                    f'or url, its holder is unknown; {tail}',
                                    holder_alive=_proc.pid_alive(rec.get('pid')) is True)
            if verdict != 'gone':
                return rec
            with contextlib.suppress(OSError):
                os.unlink(path)
            continue
        except OSError as e:
            raise _ClaimRefused(f'archeus GUI not started: cannot create claim {path}: {e}') from e
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                f.write(json.dumps({'pid': os.getpid()}))
        except OSError as e:
            with contextlib.suppress(OSError):
                os.unlink(path)     # the 0-byte file this call created
            raise _ClaimRefused(f'archeus GUI not started: cannot write claim {path}: {e}') from e
        return None
    return {}


def _claim_is_writing(path):
    """A 0-byte claim this young: its holder created it and has not written the pid yet."""
    try:
        return os.path.getsize(path) == 0 and not _claim_older_than(path, _CLAIM_WRITING_S)
    except OSError:
        return False


def _answers(url, timeout=None):
    # A pid can be reused, and a port can pass to another program: the token url goes
    # only to a loopback page that refuses an unauthenticated GET with archeus's own 403.
    # AttributeError: a non-string url from a hand-edited claim
    if timeout is None:
        timeout = _PROBE_TIMEOUT_S     # read now, so a changed constant is honoured
    try:
        u = urlparse(url)
        if u.hostname != '127.0.0.1':  # the hosts _url_ok accepts, and no others
            return False
        conn = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
        try:
            conn.request('GET', '/')
            resp = conn.getresponse()
            body = resp.read(4096)
        finally:
            conn.close()
        return resp.status == 403 and json.loads(body).get('error') == 'missing or bad token'
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
        return False


def _holder_gone(holder):
    """A dead pid, or a recorded page that refuses two probes (_PROBE_GAP_S apart) and a
    third at three times the timeout. Anything else is not gone."""
    verdict = _holder_verdict(holder, None)
    if verdict == 'silent':
        time.sleep(_PROBE_GAP_S)
        verdict = _holder_verdict(holder, None)
    if verdict == 'silent':
        time.sleep(_PROBE_GAP_S)       # a busy holder gets a gap before the longer probe too
        verdict = 'live' if _answers(holder['url'], 3 * _PROBE_TIMEOUT_S) else 'gone'
    return verdict == 'gone'


def _record_url(url):
    """Put the page url in our claim so a second --gui can open it. The url carries
    the session token, so the claim stays owner-only and is never logged."""
    if _CLAIM_PATH:
        _c.write_json_atomic(_CLAIM_PATH, {'pid': os.getpid(), 'url': url}, mode=0o600)


def _evict(path, holder):
    """Remove the claim only if it still holds the record judged dead. It is renamed
    aside first, so a holder that wrote its claim during the probe is put back, not
    deleted. Ceiling: a second holder may still win the window between rename and
    restore; the restore then fails and the moved file is kept and logged."""
    moved = f'{path}.evict-{os.getpid()}'
    try:
        os.replace(path, moved)
    except OSError as e:
        _c.log.warning('gui claim %s not evicted: %s', path, e)
        return
    if _read_claim(moved) == holder:
        with contextlib.suppress(OSError):
            os.unlink(moved)
        return
    _c.log.warning('gui claim %s changed or unreadable during the probe, kept', path)
    try:
        os.link(moved, path)   # no clobber: fails when another holder has written its claim
    except OSError as e:
        _c.log.warning('gui claim %s not restored (%s), moved copy kept at %s', path, e, moved)
        return
    with contextlib.suppress(OSError):
        os.unlink(moved)


def _claim_older_than(path, seconds):
    try:
        return time.time() - os.path.getmtime(path) > seconds
    except OSError:
        return False


def run_gui(open_browser=True):
    """Show the GUI as a desktop app. Shell preference (settings gui_shell):
    'auto' tries PyQt6 native window → Edge app-mode window → browser tab.
    Blocks until the window closes / Ctrl+C. Entry for `archeus --gui`.
    One per ARCHEUS_HOME: a second call brings the first page up and returns 0."""
    global _CLAIM_PATH
    shell = load_settings().get('gui_shell', 'auto')
    path = _claim_path()
    try:
        holder = _take_claim(path)
        if holder and holder.get('url') and _holder_gone(holder):
            _evict(path, holder)
            holder = _take_claim(path, evicted=True)
    except _ClaimRefused as e:
        msg = str(e)
        if not e.holder_alive and _claim_older_than(path, _GARBLED_HINT_S):
            msg += f'; no running archeus is using it, so it is safe to delete {path}.'
        _c.log.warning('%s', msg)
        if sys.stderr:
            print(msg, file=sys.stderr, flush=True)
        return 1
    if holder is not None:
        deadline = time.monotonic() + _CLAIM_WAIT_S
        while not holder.get('url') and time.monotonic() < deadline:
            time.sleep(0.1)
            holder = _read_claim(path) or {}
        if _url_ok(holder.get('url')) and _answers(holder['url']):
            webbrowser.open(holder['url'])
        if sys.stdout:
            print('archeus GUI already running', flush=True)
        return 0
    _CLAIM_PATH = path
    try:
        from .gui_api import start_auto_memory_scheduler
        start_auto_memory_scheduler()   # opt-in per-project background memory refresh
        return _serve_gui(shell, open_browser)
    finally:
        _CLAIM_PATH = None
        if (_read_claim(path) or {}).get('pid') == os.getpid():
            with contextlib.suppress(OSError):
                os.unlink(path)


def _bind_failed(e):
    _c.log.error('gui: cannot bind a local port: %s', e)
    line = f'  archeus GUI: cannot bind a local port: {e}'
    for stream in (sys.stdout, sys.stderr):   # stdout carries the start notice; None under pythonw
        if stream:
            print(line, file=stream, flush=True)


def _serve_gui(shell, open_browser):
    if shell in ('auto', 'qt'):
        try:
            from .gui_qt import run_desktop
            return run_desktop()
        except ImportError:
            if shell == 'qt' and sys.stdout:
                print('  PyQt6 not installed — falling back', flush=True)
        except Exception as e:
            if shell == 'qt' and isinstance(e, OSError):   # make_server's bind; explicit Qt does not retry the port
                _bind_failed(e)
                return 1
            _c.log.exception('gui: qt shell failed')

    try:
        srv = make_server()
    except OSError as e:
        _bind_failed(e)
        return 1
    port = srv.server_address[1]

    def _quit():
        # From a request thread, so shutdown() cannot be called inline: it
        # waits for serve_forever's loop, which is what would be waiting for us.
        threading.Thread(target=srv.shutdown, daemon=True).start()
        return True

    global QUIT_HOOK
    QUIT_HOOK = _quit
    # ?k= is required: `/` is what carries the token into the page, so it cannot
    # itself be served unauthenticated (see the module doc). app.js drops it from
    # the address bar as soon as it has booted.
    url = f'http://127.0.0.1:{port}/?k={TOKEN}'
    _record_url(url)
    if sys.stdout:   # None under pythonw (desktop shortcut launch)
        try:
            # the --gui branch runs before the TUI's UTF-8 console setup,
            # so make non-ASCII safe on cp1252 consoles
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
        print(f'  archeus GUI  →  {url}   (Ctrl+C to stop)', flush=True)

    def _open():
        if shell in ('auto', 'edge'):
            edge = next((p for p in _EDGE_PATHS if os.path.isfile(p)), '')
            if edge:
                try:   # chromeless standalone window, own taskbar entry
                    subprocess.Popen([edge, f'--app={url}'])
                    return
                except Exception:
                    pass
        webbrowser.open(url)

    if open_browser:
        threading.Timer(0.3, _open).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
