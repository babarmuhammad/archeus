import os
import json
import itertools
import math
import time
import re
from copy import deepcopy

# waiver: session DISCOVERY walks all_config_dirs (see account_folders_for);
# these two are the active account, which is what the last-session and
# single-account helpers below legitimately mean.
from .config import BAD_PREFIXES, BAD_CONTAINS, last_session_file, projects_dir, config_dir
from . import config as _c
from . import transcripts as _t
from . import harnesses as _harnesses
from . import store as _store
from . import jsonstore as _jsonstore


# ── session parsing ──────────────────────────────────────────

_info_cache = {}   # jsonl_path -> ((mtime_ns, size), (preview, count, title))
_INFO_CACHE_MAX = 256


def _extract_texts(obj):
    """Pull text blocks from a message object's content."""
    msg = obj.get('message')
    content = obj.get('content') or (msg.get('content', '') if isinstance(msg, dict) else '')
    texts = []
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get('type') == 'text' and isinstance(block.get('text'), str):
                texts.append(block['text'].strip())
    elif isinstance(content, str):
        texts.append(content.strip())
    return texts


def _good_text(text):
    if not text or len(text) < 5:
        return False
    if any(text.startswith(p) for p in BAD_PREFIXES):
        return False
    if any(b in text.lower() for b in BAD_CONTAINS):
        return False
    return True


_ANTHROPIC_ALIASES = {'sonnet', 'opus', 'haiku', 'fable'}


def _is_anthropic_model(model):
    """True if *model* is a Claude/Anthropic id (or a Claude Code bare alias
    like 'sonnet'/'sonnet-5'). Empty/synthetic ('<...>') ids also count as
    Anthropic — they carry no provider signal. Used to detect the inverse."""
    m = (model or '').strip().lower()
    if not m or m.startswith('<'):
        return True
    if 'claude' in m or 'anthropic' in m:
        return True
    return m.split('-', 1)[0] in _ANTHROPIC_ALIASES


def _used_provider(stats):
    """True if the session ran (partly) on a non-Anthropic model — the OmniRoute
    free-tier signal. OmniRoute records the *resolved* provider model in the
    transcript under a bare name ('big-pickle', 'deepseek-v4-flash-free',
    'mimo-auto', ...), NOT a slash-namespaced id — so the reliable test is
    exclusion: anything `_is_anthropic_model` rejects is an provider model. (An
    Anthropic model served *through* OmniRoute can't be told apart from a
    direct Anthropic run by id alone, but the tag's job is flagging the
    free-tier models, which are exactly these non-Claude ids.)"""
    return any(not _is_anthropic_model(m) for m in (stats.get('models') or []))


#: Appended to every prompt `memory._claude_stdin` sends. `claude -p` writes a
#: transcript like any other session, so without this archeus's own calls are
#: indistinguishable from yours.
HEADLESS_MARK = '<!-- archeus:headless -->'

#: Transcripts written before HEADLESS_MARK existed carry no marker, so the
#: opening line of each prompt archeus sends is matched too. The list can only
#: rot by a prompt being reworded, and
#: `test_the_headless_openers_still_match_the_prompts_we_send` fails when it is.
HEADLESS_OPENERS = (
    'You are building a knowledge graph',
    'You are distilling durable LESSONS',
    'You are reviewing a software project to produce',
    'You are a meticulous senior code reviewer',
    'Compress this CLAUDE.md project-instructions file',
    'Rewrite the `description` field of these Claude Code subagents',
)


def is_headless_text(text):
    """True when this user message is archeus prompting Claude, not you."""
    t = (text or '').lstrip()
    return HEADLESS_MARK in t or any(t.startswith(p) for p in HEADLESS_OPENERS)


_EMPTY_STATS = {
    'preview': '', 'count': 0, 'title': '',
    'usage_by_model': {}, 'models': [],
    'first_ts': None, 'last_ts': None,
    'branch': '', 'cwd': '', 'api_errors': 0, 'headless': False,
}

#: Bump when the MEANING of a field changes, not just the set of them.
#:
#: The cache key is (mtime_ns, size), and a transcript that is finished never
#: changes either — so without this, a value written by an older archeus is
#: served forever. It is not hypothetical: widening `preview` from 65 to 200
#: characters would have shown the new length only on sessions written after the
#: upgrade. A field being ADDED is caught automatically by the key-set check in
#: `_disk_cache_hit` (an entry missing it would KeyError at the first indexed
#: read); this constant is for the case that check cannot see.
_STATS_SCHEMA = 5


_iso_to_epoch = _t.iso_to_epoch


def _cached_types_ok(st):
    def num(v):
        if not isinstance(v, (int, float)) or isinstance(v, bool):
            return False
        try:
            return math.isfinite(v)
        except OverflowError:               # an int too big for float is not a usable number
            return False
    def whole(v):
        return isinstance(v, int) and not isinstance(v, bool)
    # every field a reader uses without coercion: a hand-edited or old cache must miss, not feed garbage
    return (isinstance(st['title'], str) and isinstance(st['preview'], str)
            and num(st['count']) and whole(st['api_errors'])
            and isinstance(st['models'], list) and all(isinstance(m, str) for m in st['models'])
            and all(v is None or num(v) for v in (st['first_ts'], st['last_ts'])))


def _disk_cache_hit(jsonl_path, key):
    """The persistent stats cache, read from the ONE place that owns it.

    This lives here, in the parser, rather than only in `stats
    .get_session_stats_cached` — which is where it used to live and why it was
    structurally unreachable on the cold path. `gui.list_sessions` calls
    `scan_sessions` FIRST, which full-parses every transcript, and only then
    calls the cached accessor, by which point the accessor can only ever hit the
    memory cache the parse just warmed. So every GUI restart re-parsed a
    project's whole corpus (~620 MB for the largest project on this machine) on
    the request thread: 8 s median, 13.6 s worst, in the event log.

    Deferred import because `stats` imports this module at module level.
    Returns (hit, stats). Touching only `_load_disk_cache` and the dict it owns
    keeps this out of `get_session_stats`'s recursion.
    """
    try:
        from . import stats
        entry = stats._load_disk_cache().get(jsonl_path)
        if entry and entry.get('key') == list(key) \
                and isinstance(entry.get('stats'), dict) \
                and entry['stats'].keys() == _EMPTY_STATS.keys() \
                and _cached_types_ok(entry['stats']):
            return True, deepcopy(entry['stats'])
    except Exception:
        pass
    return False, None


def _disk_cache_store(jsonl_path, key, s):
    try:
        from . import stats
        stats._load_disk_cache()[jsonl_path] = {'key': list(key), 'stats': deepcopy(s)}
        stats._cache_dirty = True
    except Exception:
        pass


def _response_id(obj):
    """The API message id of a Claude assistant line, or ''.

    Claude Code writes one line per content block of a response, and every one
    of those lines carries the same id and the same usage, so a repeat is
    counted once.
    """
    msg = obj.get('message')
    mid = msg.get('id') if isinstance(msg, dict) else None
    return mid if obj.get('type') == 'assistant' and isinstance(mid, str) else ''


def _remember(jsonl_path, key, s):
    _info_cache.pop(jsonl_path, None)
    _info_cache[jsonl_path] = (key, s)
    while len(_info_cache) > _INFO_CACHE_MAX:
        _info_cache.pop(next(iter(_info_cache), None), None)   # another GUI thread may evict the same key


def _parse_session(jsonl_path):
    """Single-pass parse, cached by (mtime, size): memory → disk → parse.
    Returns a stats dict: preview, count, title, usage_by_model, models,
    first_ts, last_ts, branch, cwd, api_errors. JSON-serializable (which is what
    lets it feed the disk cache)."""
    try:
        st = os.stat(jsonl_path)
    except OSError:
        return {**_EMPTY_STATS, 'usage_by_model': {}, 'models': []}
    key = (st.st_mtime_ns, st.st_size, _STATS_SCHEMA)
    cached = _info_cache.get(jsonl_path)
    if cached and cached[0] == key:
        _remember(jsonl_path, key, cached[1])     # a hit is recent: move it to the back of the FIFO
        return cached[1]
    hit, s = _disk_cache_hit(jsonl_path, key)
    if hit:
        s['usage_by_model'] = _sane_ubm(s.get('usage_by_model'))
        _remember(jsonl_path, key, s)
        return s

    s = dict(_EMPTY_STATS)
    s['usage_by_model'] = {}
    s['models'] = []
    # which CLI wrote this file decides what its records look like; the parse
    # around it — the cache, the key, the single pass — does not change
    harness = _harnesses.of_path(jsonl_path)['id']
    fold = _harnesses.impl('fold', harness)
    seen = set()
    for obj in _t.iter_json(jsonl_path):
        rid = _response_id(obj) if harness == _harnesses.DEFAULT else ''
        if rid:
            _fold_claude(obj, s, repeat=rid in seen)
            seen.add(rid)
        else:
            fold(obj, s)

    _remember(jsonl_path, key, s)
    _disk_cache_store(jsonl_path, key, s)
    return s


def _tok(v):
    if isinstance(v, float) and not math.isfinite(v):
        return 0
    return max(0, v) if isinstance(v, (int, float)) else 0


def _sane_ubm(ubm):
    """usage_by_model read back from the disk cache: a model whose entry is not a
    mapping is dropped, and a count that is not a number counts as zero. Once here,
    so the stats consumers never see the wrong shape."""
    if not isinstance(ubm, dict):
        return {}
    return {m: {k: _tok(u.get(k)) for k in ('in', 'out', 'cache_read', 'cache_create')}
            for m, u in ubm.items() if isinstance(u, dict)}


def _fold_claude(obj, s, repeat=False):
    """One record of a Claude Code transcript into the shared stats dict.

    Lifted out of the parser unchanged. Every field name in here is Claude
    Code's — `message.model`, `gitBranch`, `isApiErrorMessage`, the
    `<synthetic>` sentinel — which is exactly why it had to stop being the
    parser's own body: a Codex rollout answers to none of them.

    `repeat` marks a further block of an assistant response already folded:
    its metadata still counts (the last block can be the latest activity), but
    the response count, its usage and its API error flag do not.
    """
    if obj.get('type') == 'ai-title' and not s['title']:
        title = obj.get('title') or obj.get('content') or ''
        if isinstance(title, str):
            s['title'] = title.strip()

    ts = obj.get('timestamp')
    if isinstance(ts, str):
        ep = _iso_to_epoch(ts)
        if ep is not None:
            if s['first_ts'] is None or ep < s['first_ts']:
                s['first_ts'] = ep
            if s['last_ts'] is None or ep > s['last_ts']:
                s['last_ts'] = ep

    if obj.get('gitBranch'):
        s['branch'] = obj['gitBranch']
    if obj.get('cwd'):
        s['cwd'] = obj['cwd']
    if obj.get('isApiErrorMessage') and not repeat:
        s['api_errors'] += 1

    msg  = obj.get('message')
    if not isinstance(msg, dict):
        msg = {}
    role = obj.get('role') or msg.get('role', '')
    if role in ('user', 'assistant') and not repeat:
        s['count'] += 1
    if role == 'user':
        for text in _extract_texts(obj):
            if is_headless_text(text):
                s['headless'] = True
            if _good_text(text):
                # 200, not 65: this is what a session row shows when it has
                # no AI title and no manual name, and 65 characters was
                # already the ceiling before the row lost a quarter of its
                # width to the action strip. Both interfaces cut it to fit,
                # so the cap is only the ceiling, not the shown length.
                s['preview'] = text[:200].replace('\n', ' ')  # last good one wins
                break
    elif role == 'assistant':
        model = msg.get('model')
        if not isinstance(model, str) or model.startswith('<'):   # '<synthetic>' internal marker
            model = ''
        usage = msg.get('usage')
        if not isinstance(usage, dict):
            usage = {}
        if model and model not in s['models']:
            s['models'].append(model)
        if usage and model and not repeat:
            u = s['usage_by_model'].setdefault(
                model, {'in': 0, 'out': 0, 'cache_read': 0, 'cache_create': 0})
            u['in']           += _tok(usage.get('input_tokens'))
            u['out']          += _tok(usage.get('output_tokens'))
            u['cache_read']   += _tok(usage.get('cache_read_input_tokens'))
            u['cache_create'] += _tok(usage.get('cache_creation_input_tokens'))


def get_session_info(jsonl_path):
    """Returns (last_user_preview: str, msg_count: int). Cached by mtime+size."""
    s = _parse_session(jsonl_path)
    return s['preview'], s['count']


def get_session_title(jsonl_path):
    """AI-generated session title from the transcript, '' if none. Cached."""
    return _parse_session(jsonl_path)['title']


def get_session_stats(jsonl_path):
    """Full per-session stats dict (tokens, models, timestamps, branch...). Cached."""
    return _parse_session(jsonl_path)


def get_session_rich_summary(jsonl_path, max_user_msgs=15):
    """Extract ai-title + significant user messages for AI context building."""
    ai_title = ''
    user_msgs = []

    for obj in _t.iter_json(jsonl_path):
        if len(user_msgs) >= max_user_msgs:
            break
        if obj.get('type') == 'ai-title' and not ai_title:
            ai_title = obj.get('title', '') or obj.get('content', '')
        msg = obj.get('message')
        role = obj.get('role') or (msg.get('role', '') if isinstance(msg, dict) else '')
        if role == 'user':
            for text in _extract_texts(obj):
                if _good_text(text):
                    user_msgs.append(text[:200])
                    break

    return ai_title, user_msgs


def format_age(mtime):
    age = time.time() - mtime
    if age < 60:       return 'now  '
    elif age < 3600:   return f"{int(age/60)}m   "[:5]
    elif age < 86400:  return f"{int(age/3600)}h   "[:5]
    else:              return f"{int(age/86400)}d   "[:5]


# ── persistence helpers ──────────────────────────────────────

def load_name(proj_folder, sid):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', str(sid)):
        return ''
    try:
        with open(os.path.join(proj_folder, f"{sid}.name"), 'r', encoding='utf-8') as f:
            return f.read().strip()
    except Exception:
        return ''


def save_name(proj_folder, sid, name):
    if not isinstance(sid, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', sid):
        raise ValueError(f'not a plain session id: {sid!r}')
    path = os.path.join(proj_folder, f"{sid}.name")
    if name:
        try:
            name.encode('utf-8')
        except (UnicodeEncodeError, AttributeError):
            raise ValueError('session name is not valid text') from None
        if not _c.write_atomic(path, name):
            raise OSError('could not write the session name: %s' % path)
    elif os.path.exists(path):
        os.remove(path)


def load_extra_paths(proj_folder):
    try:
        with open(os.path.join(proj_folder, 'extra-paths.txt'), 'r', encoding='utf-8-sig') as f:
            return [l.strip() for l in f if l.strip() and not l.strip().startswith('#')]
    except Exception:
        return []


def save_extra_paths(proj_folder, paths):
    # one path per line: a line break would add entries, a leading '#' would vanish on read
    if any('\n' in p or '\r' in p or p.startswith('#') for p in paths):
        return False
    target = os.path.join(proj_folder, 'extra-paths.txt')
    comments = []
    if os.path.exists(target):
        # present but unreadable (UTF-16, say): load_extra_paths reads it as empty, so a save would erase it
        try:
            with open(target, 'r', encoding='utf-8-sig') as f:
                # the GUI sends back only paths, so the '#' lines are carried over here
                comments = [l.strip() for l in f if l.strip().startswith('#')]
        except (OSError, UnicodeDecodeError):
            return False
    return _c.write_atomic(target, '\n'.join(comments + paths))


_MAX_CHANGED_FILES = 2000    # a transcript past this many distinct paths shows the first ones only


def session_changed_files(jsonl_path):
    """Files the session edited/created, derived from Edit/Write/MultiEdit/
    NotebookEdit tool calls in the transcript. Returns [(path, count)] sorted
    by edit count desc."""
    counts = {}
    for obj in _t.iter_json(jsonl_path, prefilter=('file_path', 'notebook_path')):
        content = (obj.get('message') or {}).get('content')
        if not isinstance(content, list):
            continue
        for block in content:
            if not (isinstance(block, dict) and block.get('type') == 'tool_use'):
                continue
            if block.get('name') not in ('Edit', 'Write', 'MultiEdit', 'NotebookEdit'):
                continue
            inp = block.get('input')
            if not isinstance(inp, dict):
                continue
            fp = inp.get('file_path') or inp.get('notebook_path')
            if not isinstance(fp, str) or not fp:
                continue
            if fp not in counts and len(counts) >= _MAX_CHANGED_FILES:
                continue
            counts[fp] = counts.get(fp, 0) + 1
    return sorted(counts.items(), key=lambda kv: -kv[1])


# ── per-project tags (tags.json: sid -> [tags]) ──────────────

def _read_json_dict(path):
    """The JSON object in path through the jsonstore parser, so a UTF-8 BOM or UTF-16 file decodes."""
    with open(path, 'rb') as f:
        d = _jsonstore.parse(f.read())
    return d if isinstance(d, dict) else {}


def load_tags(proj_folder):
    try:
        return _read_json_dict(os.path.join(proj_folder, 'tags.json'))
    except Exception:
        return {}


def save_tags(proj_folder, tags):
    path = os.path.join(proj_folder, 'tags.json')
    if os.path.exists(path):
        kind = _tags_file_kind(path)
        if kind is None:
            return None
        if not kind:
            return False
    return _c.write_json_atomic(path, tags)


def _tags_file_kind(path):
    """True for a JSON object, False for a file that is not one, None when the
    file could not be read at all (locked, no access)."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            return isinstance(json.load(f), dict)
    except OSError:
        return None
    except Exception:
        return False


def load_session_agents(proj_folder):
    """session-agents.json: {session_key: [agent refs]}. Key = sid, or
    '__new__'/'__continue__' for those actions."""
    try:
        return _read_json_dict(os.path.join(proj_folder, 'session-agents.json'))
    except Exception:
        return {}


def _load_record(path):
    """The JSON object at path, {} when absent, None when present but unreadable:
    a writer must refuse rather than overwrite what it could not parse."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception:
        return None
    return d if isinstance(d, dict) else None


def save_session_agents(proj_folder, key, refs):
    data = _load_record(os.path.join(proj_folder, 'session-agents.json'))
    if data is None:
        return False
    if refs:
        data[key] = refs
    else:
        data.pop(key, None)
    return _c.write_json_atomic(
        os.path.join(proj_folder, 'session-agents.json'), data)


def load_session_providers(proj_folder):
    """session-providers.json: {sid: provider profile id}. '' is a RECORD, not a
    gap — it means "this one was launched on Anthropic direct"."""
    try:
        return _read_json_dict(os.path.join(proj_folder, 'session-providers.json'))
    except Exception:
        return {}


def save_session_provider(proj_folder, sid, pid):
    """Write down which backend a session was launched on."""
    path = os.path.join(proj_folder, 'session-providers.json')
    data = _load_record(path)
    if data is None:
        return False
    data[sid] = pid or ''
    return _c.write_json_atomic(path, data)


def resolve_provider(rec, sid, stats):
    """Did this session run on a provider backend rather than Anthropic direct?

    The RECORD wins: archeus writes the profile id at launch, so for anything it
    started this is a fact. _used_provider stays underneath for sessions archeus
    did not launch and for those it launched before the record existed — there
    the model ids are the only signal, and they cannot tell an Anthropic model
    served THROUGH a provider from a direct run.

    *rec* is passed in rather than read here: the callers list a whole folder and
    would otherwise re-read the same small file once per row.
    """
    if sid in rec:
        return bool(rec[sid])
    return _used_provider(stats)


def load_add_dirs(proj_folder):
    """Per-project --add-dir entries from add-dirs.txt."""
    if not proj_folder:
        return []
    try:
        with open(os.path.join(proj_folder, 'add-dirs.txt'), 'r', encoding='utf-8-sig') as f:
            return [l.strip() for l in f if l.strip() and not l.lstrip().startswith('#')]
    except Exception:
        return []


def save_add_dirs(proj_folder, dirs):
    target = os.path.join(proj_folder, 'add-dirs.txt')
    if os.path.isfile(target):
        try:
            with open(target, 'r', encoding='utf-8-sig') as f:
                f.read()
        except (OSError, UnicodeDecodeError):
            return False    # not UTF-8 text: load_add_dirs reads it as empty, so a save would erase it
    return _c.write_atomic(target, '\n'.join(dirs))


def is_internal_session(jsonl_path):
    """True if this transcript was spawned by archeus's own `claude -p` calls
    (memory build / lesson extraction / ask). Claude Code marks print-mode/SDK
    sessions with entrypoint 'sdk-cli'; interactive ones use 'cli'. These are
    not user conversations — exclude them from the browser and lesson scans."""
    try:
        with open(jsonl_path, 'r', encoding='utf-8-sig', errors='replace') as f:
            for line in itertools.islice(_t.capped_lines(f), 5):
                if '"sdk-cli"' in line:
                    try:
                        if json.loads(line).get('entrypoint') == 'sdk-cli':
                            return True
                    except Exception:
                        continue
    except OSError:
        pass
    return False


def scan_sessions(folder):
    """List sessions in a project folder. Returns [(mtime, sid, preview, count)] newest-first.
    archeus-internal print-mode sessions (entrypoint sdk-cli) are excluded.

    The tuple is the contract and the folder is the handle; where the rows come
    from is the harness's business. Claude Code's are the `.jsonl` files in the
    folder itself, Codex's are rows in an index that names each transcript
    somewhere else entirely.
    """
    return _harnesses.impl('scan', _harnesses.of_path(folder)['id'])(folder)


def _scan_claude(folder):
    sessions = []
    if not folder or not os.path.isdir(folder):
        return sessions
    for f in os.listdir(folder):
        fpath = os.path.join(folder, f)
        if not f.endswith('.jsonl') or not _store.is_encoded(f[:-6]) \
                or not os.path.isfile(fpath):
            continue
        try:
            mtime = os.path.getmtime(fpath)
        except OSError:
            continue
        if is_internal_session(fpath):
            continue
        preview, count = get_session_info(fpath)
        sessions.append((mtime, f[:-6], preview, count))
    sessions.sort(reverse=True)
    return sessions


def prepend_path(extra, base):
    """The child PATH with the project's extra entries first. An empty base PATH
    gets no trailing separator, since an empty entry means the current directory."""
    return os.pathsep.join(list(extra) + ([base] if base else []))


def read_extra_paths(proj_folder):
    """Return list of extra PATH entries from extra-paths.txt, skipping blanks/comments."""
    if not proj_folder:
        return []
    ep = os.path.join(proj_folder, 'extra-paths.txt')
    if not os.path.exists(ep):
        return []
    paths = []
    try:
        with open(ep, 'r', encoding='utf-8-sig', errors='replace') as f:
            for line in f:
                p = line.strip()
                if p and not p.startswith('#') and os.path.isdir(p):
                    paths.append(p)
    except Exception:
        pass
    return paths


def account_folders_for(encoded_name):
    """[(name, folder)] — this project's session folder under every known home,
    Claude account or other harness, that actually has the project.

    encode_component is account-independent, so the same encoded name locates
    the project everywhere. Whether a home HAS it is the harness's to answer:
    Claude Code's folder existing is the record, while Codex creates archeus's
    sidecar folder lazily and its absence says nothing.
    """
    out = []
    for name, home, hid in _harnesses.instances():
        if _harnesses.impl('has_project', hid)(home, encoded_name):
            out.append((name, _store.project_folder(home, encoded_name)))
    return out


def project_session_folders(proj_folder):
    """proj_folder first, then this same project's session folder under every
    OTHER account that has one. The union of session sources for features that
    must see the whole project (lessons, CLAUDE.md session topics, usage,
    workspace stats)."""
    if not proj_folder:
        return []
    folders = [proj_folder]
    seen = {os.path.normcase(os.path.abspath(proj_folder))}
    try:
        enc = os.path.basename(os.path.normpath(proj_folder))
        for _name, f in account_folders_for(enc):
            key = os.path.normcase(os.path.abspath(f))
            if key not in seen:
                seen.add(key)
                folders.append(f)
    except Exception:
        pass
    return folders


def _well_formed(e):
    try:
        return (isinstance(e, dict)
                and isinstance(e.get('timestamp', 0), (int, float))
                # a bool is an int here: refused, as a timestamp it is not a time (fyq1568)
                and not isinstance(e.get('timestamp', 0), bool)
                # isfinite only after the isinstance guard: a str timestamp is
                # refused there, never reaches math.isfinite as a TypeError
                and math.isfinite(e.get('timestamp', 0))
                and all(isinstance(e.get(k) or '', str)
                        for k in ('project_path', 'encoded_name', 'session_id', 'cfgdir', 'preview')))
    except OverflowError:
        # an int too big for float (10**400 is valid JSON) overflows in isfinite:
        # not a well-formed timestamp, drop the entry instead of raising
        return False


def _read_store(path):
    # a corrupt store is moved aside by jsonstore; None means it could be neither
    # read nor moved, so a writer must not replace it
    d = _jsonstore.load(path, default=[], expect=(list, dict))
    if os.path.abspath(path) in _jsonstore.unreadable:
        return None
    if isinstance(d, dict):   # old single-entry format
        d = [d]
    return [e for e in d if _well_formed(e)]


def load_recent_sessions(n=5):
    """Load up to n recent sessions across EVERY account's last-session store,
    merged by recency and deduped by sid — so switching the active account
    doesn't hide what you worked on under the others."""
    from .config import all_config_dirs
    stores = [last_session_file]
    for _name, d in all_config_dirs():
        p = os.path.join(_store.projects_root(d), 'last-session.json')
        if os.path.normcase(os.path.abspath(p)) != \
           os.path.normcase(os.path.abspath(last_session_file)):
            stores.append(p)
    data = []
    for store in stores:
        data.extend(_read_store(store) or [])
    data.sort(key=lambda e: e.get('timestamp', 0), reverse=True)
    seen = set()
    valid = []
    for entry in data:
        p   = entry.get('project_path', '')
        enc = entry.get('encoded_name', '')
        sid = entry.get('session_id', '')
        cfgdir = entry.get('cfgdir') or config_dir   # old entries predate this field
        if not (p and enc and sid) or sid in seen:
            continue
        if not os.path.exists(p):
            continue
        try:
            transcript = _store.transcript_path(_store.project_folder(cfgdir, enc), sid)
        except ValueError:
            continue
        if not transcript or not os.path.exists(transcript):
            continue
        seen.add(sid)
        entry = dict(entry, cfgdir=cfgdir)
        valid.append(entry)
        if len(valid) >= n:
            break
    return valid


def load_last_session():
    """Compat wrapper — returns first valid recent session or None."""
    sessions = load_recent_sessions(1)
    return sessions[0] if sessions else None


def save_last_session(project_path, encoded_name, session_id, preview='', cfgdir=None):
    try:
        new_entry = {
            'project_path': project_path,
            'encoded_name': encoded_name,
            'session_id':   session_id,
            'preview':      preview,
            'timestamp':    time.time(),
            'cfgdir':       cfgdir or config_dir,
        }
        existing = _read_store(last_session_file)
        if existing is None:
            return
        merged = [new_entry] + [e for e in existing if e.get('session_id') != session_id]
        _c.write_json_atomic(last_session_file, merged[:5], indent=None)
    except Exception:
        pass
