"""pi: where it keeps its sessions, and how to read them.

Read-only, like `codex.py`, and for a simpler reason: everything pi records is
in the transcript itself. There is no index, no database, and nothing held open.

* `$PI_CODING_AGENT_DIR/sessions/--<cwd>--/<ts>_<uuid>.jsonl` — one directory
  per working directory, one file per session. The DIRECTORY NAME IS NOT READ:
  pi maps every path separator and the drive colon to `-` and wraps the result
  in `--`, which is lossy in exactly the way archeus's own encoding is, and the
  first line of every file carries the real `cwd`. Same discipline as
  `paths.path_from_transcripts` — read what the tool recorded, do not decode
  what it named.
* the session id is the header's `id`, which is also the uuid half of the file
  name. The name is the fallback, never the source.

The record shape is documented — `docs/session-format.md` ships inside the npm
package — and verified against a session written on this machine. Every line is
`{type, id, parentId, timestamp, ...}` with `type` in `session`, `message`,
`model_change`, `thinking_level_change`. A `message` carries an `AgentMessage`
whose `role` is one of user / assistant / toolResult / bashExecution / custom /
branchSummary / compactionSummary.

The version field matters and is deliberately not gated on: v1 and v2 sessions
are migrated to v3 by pi itself WHEN LOADED, so a file on disk may still be
either, and the three fields read here (`cwd`, `message.role`, `message.usage`)
are unchanged across all three.
"""

import os
import stat

from . import transcripts as _t

#: what pi wraps every encoded working directory in. Recognised so a stray file
#: under `sessions/` is not read as a project; never decoded.
_WRAP = '--'


def _dirs(home):
    """Every session directory under *home*."""
    if not home:
        return []
    root = os.path.join(home, 'sessions')
    out = []
    try:
        names = os.listdir(root)
    except OSError:
        return out
    for n in names:
        d = os.path.join(root, n)
        if n != _WRAP and n.startswith(_WRAP) and os.path.isdir(d):
            out.append(d)
    return out


def _files(d):
    """[(mtime, path)] for one session directory, newest first."""
    out = []
    try:
        names = os.listdir(d)
    except OSError:
        return out
    for n in names:
        if not n.endswith('.jsonl'):
            continue
        p = os.path.join(d, n)
        try:
            if stat.S_ISREG(os.stat(p).st_mode):      # opening a FIFO would block for ever
                out.append((os.path.getmtime(p), p))
        except OSError:
            continue
    out.sort(reverse=True)
    return out


def check_readable(home):
    """Raise when part of the session store cannot be read: 'not found' is then no
    answer. The listings above skip such a part."""
    if not home:
        return
    root = os.path.join(home, 'sessions')
    try:
        names = os.listdir(root)
    except (FileNotFoundError, NotADirectoryError):
        return
    for n in names:
        if n == _WRAP or not n.startswith(_WRAP):
            continue
        d = os.path.join(root, n)
        try:
            files = os.listdir(d)
        except (FileNotFoundError, NotADirectoryError):
            continue
        for f in files:
            if not f.endswith('.jsonl'):
                continue
            p = os.path.join(d, f)
            try:
                if stat.S_ISREG(os.stat(p).st_mode):
                    with open(p, 'rb'):
                        pass
            except (FileNotFoundError, NotADirectoryError):
                continue


def header(path):
    """The first line of a session file, or {}.

    Capped rather than fully parsed: this is called once per session on every
    project walk, and the answer is always the first line.
    """
    for obj in _t.iter_json(path, limit=1, max_bytes=65536):
        return obj if obj.get('type') == 'session' else {}
    return {}


def _stripped(v):
    return v.strip() if isinstance(v, str) else ''


def _sid(path, head=None):
    """The session id: the header's, falling back to the uuid half of the file
    name for a file whose first line is unreadable."""
    sid = _stripped((header(path) if head is None else head).get('id'))
    if sid:
        return sid
    base = os.path.basename(path)[:-len('.jsonl')]
    _ts, _sep, rest = base.partition('_')
    return rest or base


def _cwd_of(d):
    """The real working directory a session directory stands for, or ''."""
    for _m, p in _files(d):
        cwd = _stripped(header(p).get('cwd'))
        if cwd:
            return cwd
    return ''


def projects(home):
    """[(mtime, real path, enc)] — one entry per directory pi has worked in."""
    from . import paths as _paths
    best = {}
    for d in _dirs(home):
        # a directory with no transcript, or none that names a cwd, is skipped:
        # pi leaves such directories behind for a `--no-session` run, and
        # nothing in them says which project they stood for
        cwd, files = _cwd_of(d), _files(d)
        if not cwd or not files:
            continue
        enc = _paths.encode_component(cwd)
        cur = best.get(enc)
        if not cur or files[0][0] > cur[0]:
            best[enc] = (files[0][0], cwd, enc)
    return list(best.values())


def has_project(home, enc):
    """Does pi know this project? Asked of the session store, because archeus's
    own sidecar folder under a pi home is created lazily and its absence says
    nothing about whether sessions exist."""
    return any(e == enc for _m, _p, e in projects(home))


def _home_of(folder):
    """`<home>/projects/<enc>` -> home. The sidecar folder archeus keeps for a
    project under a pi home, which is the handle every caller already has."""
    return os.path.dirname(os.path.dirname(os.path.normpath(folder or '')))


def _dir_for(folder):
    """The session directory behind archeus's sidecar folder, or ''."""
    from . import paths as _paths
    enc = os.path.basename(os.path.normpath(folder or ''))
    for d in _dirs(_home_of(folder)):
        cwd = _cwd_of(d)
        if cwd and _paths.encode_component(cwd) == enc:
            return d
    return ''


def scan(folder, archived=False):
    """[(mtime, sid, preview, count)] for one project, newest first.

    Same tuple `sessions.scan_sessions` returns for Claude Code. pi has no
    archive, so an archived listing is empty rather than the whole corpus —
    `harnesses.cap` is what tells the screen why.
    """
    if archived:
        return []
    out = []
    for mtime, p in _files(_dir_for(folder)):
        s = {'preview': '', 'count': 0}
        for obj in _t.iter_json(p, prefilter='"message"'):
            _turn(obj, s)
        out.append((mtime, _sid(p), s['preview'], s['count']))
    return out


def transcript_path(folder, sid):
    """The session file for one id. Matched on the HEADER rather than on the
    file name, which is the same reason this is a function at all: what a
    harness calls a session id is its own business."""
    for _m, p in _files(_dir_for(folder)):
        if _sid(p) == sid:
            return p
    return ''


def _text(content):
    """The text of a message. `content` is a plain string on a user message pi
    did not have to structure, and a list of typed blocks otherwise."""
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ''
    out = []
    for b in content:
        if isinstance(b, dict) and b.get('type') == 'text':
            out.append(b['text'] if isinstance(b.get('text'), str) else '')
    return ' '.join(out).strip()


def _msg(obj):
    m = obj.get('message')
    return m if isinstance(m, dict) else {}


def _turn(obj, s):
    """The preview and the turn count, from one record.

    A turn is a user or assistant message and nothing else. The other five
    roles are the transcript's machinery — a tool result, a bash line typed at
    the prompt, an extension's own note, a compaction summary — and counting
    them reports a dozen turns for a session in which the user said one thing.
    """
    if obj.get('type') != 'message':
        return
    m = _msg(obj)
    if m.get('role') not in ('user', 'assistant'):
        return
    s['count'] += 1
    if m.get('role') == 'user':
        txt = _text(m.get('content'))
        if txt:
            s['preview'] = txt[:200].replace('\n', ' ')


def fold(obj, s):
    """One session record into the shared stats dict.

    pi carries a full four-way token split on every assistant message —
    `usage {input, output, cacheRead, cacheWrite}` — so unlike Codex this needs
    no reconstruction: the names map one to one onto archeus's own, and they are
    per message rather than cumulative.
    """
    ts = obj.get('timestamp')
    if isinstance(ts, str):
        ep = _t.iso_to_epoch(ts)
        if ep is not None:
            if s['first_ts'] is None or ep < s['first_ts']:
                s['first_ts'] = ep
            if s['last_ts'] is None or ep > s['last_ts']:
                s['last_ts'] = ep

    kind = obj.get('type')
    if kind == 'session':
        if isinstance(obj.get('cwd'), str) and obj['cwd']:
            s['cwd'] = obj['cwd']
        return
    if kind == 'model_change':
        # the model is named per CHANGE, not once per session. Most-recent
        # LAST, matching `codex.fold`, so a session that went A, B, A does not
        # leave B looking like the one it ended on.
        m = obj.get('modelId')
        if isinstance(m, str) and m:
            if m in s['models']:
                s['models'].remove(m)
            s['models'].append(m)
        return
    if kind != 'message':
        return

    _turn(obj, s)
    m = _msg(obj)
    model = m.get('model') if isinstance(m.get('model'), str) else ''
    if model:
        if model in s['models']:
            s['models'].remove(model)
        s['models'].append(model)
    if m.get('stopReason') == 'error' or m.get('errorMessage'):
        s['api_errors'] += 1
    # a toolResult carries `usage` too, for LLM work the tool did on its own.
    # That is real spend on this session's behalf, so it is banked — under the
    # message's own model where it names one, and the session's otherwise.
    u = m.get('usage') or {}
    if not isinstance(u, dict) or not u:
        return
    # all four or none: a bad field must not leave the good ones banked
    counts = [u.get(k) for k in ('input', 'output', 'cacheRead', 'cacheWrite')]
    if any(c is not None and (isinstance(c, bool) or not isinstance(c, int)
                              or c < 0) for c in counts):
        return
    key = model or (s['models'][-1] if s['models'] else 'pi')
    agg = s['usage_by_model'].setdefault(
        key, {'in': 0, 'out': 0, 'cache_read': 0, 'cache_create': 0})
    agg['in'] += u.get('input') or 0
    agg['out'] += u.get('output') or 0
    agg['cache_read'] += u.get('cacheRead') or 0
    agg['cache_create'] += u.get('cacheWrite') or 0


def launch_argv(exe, choice, opts, cwd):
    """The argv that opens a pi session, from `pi --help` on the installed
    binary (0.85.1).

    pi takes a session by PATH OR PARTIAL UUID on `--session` / `--fork`, so
    the id archeus already holds is enough for both; `-c` continues the most
    recent. `cwd` is not a flag here — pi has no `-C`, it works in the process's
    working directory, which is what `_direct_launch` already sets.
    """
    from .launch import _value
    args = [exe]
    if choice == 'continue':
        args += ['-c']
    elif choice.startswith('resume:'):
        args += ['--session', _value('session', choice[7:])]
    elif choice.startswith('resume-named::'):
        args += ['--session', _value('session', choice[14:].split('::', 1)[0])]
    elif choice.startswith('fork:'):
        args += ['--fork', _value('session', choice[5:])]
    if opts.get('model'):
        args += ['--model', _value('model', opts['model'])]
    # pi's own scale, not Claude Code's token budget: `--thinking` takes a
    # LEVEL (off/minimal/low/medium/high/xhigh/max) where `MAX_THINKING_TOKENS`
    # takes a number. `effort` is the field that already means a level.
    if opts.get('effort') in THINKING:
        args += ['--thinking', opts['effort']]
    if choice == 'new' and opts.get('name'):
        args += ['-n', _value('name', opts['name'])]
    # the per-project system prompt, which archeus resolves above the harness
    # dispatch; appended, as under Claude Code
    if opts.get('system_prompt_file'):
        args += ['--append-system-prompt', _value('system prompt file', opts['system_prompt_file'])]
    if opts.get('prompt'):
        args += ['--', str(opts['prompt'])]
    return args


def headless_argv(exe, model='', no_tools=False):
    """One of archeus's own calls: print mode, prompt on stdin (pi reads piped
    stdin), read-only tools — the same fence Claude Code's `--disallowedTools
    Write,Edit,NotebookEdit,Bash` puts up — and `--no-session`, so memory
    extraction is not listed back to the user as a session they had.

    *no_tools*: no tool at all. `--no-tools` alone only changes pi's default,
    so `--no-extensions` keeps an extension from bringing one back; verified on
    pi 0.85.1 with a real call that answered without a tool event (T-085)."""
    from .launch import _value
    tools = ['--no-tools', '--no-extensions'] if no_tools else ['--tools', 'read,grep,find,ls']
    args = [exe, '-p', '--no-session'] + tools
    return args + (['--model', _value('model', model)] if model else [])


#: the levels `--thinking` accepts. An effort archeus offers that pi does not
#: have is dropped rather than rounded — pi then uses its own default, which is
#: the honest answer to "this CLI does not have that setting".
THINKING = ('off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max')


#: how many recent sessions to read a model out of. A session's model is in its
#: `model_change` entry, a couple of lines in, so this is cheap — but it is a
#: file open per session and the list is a picker suggestion, not a report.
_MODEL_SCAN = 25


def models(home):
    """Every model this pi install has been pointed at, newest first, plus the
    ids declared in its own `models.json` — a picker SUGGESTION list, read for
    free from what pi recorded.

    It is not an answer to "what can this home run": a model that was run once
    may have lost its login since, and a declared one may have no key. That
    answer is pi's own, `configured()` below.
    """
    seen = []
    files = sorted((f for d in _dirs(home) for f in _files(d)), reverse=True)
    for _m, p in files[:_MODEL_SCAN]:
        for obj in _t.iter_json(p, limit=6, max_bytes=65536):
            mid = obj.get('modelId') if obj.get('type') == 'model_change' else ''
            if mid and mid not in seen:
                seen.append(mid)
    for mid in _declared_models(home):
        if mid not in seen:
            seen.append(mid)
    return seen


def _declared_file(home):
    """The parsed `<home>/models.json`, or None. An unnamed home has none, as
    `_dirs` refuses it, and a BOM from a Windows editor is stripped."""
    import json
    if not home:
        return None
    try:
        with open(os.path.join(home, 'models.json'), encoding='utf-8-sig',
                  errors='ignore') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _declared_models(home):
    """Model ids from `<home>/models.json` — how pi is told about Ollama, vLLM
    or any other OpenAI-compatible server. Its shape is documented
    (`providers: {name: {models: [{id}]}}`); anything else is read as none."""
    return [mid for _, m in _model_entries(_declared_file(home))
            if (mid := m.get('id'))]


def _model_entries(data):
    """(provider, model dict) for each well-formed entry; a hand-edited file
    of another shape yields nothing rather than raising."""
    provs = data.get('providers') if isinstance(data, dict) else None
    for name, prov in (provs.items() if isinstance(provs, dict) else ()):
        models = prov.get('models') if isinstance(prov, dict) else None
        for m in (models if isinstance(models, list) else ()):
            if isinstance(m, dict):
                yield name, m


def _declared_contexts(home):
    """{'provider/id': contextWindow} for every model `<home>/models.json`
    declares with an integer window — the exact figure, where `--list-models`
    prints it rounded ("262.1K")."""
    return {'%s/%s' % (name, m['id']): m['contextWindow']
            for name, m in _model_entries(_declared_file(home))
            if m.get('id') and type(m.get('contextWindow')) is int}


# ── what ONE pi home can run, in pi's own words (C-22) ───────────────────────
#
# pi keeps two lists: every model it knows (`ModelRegistry.getAll()`, which is
# the shipped catalogue below plus `models.json`) and the ones whose provider's
# auth resolves for this home (`getAvailable()`). `pi --list-models` prints
# exactly the second (`dist/cli/list-models.js`), as a padded table under the
# header `provider  model  context  max-out  thinking  images`, or the single
# line `No models available. …` when there are none. That answer is the only
# one that says a model is usable HERE, so it is asked per home and never
# re-derived from auth.json / models.json, whose rules are pi's to change.

#: the files under a pi home that can change its answer
_CONFIG_FILES = ('models.json', 'auth.json', 'settings.json')
#: {normalised home: (key, result)} — one entry per home, so a home that is
#: re-keyed replaces its own entry and can never read another home's
_CONFIGURED = {}
_NO_MODELS = 'No models available'
#: a FAILED answer is retried after this long even with nothing changed: a
#: timeout or a server that was down must not hide a home's models for the
#: life of the process. A successful one lives until its key changes.
_FAIL_TTL_S = 60


def _now():
    import time
    return time.monotonic()


def _version(exe):
    """The installed pi's version, read from its package.json beside the npm
    shim; '' when it cannot be found (the shim's own mtime then keys the
    cache, so an upgrade still invalidates it)."""
    import json
    pkg = os.path.join(os.path.dirname(os.path.abspath(exe)), 'node_modules',
                       '@earendil-works', 'pi-coding-agent', 'package.json')
    try:
        with open(pkg, encoding='utf-8') as f:
            return str(json.load(f).get('version') or '')
    except (OSError, ValueError, AttributeError):
        return ''


def _stamp(path):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _list_models(exe, home):
    """(ok, [row], why) from `pi --list-models` run on *home*. A failure or an
    answer this parser does not recognise is (False, [], why): an unknown
    capability is never an available one."""
    from . import proc
    env = dict(os.environ)
    env['PI_CODING_AGENT_DIR'] = home
    r = proc.run([exe, '--list-models'], env=env, timeout=30)
    if r is None:
        return False, [], 'pi --list-models could not be run'
    if r.returncode:
        err = ((r.stderr or r.stdout or '').strip().splitlines() or [''])[0]
        return False, [], 'pi --list-models exited %s%s' % (r.returncode,
                                                             ': ' + err if err else '')
    lines = [ln.strip() for ln in (r.stdout or '').splitlines() if ln.strip()]
    if not lines:
        return False, [], 'pi --list-models printed nothing'
    if lines[0].startswith(_NO_MODELS):
        return True, [], ''
    if lines[0].split()[:2] != ['provider', 'model']:
        return False, [], 'pi --list-models printed an unrecognised table'
    rows = []
    for ln in lines[1:]:
        cells = ln.split()
        if len(cells) < 2:
            return False, [], 'pi --list-models printed an unrecognised row'
        rows.append((cells[0], cells[1]))
    return True, rows, ''


def configured(home=None):
    """{'ok', 'models': [{'id', 'provider', 'model', 'context'}], 'why'} — the
    models *home* can run, as pi itself lists them.

    `id` is `provider/model`, the form `--model` takes. `context` is the
    window `models.json` declares for it, else the one the shipped catalogue
    states for the same id (a fact about the model, not a claim that it runs
    here), else None. `ok` False means discovery failed and `models` is empty:
    the caller offers nothing rather than falling back to the catalogue.

    Cached per home on (pi executable, version, the shim's stamp, the stamps of
    `_CONFIG_FILES`), so the node spawn is paid once per change, not per read.
    """
    from . import harnesses as _h
    home = home or _h.home_dir('pi')
    exe = _h.exe('pi')
    if not exe:
        return {'ok': False, 'models': [], 'why': 'pi is not installed'}
    if not home or not os.path.isdir(home):
        return {'ok': False, 'models': [], 'why': 'no pi home found'}
    where = os.path.normcase(os.path.abspath(home))
    key = (exe, _version(exe), _stamp(exe)) + tuple(
        _stamp(os.path.join(home, f)) for f in _CONFIG_FILES)
    held = _CONFIGURED.get(where)
    if (held is None or held[0] != key
            or (not held[1]['ok'] and _now() - held[2] >= _FAIL_TTL_S)):
        ok, rows, why = _list_models(exe, home)
        ctx = _declared_contexts(home)
        if ok and rows and any('%s/%s' % r not in ctx for r in rows):
            ctx = {c['id']: c['context'] for c in catalogue() if c.get('context')} | ctx
        found = [{'id': '%s/%s' % (p, m), 'provider': p, 'model': m,
                  'context': ctx.get('%s/%s' % (p, m))} for p, m in rows]
        held = (key, {'ok': ok, 'models': found, 'why': why}, _now())
        _CONFIGURED[where] = held
    got = held[1]
    return {'ok': got['ok'], 'models': [dict(m) for m in got['models']], 'why': got['why']}


# ── the catalogue pi ships, which is the one thing it did not have to run ────
#
# `models()` above answers what this install has USED. On a machine where pi was
# installed an hour ago that is the empty list, which is exactly the picker the
# rehaul set out to fix. What pi ALSO has is a full catalogue on disk, inside
# its own npm package:
#
#   <pkg>/node_modules/@earendil-works/pi-ai/dist/providers/data/<provider>.json
#
# 38 files, one per provider, each `{apiName: {modelId: {...}}}` with `name`,
# `cost` in $/MTok, `contextWindow`, `maxTokens` and `thinkingLevelMap`. It is
# READ, not invented — it versions with the install, so `pi update` updates it —
# which is the same posture `codex.models` takes toward the threads index and
# `checkpoints.py` takes toward Claude Code's file-history store.
#
# It answers a different question from `pi --list-models`: this is what pi
# SHIPS WITH, every provider whether or not it is logged in; `configured()`
# above is what one home can RUN. The catalogue is suggestion and fact (a
# model's context window, its price) — never a claim that a model is available.

#: where the package keeps them, relative to whichever node_modules root has it.
#: npm may hoist `pi-ai` to the top level or nest it under the agent package, so
#: both are tried — which one you get depends on the npm version that installed.
_DATA_REL = os.path.join('@earendil-works', 'pi-ai', 'dist', 'providers', 'data')


def _data_dir():
    """The provider-data directory of the installed pi, or ''.

    Resolved from the binary EVERY TIME and never cached as an absolute path:
    `harnesses.exe` already refuses to cache for Codex's hashed install dir, and
    an npm prefix moves for the same kind of reason. A miss is '' rather than an
    error — the model field is free text, so no catalogue means no suggestions,
    not a broken modal.
    """
    from . import harnesses as _h
    exe = _h.exe('pi')
    if not exe:
        return ''
    # the shim sits in the npm bin directory, whose node_modules is beside it
    bindir = os.path.dirname(os.path.abspath(exe))
    roots = (os.path.join(bindir, 'node_modules'),
             os.path.join(bindir, 'node_modules', '@earendil-works',
                          'pi-coding-agent', 'node_modules'))
    for r in roots:
        d = os.path.join(r, _DATA_REL)
        if os.path.isdir(d):
            return d
    return ''


#: parsed catalogue, keyed by the data directory and its newest mtime. The files
#: only change when npm rewrites them, so this is read once per install rather
#: than once per modal open — the `(mtime_ns, size)` shape `sessions` already
#: uses, one directory wide.
_CAT = {}


def catalogue(home=None):
    """[{id, label, provider, cost, context, thinking}] — every model this pi
    install could run, whether or not it has.

    `id` is `provider/modelId`, which is the form pi's own `--model` takes, so
    the value lands in the launch field ready to use. `cost` is the raw
    `{input, output, cacheRead, cacheWrite}` in dollars per MILLION tokens —
    kept as the catalogue states it rather than converted here, because the one
    consumer that prices a session is the place that should own the unit.
    """
    import json
    d = _data_dir()
    if not d:
        return []
    try:
        files = sorted(f for f in os.listdir(d) if f.endswith('.json'))
        key = (d, max((os.stat(os.path.join(d, f)).st_mtime_ns for f in files),
                      default=0), len(files))
    except OSError:
        return []
    got = _CAT.get(key)
    if got is not None:
        return got
    out = []
    for f in files:
        try:
            with open(os.path.join(d, f), encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            # one unreadable provider file is not a broken catalogue: the other
            # 37 are still the answer. Distinct from jsonstore's policy on OUR
            # files, where a corrupt read is a fault — this tree is npm's.
            continue
        if not isinstance(data, dict):
            continue
        for models in data.values():
            # a provider file's top level is keyed by API name, but some carry a
            # scalar alongside (a schema version). Only the dicts are catalogues.
            if not isinstance(models, dict):
                continue
            for mid, m in models.items():
                if not isinstance(m, dict):
                    continue
                prov = m.get('provider') or os.path.splitext(f)[0]
                label = m.get('name') or mid
                if not isinstance(prov, str) or not isinstance(label, str):
                    continue
                tl = m.get('thinkingLevelMap')
                out.append({
                    'id': '%s/%s' % (prov, mid),
                    'label': label,
                    'provider': prov,
                    'cost': m.get('cost') or {},
                    'context': m.get('contextWindow') or 0,
                    'thinking': sorted(tl.keys()) if isinstance(tl, dict) else [],
                })
    out.sort(key=lambda r: (r['provider'], r['label']))
    _CAT.clear()            # one install, one catalogue; never a growing map
    _CAT[key] = out
    return out


def auth_state(home=None):
    """'ok' | 'missing' — is this PI_CODING_AGENT_DIR logged in?

    A file read, because pi has no subcommand that answers it: `pi auth check`
    requires `--provider` or `--model`, so it asks whether ONE provider is
    reachable rather than whether this home has a login at all.

    An empty object is the freshly-installed state, which is a different answer
    from "no file" only to an installer.

    A `models.json` provider that carries its own `apiKey` is a login too — it
    is how a self-hosted server is configured, with `auth.json` left `{}` — so
    it answers 'ok' as well. Which of its models actually run stays
    `configured()`'s answer, not this one.
    """
    import json
    from . import harnesses as _h
    home = home or _h.home_dir('pi')
    try:
        with open(os.path.join(home, 'auth.json'), encoding='utf-8-sig') as f:
            if json.load(f):
                return 'ok'
    except (OSError, ValueError, RecursionError):
        pass
    try:
        with open(os.path.join(home, 'models.json'), encoding='utf-8-sig') as f:
            provs = (json.load(f) or {}).get('providers') or {}
    except (OSError, ValueError, AttributeError, RecursionError):
        return 'missing'
    keyed = any(isinstance(p, dict) and p.get('apiKey') and p.get('models')
                for p in (provs.values() if isinstance(provs, dict) else ()))
    return 'ok' if keyed else 'missing'


def doctor(home=None):
    """{version, latest, auth, notes} for the installed pi.

    Deliberately thin next to `codex.doctor`: pi has no such subcommand, so this
    is `pi --version` plus whether an auth file with anything in it exists.
    `latest` is left empty — `pi update` is the button, and asking npm what the
    newest version is would be a network call on a page load.
    """
    from . import harnesses as _h
    from . import proc
    exe = _h.exe('pi')
    if not exe:
        return {'version': '', 'latest': '', 'auth': 'missing',
                'notes': ['pi is not installed.']}
    r = proc.run([exe, '--version'], timeout=20)
    out = (r.stdout or '').strip() if r else ''
    ver = out.splitlines()[0].strip() if out else ''
    return {'version': ver, 'latest': '', 'auth': auth_state(home), 'notes': []}
