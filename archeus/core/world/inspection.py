"""Repository discovery, the cheap HEAD check and the deterministic
inspection pass (p4-design-gate §6.2, §6.3; context-and-knowledge §6).

Everything here reads the filesystem and nothing here writes Archeus state:
the world worker turns what it returns into writer commands. The import graph
is `connections.build_hierarchy`, reused as-is (migration-plan §2). Its
`.archeus/connections-cache.json` inside the inspected repository is derived,
non-authoritative state (D8): nothing reads it back, and the graph is always
rebuilt (`force=True`) because its cache key — file count and whole-second
mtime — cannot see an edit made in the same second.
"""

import base64
import errno
import fnmatch
import ipaddress
import json
import logging
import os
import pickle
import re
import socket
import subprocess
import sys

from claude_sessions import connections, proc, repos

from ...infra import folders
from ...infra.paths import is_absolute
from ..redact import SECRET, redact

#: Bumped whenever any extractor's output can change, so an inspection stored
#: by an older extractor is never taken for a current one.
EXTRACTOR_VERSION = 1
#: a file that appears at one of these is a new model or schema: the world
#: worker emits `repository.model_added` for it (P14, p14-design-gate D16)
MODEL_GLOBS = ('models/*', '*/models/*', '*models.py', '*.prisma', 'schema.*', '*/schema.*')
#: a dependency manifest larger than this is skipped with a note, never read whole
MANIFEST_MAX_BYTES = 4 * 1024 * 1024


def models_added(previous, payload):
    """The model/schema files in *payload* that *previous* did not have; none
    for a first inspection, which is a baseline, not a change."""
    if previous is None:
        return []
    new = set(payload['files']) - set(previous['files'])
    return sorted(f for f in new if any(fnmatch.fnmatchcase(f, g) for g in MODEL_GLOBS))

_SHA = re.compile(r'[0-9a-f]{40}([0-9a-f]{24})?')


class Unreadable(Exception):
    """The repository cannot be observed; `reason` is the failure recorded."""

    def __init__(self, reason, detail=''):
        super().__init__('%s%s' % (reason, ': %s' % detail if detail else ''))
        self.reason = reason


def path_key(path):
    """One key per directory on this machine: resolved links, case folded
    where the filesystem folds case (Windows)."""
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def known_key(path):
    """`path_key`, or the text alone for a folder that may not be looked at: resolving one
    on a network contacts its server, which may not answer."""
    if folders.unlookable(os.path.normpath(path)):
        return os.path.normcase(os.path.normpath(path))
    return path_key(path)


def inside(path, root):
    """Is *path* *root* or inside it? The root decides what is looked at: under one that may
    not be, both are compared as text; under a local one, a path that leads away is outside and
    is not resolved. A root with nothing above it ('/') bounds nothing."""
    if folders.unlookable(os.path.normpath(root)):
        path, root = os.path.normpath(path), os.path.normpath(root)
    elif folders.unlookable(os.path.normpath(path)):
        return False
    else:
        path, root = path_key(path), path_key(root)
    return bool(root.strip(os.sep)) and _within(path, root)


def portable_key(path):
    """The stored identity of a repository: `path_key` with the case folded on every
    platform, so a spelling that differs only in case (or separators, which normcase
    already unifies on Windows) reads as the same repository."""
    return path_key(path).casefold()


def _read(path, encoding='utf-8', limit=None):
    try:
        if limit is not None and os.path.getsize(path) > limit:
            raise OSError('larger than %d bytes' % limit)
        with open(path, encoding=encoding, errors='replace') as f:
            text = f.read() if limit is None else f.read(limit + 1)
    except ValueError as e:
        raise OSError(str(e)) from e
    if limit is not None and len(text) > limit:
        raise OSError('larger than %d bytes' % limit)
    return text


def _manifest(path, encoding='utf-8'):
    if not _within(os.path.realpath(path), os.path.realpath(os.path.dirname(path))):
        raise OSError('a link that leaves the repository')
    return _read(path, encoding, MANIFEST_MAX_BYTES)


def _within(child, parent):
    child, parent = os.path.normcase(child), os.path.normcase(parent)
    try:
        # both sides from commonpath: outside Windows it writes a leading `//` as `/`
        return os.path.commonpath([child, parent]) == os.path.commonpath([parent])
    except ValueError:
        return False


#: why another device's network folder is refused after the PIN (fyq1836)
HERE_SHARE = ('That network folder is on this computer: a folder on this computer is added by '
              'its own path.')
UNTOLD = 'It could not be told whether that network folder is on this computer. Nothing was saved.'
NO_ID = ('That folder has no identity on its server, so it could not be told whether it is one '
         'only this computer may add. Nothing was saved.')
NO_FOLDER = 'There is no such folder, or it could not be opened. Nothing was saved.'


def _server(path):
    """The server a path's text names, or None."""
    p = path.replace('/', '\\')
    if p[:8].upper() == '\\\\?\\UNC\\':
        p = '\\\\' + p[8:]
    return p[2:].split('\\')[0] if p.startswith('\\\\') and p[2:3] not in ('?', '.') else None


def _this_computer(server):
    """Whether *server* is this computer, by a name it goes by or an address it stands for.
    OSError or ValueError: it could not be told."""
    name = server.casefold().rstrip('.')
    if name.endswith('.ipv6-literal.net'):              # how a UNC path writes an IPv6 address
        name = name[:-len('.ipv6-literal.net')].replace('-', ':').replace('s', '%')
    own = {n.casefold().split('.')[0]
           for n in (socket.gethostname(), os.environ.get('COMPUTERNAME')) if n}
    if name == 'wsl$' or name == 'localhost' or name.endswith('.localhost') \
            or name.split('.')[0] in own:
        return True
    try:
        if ipaddress.ip_address(name.split('%')[0]).is_loopback:
            return True
    except ValueError:
        pass                                            # a name, not an address
    answers = socket.getaddrinfo(name, 0, type=socket.SOCK_DGRAM)
    if not answers:
        raise OSError('no address')
    for family, _type, _proto, _canon, address in answers:
        ip = ipaddress.ip_address(address[0].split('%')[0])
        mapped = getattr(ip, 'ipv4_mapped', None)
        if mapped:                  # an IPv4 address in IPv6 dress is asked about as itself
            ip, family, address = mapped, socket.AF_INET, (str(mapped), 0)
        if ip.is_loopback or ip.is_unspecified:
            return True
        # only an address of this computer can be bound, and binding sends nothing
        with socket.socket(family, socket.SOCK_DGRAM) as s:
            try:
                s.bind(address)
            except OSError as e:
                if e.errno not in (errno.EADDRNOTAVAIL, getattr(errno, 'WSAEADDRNOTAVAIL', None)):
                    raise
                continue
        return True
    return False


def identities(path):
    """Which file the disk says *path* and each folder above it is, None where it says
    none. It looks at the disk."""
    out = []
    while True:
        try:
            st = os.stat(path)
            # the low half: the two ways of asking for a volume's number agree on it
            out.append('%x:%x' % (st.st_dev & 0xffffffff, st.st_ino) if st.st_ino else None)
        except OSError:
            out.append(None)
        up = os.path.dirname(path)
        if up == path:
            return out
        path = up


def share_check(path):
    """[why another device may not add the network folder *path*, or None; its
    `identities`]. The server judged is the one its text names and the one it finally leads
    to, a mapped drive or a link followed."""
    try:
        server = _server(path)
        if server and _this_computer(server):
            return [HERE_SHARE, None]
        final = os.path.realpath(path)
        server = _server(final)
        if server:
            if _this_computer(server):
                return [HERE_SHARE, None]
        elif os.name == 'nt':
            drive = os.path.splitdrive(final)[0]
            if not re.fullmatch('[A-Za-z]:', drive) or folders._remote(drive):
                return [UNTOLD, None]                   # nothing says whose server it is
            return [HERE_SHARE, None]                   # a network path that ends on a disk here
    except (OSError, ValueError):
        return [UNTOLD, None]
    try:
        os.stat(path)
    except OSError:
        return [NO_FOLDER, None]
    named = identities(path)
    return [None, named] if named[0] else [NO_ID, None]


def same_files(path, own, named=None):
    """Whether *path* is, lies in or holds one of *own*, by `identities`."""
    # it cannot see above where a share, a mapped drive or a link starts
    named = named or identities(path)
    for folder in own:
        old = identities(folder)
        if (old[0] and old[0] in named) or (named[0] and named[0] in old):
            return True
    return False


def _git_store(gd):
    """The `.git` directory a linked worktree's gitdir sits in, or the gitdir itself."""
    p = gd
    while os.path.basename(p) != '.git':
        parent = os.path.dirname(p)
        if parent == p:
            return gd
        p = parent
    return p


def _git(args, path, timeout):
    """git's answer, or None. A project's own settings can name programs, and a project is
    inspected as soon as it is added: the guarded call runs none of them."""
    from ...node.local import LocalNode         # local: top-level loads subprocess
    if args[0] == 'status':
        try:
            head = head_revision(path)
        except Unreadable:
            return None
        return LocalNode.changes(path, head, timeout)
    r = LocalNode.project_git(path, args, timeout=timeout)
    return None if r is None or r.returncode else r.stdout


def head_revision(path):
    """HEAD's commit SHA, from `.git` alone: HEAD, then the ref in the gitdir,
    the common dir (a linked worktree keeps its refs there) and packed-refs;
    `git rev-parse HEAD` only when those cannot answer. Raises Unreadable."""
    if not os.path.isdir(path):
        raise Unreadable('repository_missing', path)
    gd = repos._gitdir(path)
    if not gd:
        raise Unreadable('head_unresolvable', 'no .git')
    try:
        head = _read(os.path.join(gd, 'HEAD'), limit=MANIFEST_MAX_BYTES).strip()
    except OSError:
        head = ''
    if _SHA.fullmatch(head):
        return head
    ref = head[4:].strip()
    if head.startswith('ref:') and ref.startswith('refs/') and '\\' not in ref and ':' not in ref and not (
            {'', '..'} & set(ref.split('/')[1:])):
        common = gd
        try:
            common = os.path.realpath(os.path.join(
                gd, _read(os.path.join(gd, 'commondir'), limit=MANIFEST_MAX_BYTES).strip()))
        except OSError:
            pass
        if not _within(common, _git_store(gd)):
            common = gd
        for base in dict.fromkeys((gd, common)):
            try:
                sha = _read(os.path.join(base, *ref.split('/')), limit=MANIFEST_MAX_BYTES).strip()
            except OSError:
                continue
            if _SHA.fullmatch(sha):
                return sha
        try:
            for line in _read(os.path.join(common, 'packed-refs'),
                              limit=MANIFEST_MAX_BYTES).splitlines():
                parts = line.split()
                if len(parts) == 2 and parts[1] == ref and _SHA.fullmatch(parts[0]):
                    return parts[0]
        except OSError:
            pass
    out = (_git(['rev-parse', 'HEAD'], path, 10) or '').strip()
    if _SHA.fullmatch(out):
        return out
    raise Unreadable('head_unresolvable', head[:80] or 'empty HEAD')


def discover(root_paths):
    """[(path, kind)] for every repository a project's roots hold: each root
    that is itself a repository, submodule or linked worktree, and the
    repositories and submodules below it (depth 4). Linked worktrees are found
    only when named as a root — `find_git_repos` skips them by design, so a
    repository's worktrees never count as extra repositories. Raises ValueError
    for a root that is not an absolute directory, or that holds no repository."""
    if not root_paths:
        raise ValueError('a project needs at least one root path')
    found = {}
    for root in root_paths:
        if not (isinstance(root, str) and is_absolute(root)):
            raise ValueError('%s is not absolute' % (root,))
        if not os.path.isdir(root):
            raise ValueError('%s is not a folder' % root)
        here = []
        kind = repos.classify(root)
        if kind == 'worktree':
            here.append((os.path.abspath(root), 'worktree'))
        here += [(p, repos.classify(p) or 'repo') for p in repos.find_git_repos(root)]
        if not here:
            raise ValueError('no git repository at or under %s' % root)
        for p, k in here:
            found.setdefault(path_key(p), (os.path.normpath(p), k))
    return sorted(found.values())


def search(root_paths):
    """[[path, kind, stored key]] of `discover`. The key resolves the path, so it is a look at
    the disk too and is taken here."""
    for root in root_paths:
        why = folders.device_link(root)
        if why:
            raise ValueError(why)
    return [[path, kind, portable_key(path)] for path, kind in discover(root_paths)]


#: for a whole request, however many folders it names
WALK_SECONDS = 20.0
SLOW = 'The folder did not answer in time. Nothing was saved.'
NO_ANSWER = 'The folder gave no readable answer. Nothing was saved.'
#: starts the answer's own line: anything may print on the child's output, a start-up file too
_ANSWER = b'\x01archeus-walk:'
#: the failure recorded for a repository whose folder does not answer
SILENT = 'folder_not_answering'
#: the folder answers, and reading the whole repository still did not end
TOO_LONG = 'inspection_too_long'
#: the whole inspection of a network repository
#: ponytail: one figure for any size; make it grow with the tree if a large share never fits
INSPECT_SECONDS = 120.0
_PACKAGE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
_CHILD = ('import sys; sys.path.insert(0, sys.argv[1]); '
          'from archeus.core.world import inspection; inspection.child()')


def apart(what, arg, seconds):
    """`child`'s answer about *arg*, from a process of its own: a file call on a server that
    does not answer cannot be stopped, and a thread stuck in one is never free again. A
    process can be given up on: TimeoutError at the limit."""
    p = subprocess.Popen([sys.executable, '-I', '-c', _CHILD, _PACKAGE], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         creationflags=proc.no_window_flags)
    try:
        out, err = p.communicate(json.dumps([what, arg]).encode('ascii'), seconds)
    except subprocess.TimeoutExpired:
        p.kill()            # not waited for: stuck in the kernel, it ends when its call does
        raise TimeoutError(what) from None
    if p.returncode:
        raise RuntimeError('the folder %s failed: %s'
                           % (what, err.decode('utf-8', 'replace')[-500:]))
    line = next((x for x in out.splitlines() if x.startswith(_ANSWER)), b'')
    try:
        return json.loads(line[len(_ANSWER):])
    except ValueError:
        raise ValueError(NO_ANSWER) from None


def asked(what, arg):
    """`apart` for a request a person made: a ValueError says why nothing came of it."""
    try:
        answer = apart(what, arg, WALK_SECONDS)
    except TimeoutError:
        raise ValueError(SLOW) from None
    if 'why' in answer:
        raise ValueError(answer['why'])
    return answer['found']


def called(fn, *args):
    """fn(*args) from a process with the limit, its answer as JSON: TimeoutError, or
    ValueError as *fn* raised. *fn* is a module's function."""
    arg = base64.b64encode(pickle.dumps((fn, args))).decode('ascii')
    answer = apart('call', arg, WALK_SECONDS)
    if 'why' in answer:
        raise ValueError(answer['why'])
    return answer['found']


def walk(root_paths):
    """`search`, given up on at the limit."""
    return asked('search', list(root_paths))


def look(what, path):
    """`head_revision` ('head') or `inspect` of a repository. One on a network folder is
    looked at from a process of its own with a limit; a local one as it is."""
    if not folders.unlookable(os.path.normpath(path)):
        return head_revision(path) if what == 'head' else inspect(path)
    try:
        answer = apart(what, path, WALK_SECONDS if what == 'head' else INSPECT_SECONDS)
        if 'why' in answer:
            raise ValueError(answer['why'])
    except TimeoutError:
        if what == 'inspect' and _answers(path):
            raise Unreadable('%s: the folder answers, but reading the repository takes longer '
                             'than %d seconds' % (TOO_LONG, INSPECT_SECONDS)) from None
        raise Unreadable(SILENT) from None
    except (OSError, RuntimeError, ValueError) as e:
        if what != 'head':
            raise                   # the worker records it as this inspection's failure
        logging.getLogger('archeus.core').warning('HEAD of %s not read: %s', path, e)
        raise Unreadable('head_unresolvable') from None
    if 'unreadable' in answer:
        raise Unreadable(answer['unreadable'])
    return answer['found']


def _answers(path):
    try:
        look('head', path)
    except Unreadable as e:
        return e.reason != SILENT
    return True


def child():
    what, arg = json.load(sys.stdin)
    try:
        if what == 'mcp':
            from ..application import loadable
            got = loadable._sha(arg)
        elif what == 'call':             # from the parent's own `called`
            fn, args = pickle.loads(base64.b64decode(arg))
            got = fn(*args)
        else:
            got = {'search': search, 'head': head_revision, 'inspect': inspect,
                   'isdir': os.path.isdir}[what](arg)
        answer = {'found': got}
    except Unreadable as e:
        answer = {'unreadable': e.reason}
    except ValueError as e:
        answer = {'why': str(e)}
    sys.stdout.write('\n%s%s\n' % (_ANSWER.decode(), json.dumps(answer)))


# ── the deterministic pass ─────────────────────────────────────────────────

_REQ_NAME = re.compile(r'^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*)$')
_FRAMEWORKS = {'django', 'flask', 'fastapi', 'starlette', 'pyramid', 'tornado', 'pytest',
               'react', 'react-dom', 'next', 'vue', 'nuxt', 'svelte', '@sveltejs/kit',
               'angular', '@angular/core', 'express', 'fastify', 'nestjs', '@nestjs/core',
               'vite', 'jest', 'vitest', 'playwright', '@playwright/test', 'electron',
               'actix-web', 'axum', 'rocket', 'tokio', 'gin', 'echo', 'fiber'}


def norm_package(name):
    return re.sub(r'[-_.]+', '-', name.strip().lower())


def _requirement(line, manifest):
    line = line.split('#', 1)[0].strip()
    if not line or line.startswith('-') or re.match(r'[A-Za-z][A-Za-z0-9+.-]*://|[A-Za-z]:[\\/]|[./\\]', line):
        return None
    m = _REQ_NAME.match(line)
    if not m:
        return None
    spec = m.group(3).split(';', 1)[0].strip()
    # redact() has no left word edge on sk-, so it would mangle flask-sqlalchemy: only a key that starts the name counts
    name = '[redacted]' if SECRET.match(m.group(1)) else m.group(1)
    return {'name': norm_package(name), 'spec': redact(spec), 'manifest': manifest}


def _pyproject(text):
    """`[project] dependencies = [...]` read with a regex, the same on every
    Python this package supports (3.10 has no tomllib, and two parsers would
    make an inspection depend on the interpreter)."""
    sect = re.search(r'^\[project\]\s*(?:#[^\n]*)?$(.*?)(?=^\[|\Z)', text, re.M | re.S)
    if not sect:
        return []
    # a ']' inside a quoted item ("requests[security]") does not close the list
    block = re.search(r'''^dependencies\s*=\s*\[((?:"[^"]*"|'[^']*'|#[^\n]*|[^\]"'#])*)\]''',
                      sect.group(1), re.M)
    if not block:
        return []
    items = re.findall(r'#[^\n]*|"([^"]*)"|\'([^\']*)\'', block.group(1))
    return [d for d in (_requirement(a or b, 'pyproject.toml') for a, b in items) if d]


def _dependencies(root, notes):
    deps = []
    for name in sorted(os.listdir(root)):
        p = os.path.join(root, name)
        if not os.path.isfile(p):
            continue
        try:
            low = name.lower()
            if low == 'pyproject.toml':
                deps += _pyproject(_manifest(p, 'utf-8-sig'))
            elif re.fullmatch(r'requirements.*\.txt', low):
                deps += [d for d in (_requirement(ln, name)
                                     for ln in _manifest(p, 'utf-8-sig').splitlines()) if d]
            elif low == 'package.json':
                data = json.loads(_manifest(p, 'utf-8-sig'))
                for key in ('dependencies', 'devDependencies'):
                    for dep, spec in sorted((data.get(key) or {}).items()):
                        deps.append({'name': norm_package(dep), 'spec': redact(str(spec)),
                                     'manifest': 'package.json'})
            elif low == 'cargo.toml':
                text = _manifest(p, 'utf-8-sig')
                sect = re.search(r'^\[dependencies\]\s*(?:#[^\n]*)?$(.*?)(?=^\[|\Z)', text, re.M | re.S)
                for dep, rest in re.findall(r'^([A-Za-z0-9_-]+)\s*=\s*(.+)$',
                                            sect.group(1) if sect else '', re.M):
                    v = (re.search(r'[{,]\s*version\s*=\s*"([^"]+)"', rest)
                         if rest.lstrip().startswith('{') else re.search(r'"([^"]+)"', rest))
                    deps.append({'name': norm_package(dep),
                                 'spec': redact(v.group(1)) if v else '', 'manifest': 'Cargo.toml'})
                for dep, body in re.findall(
                        r'^\[dependencies\.([A-Za-z0-9_-]+)\]\s*(?:#[^\n]*)?$(.*?)(?=^\[|\Z)',
                        text, re.M | re.S):
                    v = re.search(r'^\s*version\s*=\s*"([^"]+)"', body, re.M)
                    deps.append({'name': norm_package(dep),
                                 'spec': redact(v.group(1)) if v else '', 'manifest': 'Cargo.toml'})
            elif low == 'go.mod':
                for dep, ver in re.findall(r'^\s*(?:require\s+)?([\w./-]+\.[\w./-]+)\s+(v[\w.+-]+)',
                                           _manifest(p, 'utf-8-sig'), re.M):
                    deps.append({'name': dep.lower(), 'spec': ver, 'manifest': 'go.mod'})
        except (OSError, ValueError, AttributeError, RecursionError) as e:
            notes.append('%s could not be read: %s' % (name, e))
    return deps


def _commands(root, deps):
    tests, builds = [], []
    try:
        scripts = json.loads(_manifest(os.path.join(root, 'package.json'), 'utf-8-sig')).get('scripts') or {}
    except (OSError, ValueError, AttributeError, RecursionError):
        scripts = {}
    if not isinstance(scripts, dict):
        scripts = {}
    if 'test' in scripts:
        tests.append('npm test')
    if 'build' in scripts:
        builds.append('npm run build')
    names = {d['name'] for d in deps}
    if 'pytest' in names or os.path.isdir(os.path.join(root, 'tests')) and (
            os.path.isfile(os.path.join(root, 'pyproject.toml'))
            or os.path.isfile(os.path.join(root, 'setup.py'))):
        tests.append('python -m pytest')
    if os.path.isfile(os.path.join(root, 'pyproject.toml')):
        builds.append('python -m build')
    if os.path.isfile(os.path.join(root, 'Cargo.toml')):
        tests.append('cargo test')
        builds.append('cargo build')
    if os.path.isfile(os.path.join(root, 'go.mod')):
        tests.append('go test ./...')
        builds.append('go build ./...')
    return tests, builds


def _inside(rel, prefixes):
    return any(rel == p or rel.startswith(p + '/') for p in prefixes)


def inspect(path):
    """(observation, payload) of the working tree at *path*. The observation
    is what the inspection row keeps; the payload — every file, every
    file-level import edge, the dependencies, whether the graph was truncated —
    is what drift is evaluated on and becomes a content-addressed artifact.
    Files of nested repositories (submodules) are excluded: each is its own
    Repository. Raises Unreadable when the tree cannot be read at all."""
    if not os.path.isdir(path):
        raise Unreadable('repository_missing', path)
    root = os.path.abspath(path)
    nested = sorted(os.path.relpath(p, root).replace(os.sep, '/')
                    for p in repos.find_git_repos(root) if path_key(p) != path_key(root))
    graph = connections.build_hierarchy(root, force=True)
    files = sorted(n['id'][5:] for n in graph['nodes']
                   if n['type'] == 'file' and not _inside(n['id'][5:], nested))
    fileset = set(files)
    edges = sorted({(e['source'][5:], e['target'][5:]) for e in graph['dep_edges']
                    if e['source'].startswith('file:') and e['target'].startswith('file:')
                    and e['source'][5:] in fileset and e['target'][5:] in fileset})
    notes = []
    deps = _dependencies(root, notes)
    unread = bool(notes)                # every note so far is a manifest that could not be read
    tests, builds = _commands(root, deps)
    langs = {}
    for f in files:
        lang = connections._EXT_LANG.get(os.path.splitext(f)[1].lower())
        if lang:
            langs[lang] = langs.get(lang, 0) + 1
    top = sorted(os.listdir(root))
    status = _git(['status', '--porcelain'], root, 15)
    if status is None:
        notes.append('git status failed: the working tree is treated as dirty')
    truncated = bool(graph['meta'].get('truncated'))
    observation = {
        'languages': sorted(([k, v] for k, v in langs.items()), key=lambda x: (-x[1], x[0])),
        'dependencies': deps,
        'frameworks': sorted({d['name'] for d in deps if d['name'] in _FRAMEWORKS}),
        'docs': [n for n in top if re.match(r'readme', n, re.I)]
                + (['docs/'] if os.path.isdir(os.path.join(root, 'docs')) else []),
        'agent_config': [n for w in ('CLAUDE.md', 'AGENTS.md', '.claude') for n in top
                         if n.lower() == w.lower()],
        'test_commands': tests, 'build_commands': builds,
        'dirty': status is None or bool(status.strip()),
        'complete': not truncated,
        'notes': notes,
    }
    payload = {'extractor_version': EXTRACTOR_VERSION, 'files': files,
               'edges': [list(e) for e in edges], 'dependencies': deps,
               'truncated': truncated, 'nested': nested}
    if unread:
        payload['manifests_unread'] = True
    return observation, payload


def diff(previous, payload, prev_obs=None, obs=None):
    """What changed since the previous inspection (context-and-knowledge §6.5)."""
    if previous is None:
        return None
    before, after = set(previous['files']), set(payload['files'])
    def dep(p):
        out = {}
        for d in p['dependencies']:
            out.setdefault((d.get('manifest'), d['name']), []).append(d['spec'])
        return {k: sorted(v) for k, v in out.items()}
    db, da = dep(previous), dep(payload)
    out = {'files_added': len(after - before), 'files_removed': len(before - after),
           'dependencies_added': sorted({n for _, n in set(da) - set(db)}),
           'dependencies_removed': sorted({n for _, n in set(db) - set(da)}),
           'dependencies_changed': sorted({k[1] for k in set(da) & set(db) if da[k] != db[k]})}
    if prev_obs is not None and obs is not None:
        for k in ('test_commands', 'build_commands', 'agent_config', 'frameworks'):
            if list(prev_obs.get(k) or ()) != list(obs.get(k) or ()):
                out.setdefault('changed', []).append(k)
    return out
