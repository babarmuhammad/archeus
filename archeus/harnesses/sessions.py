"""Session adapters (p12-design-gate §13.3): a user's own sessions — found,
launched, resumed and read — one per harness that declares `interactive`.

A separate protocol from the P1 execution adapter, as `calls.py` is for
`call()`: nothing here spawns an execution, and nothing here is supervised. A
session adapter answers five questions about its harness's sessions:

    discover()                  installed?
    capabilities(account)       `interactive`, `resume`, models, efforts
    locate(ref, home, cwd)      is that provider session still there? (its transcript)
    launch_argv(spec)           the terminal command for a new session or a resume
    turns(transcript, limit)    the user and assistant text turns, for a hand-off artifact
    find(home, cwd, since)      a session the harness named itself (pi mints no ref)

Claude Code and pi build their argv with `claude_sessions.launch.build_launch_command`
— the command line the current product ships, whose vocabulary rule (a model
or effort the harness does not know is dropped) is already R1's. The fake
adapter records instead of launching; two of them with different ids are how
R1 and H1 run over two harnesses with no domain change.
"""

import json
import os
import re
import stat
import uuid
from dataclasses import dataclass, field
from typing import Optional

from ..infra import folders
from . import base


def _plain_ref(ref):
    """A session ref that names one file in its folder: text, no separator, no '..', no NUL."""
    return (isinstance(ref, str) and bool(ref) and '\x00' not in ref
            and os.path.basename(ref) == ref and '..' not in ref)


class NotRemovable(Exception):
    """Why a conversation file may not be removed: plain words, never a path."""


#: how far into a conversation file its title and folder are looked for
HEAD_BYTES, HEAD_RECORDS = 1024 * 1024, 40
# a longer opening text is cut before anything masks it: masking megabytes takes seconds
HEAD_TITLE = 4000


def _link(path):
    """Is *path* a link or junction? Read from the link: its target is not touched."""
    try:
        os.readlink(path)
    except (OSError, ValueError):
        return False
    return True


def _real(path):
    return os.path.normcase(os.path.realpath(path))


#: the ids Claude Code gives conversations: only these name a side folder, never `memory`
_CONVERSATION_ID = re.compile(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.IGNORECASE)


def _own_file(root, *parts, folder=False):
    """The plain file (or *folder*) `<root>/<parts>`, reached through no link below *root*; None when
    it is not there. What a delete removes, so anything unsure raises."""
    if not os.path.isdir(root):
        raise NotRemovable('its account folder is not there')
    path = os.path.join(root, *parts)
    what = 'its side folder' if folder else 'its conversation file'
    # both sides resolve *root*, which may itself be a link; anything below it may not
    if os.path.normcase(os.path.realpath(path)) != os.path.normcase(
            os.path.join(os.path.realpath(root), *parts)):
        raise NotRemovable('the way to %s goes through a link' % what)
    try:
        mode = os.lstat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None
    if not (stat.S_ISDIR if folder else stat.S_ISREG)(mode):
        raise NotRemovable('what is stored where %s belongs is not a %s'
                           % (what, 'folder' if folder else 'file'))
    return path


def newest(path):
    """When the file *path*, or any file in the folder *path*, was last written: a folder's
    own time also changes when something in it is removed. Follows no link. Raises for a
    write-protected file, which Windows does not remove, and when a part cannot be read."""
    st = os.lstat(path)
    if not os.path.isdir(path):
        if os.name == 'nt' and not st.st_mode & stat.S_IWRITE:
            raise NotRemovable('one of its files is write-protected')
        return st.st_mtime
    at = 0
    if os.path.normcase(os.path.realpath(path)) == os.path.normcase(
            os.path.join(os.path.realpath(os.path.dirname(path)), os.path.basename(path))):
        with os.scandir(path) as entries:
            at = max([at, *(newest(e.path) for e in entries)])
    return at


def _not_under(projects, name):
    """Raise when `<projects>/*/<name>` or `*/archived/<name>` exists: not where it was
    computed is not gone."""
    try:
        try:
            with os.scandir(projects) as entries:
                folders = [e.path for e in entries]
        except FileNotFoundError:
            return
        for folder in (f for d in folders for f in (d, os.path.join(d, 'archived'))):
            try:
                os.lstat(os.path.join(folder, name))
            except (FileNotFoundError, NotADirectoryError):
                continue
            raise NotRemovable('its conversation is stored under another folder or account')
    except OSError:
        raise NotRemovable('an account folder could not be read') from None


@dataclass(frozen=True)
class SessionSpec:
    """What to launch: a new session (`resume_ref` None) or a resume, on one home."""
    session_id: str
    cwd: str
    home: Optional[str] = None          # the account's home; None: the harness's own
    model: Optional[str] = None
    effort: Optional[str] = None
    resume_ref: Optional[str] = None
    opening: Optional[str] = None       # the opening message (a pointer to an artifact)
    permission_mode: Optional[str] = None   # None: the account's own, nothing is sent


@dataclass(frozen=True)
class Launch:
    argv: list
    env: dict = field(default_factory=dict)
    ref: Optional[str] = None           # the provider session ref, when known before launch


@dataclass(frozen=True)
class Located:
    transcript_path: str
    model: Optional[str] = None
    effort: Optional[str] = None


def _caps(models, efforts):
    return base.Capabilities(frozenset({'interactive', 'resume'}), 'none', tuple(models),
                             efforts=tuple(e for e in efforts if e))


# ── the fake (tests, the judge) ─────────────────────────────────────────────

class FakeSessions:
    """A harness whose provider sessions are files under `<ARCHEUS_HOME>/
    fake_sessions/<id>/<ref>.jsonl`, one `{"role", "text"}` line per turn.
    Launching writes the file (a provider starting a session) and records the
    spec; nothing runs."""

    def __init__(self, id='fake', *, models=('fake-model', 'fake-large'),
                 efforts=('low', 'high'), installed=True, modes=(), presets=()):
        self.id, self._models, self._efforts = id, tuple(models), tuple(efforts)
        self._modes, self._presets = list(modes), list(presets)
        self.installed = installed
        self.launched = []

    def _dir(self):
        from ..infra.paths import archeus_home
        return os.path.join(archeus_home(), 'fake_sessions', self.id)

    def path(self, ref):
        return os.path.join(self._dir(), '%s.jsonl' % ref)

    def write(self, ref, turns):
        """A provider session with these (role, text) turns, as a user made it."""
        os.makedirs(self._dir(), exist_ok=True)
        with open(self.path(ref), 'w', encoding='utf-8') as f:
            for role, text in turns:
                f.write(json.dumps({'role': role, 'text': text}) + '\n')
        return self.path(ref)

    def discover(self):
        return base.HarnessInfo(self.id, self.installed, None, 'fake' if self.installed else None)

    def capabilities(self, account=None):
        return _caps([base.ModelInfo(m) for m in self._models], self._efforts)

    def permission_modes(self, models):
        return self._modes

    def presets(self, models, efforts):
        return self._presets

    def locate(self, ref, home, cwd):
        p = self.path(ref) if _plain_ref(ref) else ''
        return Located(p) if p and os.path.isfile(p) else None

    def own_file(self, ref, home, cwd, homes=()):
        if not _plain_ref(ref) or ':' in ref:
            raise NotRemovable('its stored reference does not name one file')
        return _own_file(self._dir(), '%s.jsonl' % ref)

    def launch_argv(self, spec):
        ref = spec.resume_ref or str(uuid.uuid4())
        if not spec.resume_ref:
            self.write(ref, [])
        self.launched.append(spec)
        argv = ['fake-session', '--ref', ref]
        if spec.model:
            argv += ['--model', spec.model]
        if spec.effort:
            argv += ['--effort', spec.effort]
        if spec.permission_mode:
            argv += ['--permission-mode', spec.permission_mode]
        if spec.opening:
            argv += [spec.opening]
        return Launch(argv, {}, ref)

    def turns(self, transcript_path, limit, tail_bytes=None):
        out = []
        with open(transcript_path, encoding='utf-8-sig', errors='replace') as f:
            size = os.fstat(f.fileno()).st_size
            if tail_bytes is not None and size > tail_bytes:
                f.seek(size - tail_bytes)
                f.readline()                    # the line the window cuts
            for line in f:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if isinstance(obj, dict) and obj.get('role') in ('user', 'assistant') \
                        and obj.get('text'):
                    out.append((obj['role'], str(obj['text'])))
        return out[-limit:] if limit > 0 else []

    def find(self, home, cwd, since):
        return None


# ── Claude Code ─────────────────────────────────────────────────────────────

#: the `--permission-mode` values Archeus passes, named one by one: a mode Claude Code
#: adds is not offered by itself, and the two that skip its checks never are (Q491)
CLAUDE_MODES = ('default', 'plan', 'acceptEdits', 'auto')

def _says_it_asks(path, asking):
    """The asking mode one settings file names, or None when it names none; False when it
    names another, or cannot be read or understood."""
    from . import sources
    got, err = sources._json(path)
    if got is None:
        return False if err else None
    perms = got.get('permissions', {})
    if not isinstance(perms, dict):
        return False
    if 'defaultMode' not in perms:
        return None
    mode = perms['defaultMode']
    mode = 'default' if mode == 'manual' else mode      # the tool's other word for it
    return mode if mode in asking else False


def _to_repository(cwd):
    """*cwd* and its parents up to the repository that holds it, else *cwd* alone."""
    out = [cwd]
    while not os.path.exists(os.path.join(out[-1], '.git')):
        up = os.path.dirname(out[-1])
        if up == out[-1]:
            return [cwd]
        out.append(up)
    return out


class ClaudeCodeSessions:
    """`claude [-r <ref>] [--model] [--effort] ["<opening>"]`, on one config dir.
    Transcripts are `<home>/projects/<enc(cwd)>/<ref>.jsonl`."""
    id = 'claude_code'
    _legacy = 'claude'

    def _home(self, home):
        from claude_sessions import harnesses
        return home or harnesses.home_dir(self._legacy)

    def versions_home(self, home):
        """The folder whose `file-history` holds the saved file versions of a session."""
        return self._home(home)

    def discover(self):
        from claude_sessions import config
        exe = config.get_claude_exe()
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def capabilities(self, account=None):
        from claude_sessions import harnesses
        from .calls import claude_models
        return _caps(claude_models(), harnesses.descriptor(self._legacy)['efforts'])

    def permission_modes(self, models):
        """The ways to ask for permission, `account` (nothing is sent) first. `not_for`:
        those of *models* the mode does not work with."""
        from claude_sessions import config, models as catalogue

        def silent(m):      # a family alias is its newest model
            full = config.current_model(m) if m == catalogue.family(m) else m
            return not config.effective_perm('auto', catalogue.alias(full))

        words = dict(zip(config.PERMS, config.PERM_LABELS))
        return [{'id': i or 'account', 'name': words[i] if i else 'the account’s own',
                 'meaning': config.PERM_PROFILES[i],
                 'not_for': [m for m in models if silent(m)] if i == 'auto' else []}
                for i in ('', *CLAUDE_MODES)]

    def asks_first(self, home, cwd, asking):
        """The mode of *asking* this account names for its sessions here, or None when it
        names none or any file says otherwise. The start must be sent it: the tool can take
        another from a source not read here, or from the conversation it resumes. Of the
        settings files only `permissions.defaultMode` is looked at: they hold keys."""
        from claude_sessions import config, paths, store
        from . import sources
        if folders.unlookable(cwd):
            return None
        cfg = config.resolve_config_dir(self._home(home))
        # the account's folder may itself be off this machine: that was the owner's choice
        away = bool(folders.unlookable(cfg))

        def says(p, own):
            if folders.unlookable(p) and not (own and away):
                return False
            return _says_it_asks(p, asking)

        tool = [says(sources.managed_path() if sources.MANAGED is None else sources.MANAGED,
                     False),
                says(os.path.join(store.project_folder(cfg, paths.encode_component(cwd)),
                                  'claude-settings.json'), True),     # passed as --settings
                says(os.path.join(cfg, 'settings.json'), True)]
        # a repository's own files may only say no: whether the tool takes a mode from
        # them is not known, and in a folder not yet trusted it may not
        theirs = [says(os.path.join(d, '.claude', name), False) for d in _to_repository(cwd)
                  for name in ('settings.json', 'settings.local.json')]
        return None if False in tool + theirs else next(filter(None, tool), None)

    def presets(self, models, efforts):
        """The ready pairs of model and effort that *models* and *efforts* offer now.
        A preset's sub-agent model is left out: a session here holds no such field."""
        from claude_sessions import config, models as catalogue
        offered = {m['id']: m.get('efforts') or efforts for m in models}
        out = []
        for name, meaning, fields in config.launch_presets():
            model, effort = catalogue.alias(fields['model']), fields['effort']
            if effort in efforts and effort in offered.get(model, ()):
                out.append({'name': name, 'meaning': meaning, 'model': model, 'effort': effort})
        return out

    def locate(self, ref, home, cwd):
        from claude_sessions import paths, store
        if not _plain_ref(ref):
            return None
        cfg = self._home(home)
        try:
            folder = store.project_folder(cfg, paths.encode_component(cwd))
        except ValueError:
            return None
        p = os.path.join(folder, '%s.jsonl' % ref)
        # a link under the account folder that leads off this machine is not followed;
        # an account folder that is itself out there was the owner's choice
        if folders.unlookable(p) and not folders.unlookable(cfg):
            return None
        if not base._inside(p, [store.projects_root(cfg)]):
            return None
        try:
            mode = os.stat(p).st_mode
        except (FileNotFoundError, NotADirectoryError):
            return None                 # not there; any other OSError means unknown
        return Located(p) if stat.S_ISREG(mode) else None

    def own_file(self, ref, home, cwd, homes=()):
        """*homes* are every account home Archeus knows, None for the default one."""
        from claude_sessions import config, paths, store
        enc = paths.encode_component(cwd)
        if not (_plain_ref(ref) and store.is_encoded(ref) and store.is_encoded(enc)):
            raise NotRemovable('its stored reference does not name one file')
        name = '%s.jsonl' % ref
        path = _own_file(self._home(home), 'projects', enc, name)
        if path is None:
            # the active folder too: a run without an account uses that one
            for root in {self._home(h) for h in (home, *homes, config.config_dir)}:
                if not os.path.lexists(root) and os.path.isdir(os.path.dirname(root)):
                    continue        # never made or since removed; without its parent, unknown
                if not os.path.isdir(root):
                    raise NotRemovable('an account folder could not be read')
                _not_under(os.path.join(root, 'projects'), name)
        return path

    def own_sides(self, ref, home, cwd):
        """What is kept beside the conversation `own_file` answered for: its folder of
        subagent transcripts and tool results, and its name file (Q483)."""
        from claude_sessions import paths
        if not _CONVERSATION_ID.fullmatch(ref):
            return []
        at = (self._home(home), 'projects', paths.encode_component(cwd))
        return [p for p in (_own_file(*at, ref, folder=True), _own_file(*at, ref + '.name')) if p]

    def launch_argv(self, spec):
        from claude_sessions import paths
        from claude_sessions.launch import build_launch_command
        # the launch builder accepts every value Claude Code knows: this is the last step
        if spec.permission_mode and spec.permission_mode not in CLAUDE_MODES:
            raise RuntimeError('permission mode %r is not one Archeus starts Claude Code with; '
                               'session not started' % spec.permission_mode)
        opts = {'cfgdir': self._home(spec.home), 'model': spec.model or '',
                'effort': spec.effort or '', 'perm': spec.permission_mode or '', 'name': '',
                'worktree': '', 'agent': '', 'prompt': spec.opening or ''}
        choice = 'resume:%s' % spec.resume_ref if spec.resume_ref else 'new'
        args, env, _folder = build_launch_command(spec.cwd, paths.encode_component(spec.cwd),
                                                  choice, opts)
        ref = spec.resume_ref
        if ref is None and '--session-id' in args:
            ref = args[args.index('--session-id') + 1]
        return Launch(list(args), dict(env), ref)

    def turns(self, transcript_path, limit, tail_bytes=None):
        from claude_sessions import transcript
        out = [(m['role'], m['text']) for m in transcript.iter_transcript(transcript_path, tail_bytes=tail_bytes)
               if m.get('role') in ('user', 'assistant') and m.get('text')]
        return out[-limit:] if limit > 0 else []

    def find(self, home, cwd, since):
        return None             # a new Claude session's ref is chosen before launch

    def outside(self, home, most, until, clock):
        """([(mtime, ref, path)] newest first, links not followed, cut): the
        conversation files of one account home, by name, size and time only. At
        most *most* files are looked at, and none after *until*."""
        from claude_sessions import store
        root = self._home(home)
        projects = store.projects_root(root)
        found, links, looked = [], 0, 0
        if not os.path.lexists(projects):
            return found, links, False
        # a link is told from the link itself: resolving one would follow it
        if _link(projects) or _real(projects) != os.path.normcase(
                os.path.join(os.path.realpath(root), 'projects')):
            return found, 1, False
        with os.scandir(projects) as scan:
            for d in scan:
                if clock() >= until:
                    return sorted(found, reverse=True), links, True
                if _link(d.path) or _real(d.path) != os.path.normcase(
                        os.path.join(os.path.realpath(projects), d.name)):
                    links += 1
                    continue
                if not (store.is_encoded(d.name) and d.is_dir(follow_symlinks=False)):
                    continue
                try:
                    with os.scandir(d.path) as entries:
                        for f in entries:
                            ref, ext = os.path.splitext(f.name)
                            # `agent-*` are a subagent's own file
                            if ext != '.jsonl' or not store.is_encoded(ref) \
                                    or ref.startswith('agent-'):
                                continue
                            if looked >= most or clock() >= until:
                                return sorted(found, reverse=True), links, True
                            looked += 1
                            try:
                                st = f.stat(follow_symlinks=False)
                            except OSError:
                                continue
                            if stat.S_ISLNK(st.st_mode):
                                links += 1
                            elif stat.S_ISREG(st.st_mode) and st.st_size:
                                found.append((st.st_mtime, ref, f.path))
                except OSError:
                    continue
        return sorted(found, reverse=True), links, False

    def head(self, path):
        """(title, cwd) from the start of one listed file, or None when it is not a
        person's conversation: an Archeus call, a subagent's, nothing said, or no
        folder it could be found by again."""
        from claude_sessions import paths, sessions, transcripts
        folder = os.path.normcase(os.path.basename(os.path.dirname(path)))
        title, first, cwd, said, after_first, side = '', '', '', False, 0, None
        # one record at its bound (a pasted screenshot is one), and room for those before it
        for obj in transcripts.iter_json(path, max_bytes=transcripts.MAX_LINE + HEAD_BYTES):
            if obj.get('entrypoint') == 'sdk-cli':
                return None
            at = obj.get('cwd')
            if not cwd and isinstance(at, str) and os.path.normcase(
                    paths.encode_component(at)) == folder:
                cwd = at
            if obj.get('type') == 'ai-title':
                got = obj.get('title') or obj.get('aiTitle') or obj.get('content')
                title = got.strip() if isinstance(got, str) else title
            msg = obj.get('message')
            role = msg.get('role') if isinstance(msg, dict) else None
            if role in ('user', 'assistant') and side is None:
                side = obj.get('isSidechain') is True
                if side:            # a subagent's file opens with one; a conversation does not
                    return None
            if role in ('user', 'assistant') and not obj.get('isMeta') \
                    and not obj.get('isSidechain'):
                for text in sessions._extract_texts(obj):
                    if not text or transcripts.INJECTED.match(text):
                        continue
                    if role == 'user' and sessions.is_headless_text(text):
                        return None
                    said = True
                    if role == 'user' and not first and sessions._good_text(text):
                        first = text
            after_first += bool(first)
            if cwd and (title and said or after_first >= HEAD_RECORDS):
                break
        # a drive letter only on Windows: looking at a UNC folder would log on to that machine
        if not (said and cwd) or not base._absolute(cwd):
            return None
        return (title or first)[:HEAD_TITLE], cwd


# ── pi ──────────────────────────────────────────────────────────────────────

class PiSessions:
    """`pi [--session <ref>] [--model] [--thinking] [-- "<opening>"]` on one pi
    home. pi names a new session itself, so its ref is found after launch:
    the one session of that cwd started after the launch, never a guess
    between two (p12-design-gate §28)."""
    id = 'pi'
    _legacy = 'pi'

    def _home(self, home):
        from claude_sessions import harnesses
        return home or harnesses.home_dir(self._legacy)

    def _folder(self, home, cwd):
        from claude_sessions import paths
        return os.path.join(self._home(home), 'projects', paths.encode_component(cwd))

    def discover(self):
        from claude_sessions import harnesses
        exe = None if 'pi' in harnesses.disabled() else harnesses.exe('pi')
        return base.HarnessInfo(self.id, bool(exe), None, exe)

    def capabilities(self, account=None):
        from claude_sessions import harnesses
        from .calls import pi_offers
        models, note = pi_offers(account)
        caps = _caps(models, harnesses.descriptor(self._legacy)['efforts'])
        return base.Capabilities(caps.capabilities, caps.enforcement, caps.models,
                                 caps.structured_output, caps.efforts, models_note=note)

    def locate(self, ref, home, cwd):
        from claude_sessions import pi
        if not _plain_ref(ref):
            return None
        folder = self._folder(home, cwd)
        p = pi.transcript_path(folder, ref)
        sdir = pi._dir_for(folder)                    # pi's own session dir, not our sidecar folder
        if not p or not sdir or not os.path.isabs(sdir) or not base._inside(p, [sdir]) or not os.path.isfile(p):
            pi.check_readable(self._home(home))       # raises: unknown, not gone
            return None
        return Located(p)

    def launch_argv(self, spec):
        from claude_sessions import paths
        from claude_sessions.launch import build_launch_command
        opts = {'cfgdir': self._home(spec.home), 'model': spec.model or '',
                'effort': spec.effort or '', 'perm': '', 'name': '', 'worktree': '',
                'agent': '', 'prompt': spec.opening or ''}
        choice = 'resume:%s' % spec.resume_ref if spec.resume_ref else 'new'
        args, env, _folder = build_launch_command(spec.cwd, paths.encode_component(spec.cwd),
                                                  choice, opts)
        return Launch(list(args), dict(env), spec.resume_ref)

    def turns(self, transcript_path, limit, tail_bytes=None):
        from claude_sessions import pi, transcripts
        out = []
        for obj in transcripts.iter_json(transcript_path, prefilter='"message"',
                                         tail_bytes=tail_bytes):
            m = obj.get('message') if obj.get('type') == 'message' else None
            if not isinstance(m, dict):
                continue
            if m.get('role') in ('user', 'assistant'):
                text = pi._text(m.get('content'))
                if text:
                    out.append((m['role'], text))
        return out[-limit:] if limit > 0 else []

    def find(self, home, cwd, since):
        from claude_sessions import pi
        new = [p for mtime, p in pi._files(pi._dir_for(self._folder(home, cwd)))
               if mtime >= since]
        sid = pi._sid(new[0]) if len(new) == 1 else None
        return sid if _plain_ref(sid) else None


def real_session_adapters():
    return [ClaudeCodeSessions(), PiSessions()]
