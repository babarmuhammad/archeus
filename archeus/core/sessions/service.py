"""The session service (p12-design-gate §9, §10.2, §14): what surrounds each
session command, outside any transaction.

    before   ask the harness's session adapter what the world says — is the
             provider session still there, what does the target offer, what
             are the source's text turns — and pass the answers in as data
    command  one writer transaction (core/application/sessions.py)
    after    the launcher: write the delivery copy, build the argv through the
             adapter, open the terminal through the node, record the outcome

A restarted Core runs `sweep()` once: launches a previous Core was asked for
are settled as expired, never replayed (D21), and every OPEN session's
provider session is looked for.
"""

import hashlib
import logging
import os
import re
import shutil
import sys
import threading
import time
from datetime import datetime, timezone

from ...harnesses import sessions as SA
from ...infra.artifacts import store as artifacts
from ...infra import folders
from ...infra.db import rows
from ...infra.paths import is_absolute
from ..application import queries, updates
from ..application.executions import LIVE
from ..application import sessions as S
from ..application.world import Conflict
from ..domain import entities
from ..homes import scrub_shape, scrub_text
from ..redact import after, last_mark, redact, scrub
from ..world import inspection
from ..world.inspection import known_key

log = logging.getLogger('archeus.sessions')

#: a stored transcript as the API serves it: messages a page, characters a message,
#: the newest messages kept, and the largest file read at all
TRANSCRIPT_PAGE, TRANSCRIPT_CHARS, TRANSCRIPT_TURNS = 100, 20000, 5000
TRANSCRIPT_BYTES = 256 * 1024 * 1024
#: how much of a session's end is read for the hand-over a mission starts from
HANDOVER_TAIL = 32 * 1024 * 1024
#: saved file versions: the largest version compared (bytes, lines), and the most of a
#: diff sent (lines, characters a line)
# ponytail: a request redacts both whole versions, about 4 s at these bounds; raise them
# only with a faster redaction
DIFF_BYTES, DIFF_INPUT_LINES = 384 * 1024, 6000
DIFF_SHOWN, DIFF_LINE_CHARS = 2000, 2000
# the user's name where `scrub_shape` does not see one: Git Bash's `/c/Users/<name>`, a
# share's `Users` folder, and a harness's folder for a project (`projects/C--Users-<name>-…`),
# where the name's end cannot be told
_HOME_NAME = re.compile(r'(?i)(^/[a-z]/users/|^[\\/]{2}(?:[^\\/]+[\\/]){1,2}users[\\/]'
                        r'|[\\/]projects[\\/](?:[a-z]-)?-(?:users|home)-)[^\\/]+')
_VERSION = re.compile(r'0|[1-9][0-9]{0,8}')
_KIND = {'@': 'hunk', '+': 'add', '-': 'del', ' ': 'context', '\\': 'note'}
#: a conversation written to this lately may still be open in a terminal
RECENT_S = 120
#: conversations started outside Archeus: a page, and the most files and seconds spent
#: finding them (the same again for reading their heads)
OUTSIDE_PAGE, OUTSIDE_FILES, OUTSIDE_SECONDS, OUTSIDE_TITLE = 100, 20000, 5, 200


#: a sign-in window (Q500): the tool as `claude_sessions.harnesses` names it (its
#: `descriptor` answers Claude Code for any other id), its name, and what to do there
SIGN_IN = {'claude_code': ('claude', 'Claude Code', 'Type /login in it, sign in, then exit.'),
           'codex': ('codex', 'Codex', 'Follow the sign-in, then close the window.'),
           'pi': ('pi', 'pi', 'Sign in when pi asks, then exit.')}
#: all the window is given of Core's environment: what a terminal and a browser sign-in
#: need. An allow list, because the names of secrets cannot be guessed
_PROXY_ENV = frozenset(('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'ALL_PROXY'))
_CERT_ENV = frozenset(('NODE_EXTRA_CA_CERTS', 'SSL_CERT_FILE', 'SSL_CERT_DIR',
                       'CODEX_CA_CERTIFICATE'))
_WINDOWS_ENV = frozenset((
    'PATH', 'PATHEXT', 'SYSTEMROOT', 'SYSTEMDRIVE', 'WINDIR', 'COMSPEC', 'TEMP', 'TMP',
    'USERPROFILE', 'USERNAME', 'HOMEDRIVE', 'HOMEPATH', 'APPDATA', 'LOCALAPPDATA',
    'PROGRAMDATA', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMW6432', 'COMMONPROGRAMFILES',
    'COMMONPROGRAMFILES(X86)', 'COMMONPROGRAMW6432', 'OS', 'PROCESSOR_ARCHITECTURE',
    'CLAUDE_CODE_GIT_BASH_PATH'))
_POSIX_ENV = frozenset((
    'PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'LANGUAGE', 'TERM', 'TMPDIR',
    'DISPLAY', 'WAYLAND_DISPLAY', 'XAUTHORITY', 'DBUS_SESSION_BUS_ADDRESS', 'BROWSER'))
#: macOS and most Linux terminals are started through a launcher that ends at once, so
#: the window cannot be watched: a second press this soon opens no second one
SIGN_IN_AGAIN_S = 15
_clock = time.monotonic


def _window_env(name, windows=os.name == 'nt'):
    """May the sign-in window have Core's variable *name*?"""
    if name.upper() in _PROXY_ENV:
        return True
    if windows:
        return name.upper() in _WINDOWS_ENV | _CERT_ENV
    return name in _POSIX_ENV | _CERT_ENV or name.startswith(('LC_', 'XDG_'))


def _bare_env():
    return {k: v for k, v in os.environ.items() if _window_env(k)}


def _on_macos(argv, var='', given=None):
    """Terminal.app runs the user's own shell, which gets none of our environment: the
    folder is said on the line, and the tools' own keys are unset there."""
    from claude_sessions import harnesses
    unset = {k for i in harnesses.ids() for k in harnesses.descriptor(i)['env_pops']}
    if var and not given:
        unset |= {var}
    return ['/usr/bin/env', *[x for k in sorted(unset) for x in ('-u', k)],
            *(['%s=%s' % (var, given)] if given else []), *argv]


def _count(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


class Refused(Conflict):
    """A session operation the world does not allow now (409): the reason says why."""


class _NotShown(Exception):
    """A saved version whose contents are not compared; the argument is the status."""


def delivery_path(cwd, session_id, artifact_sha):
    """`<cwd>/.archeus/sessions/<id>-<sha12>.md`: the delivery copy of one brief (D15). Keyed by
    the artifact's sha, so a later brief for the same session gets its own copy and the agent
    is not pointed at a stale one. Never overwritten, never read back, inside the `.archeus/`
    directory whose `.gitignore` is `*`."""
    from claude_sessions import store
    return store.workfile(cwd, 'sessions', '%s-%s.md' % (session_id, artifact_sha[:12]))


def _iso(mtime):
    at = datetime.fromtimestamp(min(max(mtime, 0), 4e9), timezone.utc)
    return at.strftime('%Y-%m-%dT%H:%M:%SZ')


def opening(session_id, path, what):
    return ('Before anything else, read %s: it is %s, rendered by Archeus for session %s. '
            'It describes the work as it is now; it grants no permission.' % (path, what,
                                                                               session_id))


def _within(here, roots):
    """Is *here* (a path_key) one of *roots* or inside one? A root with nothing above it
    ('/') bounds nothing and is skipped, not matched as a prefix of every path; a drive
    root keeps its separator and bounds its drive."""
    for root in roots:
        base = root.rstrip(os.sep)
        if base and (here == root or here.startswith(base + os.sep)):
            return True
    return False


class SessionService:
    def __init__(self, db, *, system, adapters, node):
        self.db, self.system, self.node = db, system, node
        self.adapters = {a.id: a for a in adapters}
        self.clock = time.time
        self._deleting, self._lock = set(), threading.Lock()    # deletes running now
        # ponytail: the windows are remembered in memory, so a restarted Core forgets them
        self._windows, self._window_lock = {}, threading.Lock()

    def _do(self, command, actor, key=None, **kw):
        return self.db.writer.execute(command, dict(kw, actor=actor), idempotency_key=key)

    def _session(self, session_id):
        with self.db.read() as r:
            row = rows.get(r, entities.Session, session_id)
            if row is None:
                from ..application.lifecycle import NotFound
                raise NotFound(session_id)
            s = row.entity
            home = None
            if s.account_id is not None:
                a = rows.get(r, entities.Account, s.account_id)
                home = a.entity.home_ref if a else None
        return s, home

    def _home(self, account_id):
        if account_id is None:
            return None
        with self.db.read() as r:
            a = rows.get(r, entities.Account, account_id)
        return a.entity.home_ref if a else None

    def _installed(self, a):
        try:
            return a.discover().installed
        except Exception:
            # the harness's own probe broke: that is a refusal of it, with the cause logged
            log.exception('discovery of harness %s failed', a.id)
            return False

    def adapter(self, harness_id, need=('interactive',), account_id=None, home=None):
        """(adapter, models, efforts): the models are the ones THIS account can
        run (C-22) — its home's, never another account's."""
        a = self.adapters.get(harness_id)
        if a is None or not self._installed(a):
            raise Refused('%s is not installed' % harness_id)
        home = home or self._home(account_id)
        from ...harnesses.base import AccountRef
        caps = a.capabilities(AccountRef(account_id or harness_id, home) if home else None)
        missing = [c for c in need if c not in caps.capabilities]
        if missing:
            raise Refused('%s does not declare %s' % (harness_id, ', '.join(missing)))
        models = [m if isinstance(m, str) else m.id for m in caps.models]
        return a, models, list(caps.efforts)

    def modes(self, harness_id, models):
        """The permission modes of *harness_id*; empty for a tool that has none."""
        got = getattr(self.adapters.get(harness_id), 'permission_modes', None)
        return list(got(models)) if got else []

    def _account_asks(self, a, home, cwd):
        """The asking mode the account names, read for this very start and sent with it;
        None too for a tool whose default cannot be read."""
        got = getattr(a, 'asks_first', None)
        return got(home, cwd, S.ASKING_MODES) if got else None

    def offers(self, harness):
        """What the screens offer with the tool of one harness view."""
        a = self.adapters.get(harness['id'])
        if a is None or not harness['installed']:
            return {'permission_modes': [], 'presets': []}
        presets = getattr(a, 'presets', None)
        return {'permission_modes': self.modes(a.id, [m['id'] for m in harness['models']]),
                'presets': list(presets(harness['models'], harness['efforts']))
                if presets else []}

    # ── the world, before a command ──

    def _locate(self, s, home, adapter):
        """The provider session's transcript, finding a ref the harness chose
        itself (pi) when none is recorded; None when it cannot be found."""
        ref = s.provider_session_ref
        if ref is None:
            ref = self._ask(s, adapter.find, home, s.cwd, _epoch(s.started_at))
            if ref is None:
                return None
            self._do(S.observe, self.system, session_id=s.id, provider_session_ref=ref)
        got = self._ask(s, adapter.locate, ref, home, s.cwd)
        if got is not None and got.transcript_path != s.transcript_path:
            self._do(S.observe, self.system, session_id=s.id,
                     transcript_path=got.transcript_path)
        return got

    def _ask(self, s, call, *args):
        """An adapter that fails to answer says nothing about the session: it stays as
        it is and the operation is refused (owner Q353)."""
        try:
            return call(*args)
        except Exception:
            log.exception('session %s: its provider session could not be checked', s.id)
            raise Refused('the provider session of %s could not be checked'
                          % s.id)

    # ── operations ──

    @staticmethod
    def _startable(cwd, network):
        """Before any look at *cwd*. *network*: asked from this computer, the only place a
        start in a network folder is taken from: looking there signs it in to the server."""
        if not network and folders.unlookable(cwd) == folders.NETWORK:
            raise Refused('That folder is on a network. A session there is started from the '
                          'computer running Archeus.')

    @staticmethod
    def _there(cwd):
        """`isdir`; a network folder is asked from a process with a time limit."""
        if folders.unlookable(cwd) != folders.NETWORK:
            return os.path.isdir(cwd)
        try:
            return inspection.apart('isdir', cwd, inspection.WALK_SECONDS).get('found')
        except TimeoutError:
            raise Refused('That folder did not answer in time. Nothing was started.') from None

    def _checked_cwd(self, cwd, project_id, exists=True, network=True):
        """The cwd is an existing absolute directory, inside a root of the project
        when the session names one; a session resumed later launches there, so this
        runs at every launch too. Returns the cwd without a trailing separator, the
        spelling the session stores and the sweep later locates by. A conversation
        that is recorded and not launched need not have its folder any more."""
        if not (isinstance(cwd, str) and is_absolute(cwd)):
            raise ValueError('cwd %r is not absolute' % (cwd,))
        cwd = os.path.normpath(cwd)
        away = bool(folders.unlookable(cwd))
        if exists:
            self._startable(cwd, network)
            if not away and not os.path.isdir(cwd):
                raise ValueError('cwd %r is not a directory' % cwd)
        if project_id is not None:
            with self.db.read() as r:
                p = rows.get(r, entities.Project, project_id)
            if p is None:
                raise ValueError('project %r is unknown' % project_id)
            if not any(inspection.inside(cwd, root) for root in p.entity.root_paths):
                raise ValueError('cwd %r is outside the project' % cwd)
        # after the project: a folder that leads away from a local one is never asked
        if exists and away and not self._there(cwd):
            raise ValueError('cwd %r is not a directory' % cwd)
        return cwd

    def register(self, actor, key=None, *, network=False, **kw):
        ref = kw['provider_session_ref'] = kw.get('provider_session_ref') or None
        if ref is None:
            kw['cwd'] = self._checked_cwd(kw.get('cwd'), kw.get('project_id'),
                                          network=network)
        a, models, efforts = self.adapter(kw['harness_id'], need=(),
                                          account_id=kw.get('account_id'))
        if ref is not None:
            self._adopt(a, kw)
        return self._do(S.open_session, actor, key, mode='manual', models=models, efforts=efforts,
                        modes=self.modes(a.id, models), **kw)

    def launch(self, actor, key=None, *, network=False, **kw):
        """A new interactive session in a terminal."""
        kw['cwd'] = self._checked_cwd(kw.get('cwd'), kw.get('project_id'), network=network)
        a, models, efforts = self.adapter(kw['harness_id'], account_id=kw.get('account_id'))
        out = self._do(S.open_session, actor, key, mode='interactive_attached', launch=True,
                       models=models, efforts=efforts, modes=self.modes(a.id, models), **kw)
        return dict(out, launch=self._launch(out['id']))

    def resume(self, actor, *, session_id, request_id, model=None, effort=None,
               permission_mode=None, deliver_brief=False, here=False, key=None, network=False):
        """*here*: asked from this computer, where a person can be at the terminal."""
        s, home = self._session(session_id)
        a, models, efforts = self.adapter(s.harness_id, need=('interactive', 'resume'),
                                          home=home)
        unopened = S.never_opened(s)      # nothing to look for: it is launched as new
        # before the session is marked resumed; a repeat too, which still reads for the folder
        self._startable(s.cwd, network)
        if s.mode != 'headless' and s.last_request != request_id and not unopened:
            if not folders.unlookable(s.cwd) and not os.path.isdir(s.cwd):
                raise Refused('its folder is no longer there, so this session cannot '
                              'be resumed')
            got = self._locate(s, home, a)
            if got is None:
                if not s.provider_session_ref:   # '' is no ref, as the sweep and adapters read it
                    raise Refused('the provider session of %s is not known yet' % session_id)
                if s.state == 'OPEN':
                    self._vanish(s, 'the provider session could not be found')
                raise Refused('the provider session of %s is gone' % session_id)
            if s.state == 'LOST':                 # found again: a remounted drive
                self._do(S.reappeared, self.system, session_id=s.id,
                         transcript_path=got.transcript_path)
        # read only where a text would go (a brief, or a hand-over never delivered)
        asks = (self._account_asks(a, home, s.cwd)
                if not here and (deliver_brief or unopened) else None)
        out = self._do(S.resume, actor, key, session_id=session_id, request_id=request_id,
                       models=models, efforts=efforts, model=model, effort=effort,
                       permission_mode=permission_mode, modes=self.modes(a.id, models),
                       with_brief=deliver_brief, here=here, account_asks=bool(asks))
        if out['duplicate']:
            return out
        sha = out['artifact_sha'] if deliver_brief else None
        what = 'the brief of what changed since this session was last used'
        if unopened and s.handoff_artifact_sha:     # it never received its hand-over
            sha = s.handoff_artifact_sha
            what = 'the context handed over from session %s' % s.handoff_from_session_id
        return dict(out, launch=self._launch(session_id, sha, what, asks))

    def handover_turns(self, session_id):
        """The text turns a mission that starts from *session_id* is told (ADR-0055
        clause 2), or None for a session linked to a mission, which is told from that
        mission's state. Read-only, nothing is observed on the way. A conversation
        that cannot be read in full raises `Refused` with why."""
        s, home = self._session(session_id)
        if s.mission_id is not None:
            return None
        a = self.adapters.get(s.harness_id)
        gone = Refused('its conversation is gone')
        unreadable = Refused('its conversation could not be read')
        if a is None or not s.provider_session_ref:
            raise unreadable
        try:
            got = a.locate(s.provider_session_ref, home, s.cwd)
            if got is None:
                raise gone
            with open(got.transcript_path, 'rb'):    # the readers answer [] for unreadable
                pass
            turns = a.turns(got.transcript_path, 400, tail_bytes=HANDOVER_TAIL)
        except Refused:
            raise
        except FileNotFoundError:
            raise gone
        except Exception:
            log.exception('session %s: its transcript could not be read', s.id)
            raise unreadable
        if not turns:
            raise unreadable
        return [list(t) for t in turns]

    def handoff(self, actor, *, source_session_id, request_id, harness_id, account_id=None,
                model=None, effort=None, permission_mode=None, reason='', here=False,
                key=None, network=False):
        src, home = self._session(source_session_id)
        self._startable(src.cwd, network)       # before a new session is recorded
        a, models, efforts = self.adapter(harness_id, account_id=account_id)
        turns = None
        if src.mission_id is None:
            # read-only: a hand-off never writes its source (invariant 6), not
            # even what Core found out about it on the way
            sa = self.adapters.get(src.harness_id)
            got = self._ask(src, sa.locate, src.provider_session_ref, home, src.cwd) \
                if sa is not None and src.provider_session_ref else None
            turns = [list(t) for t in sa.turns(got.transcript_path, 400)] if got else None
        asks = None if here else self._account_asks(a, self._home(account_id), src.cwd)
        out = self._do(S.handoff, actor, key, source_session_id=source_session_id,
                       request_id=request_id, harness_id=harness_id, account_id=account_id,
                       model=model, effort=effort, reason=reason, turns=turns, models=models,
                       efforts=efforts, permission_mode=permission_mode,
                       modes=self.modes(a.id, models), here=here,
                       account_asks=bool(asks))
        if out['duplicate']:
            return out
        return dict(out, launch=self._launch(out['id'], out['handoff_artifact_sha'],
                                             'the context handed over from session %s'
                                             % source_session_id, asks))

    # ── conversations started outside Archeus ──

    def _adopt(self, a, kw):
        """The named conversation must be one the adapter finds in that account.
        Without a cwd its folder, title and last use are read from the account:
        a listed folder is masked, so no screen can send it back."""
        ref, cwd = kw['provider_session_ref'], kw.get('cwd')
        if cwd is None and not kw.get('account_id'):
            raise ValueError('name the account that holds the conversation, or its folder')
        home, derived = self._home(kw.get('account_id')), None
        try:
            if cwd is None and hasattr(a, 'outside'):
                found, _links, cut = a.outside(home, OUTSIDE_FILES,
                                               self.clock() + OUTSIDE_SECONDS, self.clock)
                hit = self._newest(a, home, [c for c in found if c[1] == ref])
                if hit is None and cut:
                    raise Refused('that account has too many conversations to look through in '
                                  'time, so this one was not reached')
                if hit is None:
                    raise ValueError('that account holds no such conversation')
                mtime, _ref, title, cwd = hit
                derived = {'title': title, 'used_at': _iso(mtime)}
            if cwd is not None:
                cwd = self._checked_cwd(cwd, kw.get('project_id'), exists=False)
            got = a.locate(ref, home, cwd) if cwd is not None else None
        except ValueError:          # `Refused` is one
            raise
        except Exception:
            log.exception('the conversation to add could not be checked')
            raise Refused('the conversation could not be checked')
        if got is None:
            raise ValueError('that account holds no such conversation')
        if derived:     # not part of the request: a retry may read the file differently
            kw['cwd'] = None
            kw['derived'] = dict(derived, cwd=cwd, transcript_path=got.transcript_path)
        else:
            kw['cwd'], kw['transcript_path'] = cwd, got.transcript_path

    @staticmethod
    def _newest(a, home, files):
        """(mtime, ref, title, cwd) of the newest of one name's *files*, newest first,
        that `locate` would resume, or None."""
        for mtime, ref, path in files:
            try:
                head = a.head(path)
                got = a.locate(ref, home, head[1]) if head else None
            except (OSError, ValueError):
                continue
            # the same name under another folder is not the one `locate` would resume
            if got is not None and os.path.normcase(got.transcript_path) == os.path.normcase(path):
                return (mtime, ref, *head)
        return None

    def outside(self, account_id, homes, *, folder='', word='', offset=0, deleted=False):
        """One page of the conversations in a registered account's own folder that
        Archeus has no record of, newest first; with *deleted*, those whose record
        was deleted here. Reads nothing but names, sizes, times and file heads,
        and writes nothing."""
        with self.db.read() as r:
            row = rows.get(r, entities.Account, account_id)
            if row is None:
                from ..application.lifecycle import NotFound
                raise NotFound(account_id)
            account = row.entity
            labels = {x.entity.id: x.entity.label for x in rows.where(r, entities.Account)}
            # this account's records (and those of none) by name: all deleted? Another
            # account's live record keeps the row, which says who holds it
            mine, held = {}, {}
            for s in (x.entity for x in rows.where(r, entities.Session)):
                if s.harness_id != account.harness_id or not s.provider_session_ref:
                    continue
                k = s.provider_session_ref.casefold()
                if s.account_id in (account_id, None):
                    mine[k] = mine.get(k, True) and s.deleted_at is not None
                elif s.deleted_at is None:
                    held[k] = labels.get(s.account_id)
            projects = [(known_key(root), root, p.id, p.name)
                        for p in (x.entity for x in rows.where(r, entities.Project))
                        if p.state != 'ARCHIVED' for root in p.root_paths]
        projects.sort(key=lambda p: len(p[0]), reverse=True)    # the nearest root wins
        out = {'status': 'ok', 'conversations': [], 'next_offset': None, 'cut': False,
               'deleted': 0, 'links': 0}
        a = self.adapters.get(account.harness_id)
        if not hasattr(a, 'outside'):
            return dict(out, status='unsupported')
        home = account.home_ref
        if home and not os.path.isdir(home):
            return dict(out, status='no_folder')
        try:
            found, out['links'], out['cut'] = a.outside(
                home, OUTSIDE_FILES, self.clock() + OUTSIDE_SECONDS, self.clock)
        except OSError:
            log.exception('account %s: its conversations could not be listed', account_id)
            return dict(out, status='unreadable')
        names = {}              # one name is one conversation, however many folders hold it
        for c in found:
            names.setdefault(c[1].casefold(), []).append(c)
        out['deleted'] = sum(1 for k in names if mine.get(k))
        pool = [(k, files) for k, files in names.items()
                if mine.get(k) is (True if deleted else None)]
        folder, word = folder.casefold(), word.casefold()
        until, i, page = self.clock() + OUTSIDE_SECONDS, offset, out['conversations']
        while i < len(pool) and len(page) < OUTSIDE_PAGE:
            if self.clock() >= until:
                out['cut'] = True
                break
            k, files = pool[i]
            i += 1
            hit = self._newest(a, home, files)
            if hit is None:
                continue
            mtime, ref, title, cwd = hit
            title = scrub_shape(scrub_text(redact(title), homes))[:OUTSIDE_TITLE]
            shown = _shown_path(cwd, '', homes)
            if folder not in shown.casefold() or word not in title.casefold():
                continue
            # a folder that may lead off this machine is neither resolved nor looked at
            away = folders.unlookable(cwd)
            project = next((p for p in projects if inspection.inside(cwd, p[1])), (None,) * 4)
            page.append({'ref': ref, 'title': ' '.join(title.split()), 'folder': shown,
                         'last_used': _iso(mtime),
                         'folder_gone': not away and not os.path.isdir(cwd),
                         'folder_unchecked': bool(away), 'held_by': held.get(k),
                         'project_id': project[2], 'project': project[3]})
        out['next_offset'] = i if i < len(pool) else None
        return out

    def transcript(self, session_id, offset, homes):
        """One page of the stored provider session's user and assistant text.
        Read-only: nothing is observed or marked lost on the way. The path comes
        from the adapter and the stored session, never from the caller."""
        s, home = self._session(session_id)
        out = {'status': 'ok', 'messages': [], 'offset': offset, 'next_offset': None,
               'total': 0, 'omitted': 0}
        a = self.adapters.get(s.harness_id)
        if a is None:
            return dict(out, status='unreadable')
        if not s.provider_session_ref:
            return dict(out, status='none')
        try:
            got = a.locate(s.provider_session_ref, home, s.cwd)
            if got is None:
                return dict(out, status='gone')
            with open(got.transcript_path, 'rb') as f:       # the readers answer [] for unreadable
                if os.fstat(f.fileno()).st_size > TRANSCRIPT_BYTES:
                    return dict(out, status='too_large')
            # ponytail: every page reads the whole file; index offsets if long sessions page slowly
            turns = a.turns(got.transcript_path, sys.maxsize)
        except FileNotFoundError:
            return dict(out, status='gone')
        except Exception:
            log.exception('session %s: its transcript could not be read', s.id)
            return dict(out, status='unreadable')
        # offsets count from the session's first turn: a session that grows between two
        # pages moves what is kept, and must not move where the next page starts
        omitted = max(0, len(turns) - TRANSCRIPT_TURNS)
        start = max(offset, omitted)
        state, page = None, []
        for i, (role, text) in enumerate(turns):
            if i >= start + TRANSCRIPT_PAGE:
                break
            if i < start:                   # a key opened earlier stays masked here
                state = after(state, 'json', last_mark(text), text)
                continue
            clean, state = scrub(text, state, 'json')
            clean = scrub_shape(scrub_text(clean, homes))
            page.append({'role': role, 'text': clean[:TRANSCRIPT_CHARS],
                         'cut': len(clean) > TRANSCRIPT_CHARS})
        end = start + len(page)
        return dict(out, messages=page, offset=start, total=len(turns), omitted=omitted,
                    next_offset=end if end < len(turns) else None)

    # ── saved file versions: read-only, like the transcript ──

    def _saved(self, session_id):
        """(status, the session, its account folder, {file id: entry of `history`},
        `history`'s answer). The ids are this session's own: no path comes from a caller."""
        from claude_sessions import checkpoints
        s, home = self._session(session_id)
        a = self.adapters.get(s.harness_id)
        none = (s, None, {}, {'recognised': True, 'orphans': 0})
        if not hasattr(a, 'versions_home'):
            return ('unsupported', *none)
        if not s.provider_session_ref:
            return ('none', *none)
        try:
            cfg = a.versions_home(home)
            if not os.path.isdir(cfg):
                return ('no_folder', *none)
            got = a.locate(s.provider_session_ref, home, s.cwd)
            if got is None:
                return ('gone', *none)
            if os.path.getsize(got.transcript_path) > TRANSCRIPT_BYTES:
                return ('too_large', *none)
            with open(got.transcript_path, 'rb'):    # `history` reads unreadable as empty
                pass
            # ponytail: every list and every diff reads the whole transcript; cache the
            # list if long sessions diff slowly
            h = checkpoints.history(s.provider_session_ref, got.transcript_path, cfg)
        except Exception:
            log.exception('session %s: its saved file versions could not be read', s.id)
            return ('unreadable', *none)
        files = {hashlib.sha256(('%s\0%s' % (s.id, f['path'])).encode(
            'utf-8', 'surrogatepass')).hexdigest()[:24]: f for f in h['files']}
        return 'ok', s, cfg, files, h

    def file_versions(self, session_id, homes):
        status, s, _cfg, files, h = self._saved(session_id)
        return {'status': status, 'recognised': h['recognised'], 'orphans': h['orphans'],
                'files': [{'id': i, 'name': _shown_path(f['path'], s.cwd, homes),
                           'versions': f['versions']} for i, f in files.items()]}

    def file_diff(self, session_id, file_id, old, new, homes):
        """The lines between two saved versions of one listed file, each whole version
        redacted before they are compared."""
        from claude_sessions import checkpoints
        if not (_VERSION.fullmatch(old) and _VERSION.fullmatch(new)):
            raise ValueError('a version is a whole number')
        old, new = int(old), int(new)
        out = {'status': 'ok', 'lines': [], 'omitted': 0, 'cut_lines': 0, 'masked_only': False,
               'line_endings_changed': False}
        status, s, cfg, files, _h = self._saved(session_id)
        if status in ('gone', 'unreadable', 'too_large'):
            return dict(out, status=status)
        f = files.get(file_id)
        sizes = {v['v']: v['size'] for v in f['versions']} if f else {}
        if old not in sizes or new not in sizes:
            from ..application.lifecycle import NotFound
            raise NotFound(file_id)
        if max(sizes[old], sizes[new]) > DIFF_BYTES:
            return dict(out, status='too_large')
        raw, endings, whole = [], [], []

        def clean(text):
            whole.append(text)
            endings.append(('\r\n' in text, '\r' in text.replace('\r\n', '')))
            raw.append(text.replace('\r\n', '\n').replace('\r', '\n'))
            return masked(text, homes)

        try:
            diff = checkpoints.diff_versions(s.provider_session_ref, f['path'], old, new, cfg,
                                             clean=clean)
        except _NotShown as e:
            return dict(out, status=str(e))
        except Exception:
            log.exception('session %s: two saved versions could not be compared', s.id)
            return dict(out, status='unreadable')
        if len(raw) < 2:
            return dict(out, status='gone')
        lines = diff.split('\n')[2:-1]           # without the two file-name header lines
        if not lines and raw[0] == raw[1] and '\ufffd' in raw[0]:
            return dict(out, status='binary')    # bytes that are no UTF-8 all read the same
        out['masked_only'] = not lines and raw[0] != raw[1]
        # the kinds used, or, where the text is the same, which line has which
        out['line_endings_changed'] = endings[0] != endings[1] or (
            raw[0] == raw[1] and whole[0] != whole[1])
        out['omitted'] = max(0, len(lines) - DIFF_SHOWN)
        out['lines'], out['cut_lines'] = drawn(lines[:DIFF_SHOWN], DIFF_LINE_CHARS)
        return out

    def delete(self, actor, *, session_id, expected_version, only_entry=False):
        """Remove the harness's one conversation file and mark the record deleted:
        intent, then the file, then the result. A record whose conversation another
        record names goes alone, in the first step. A replayed request is judged again,
        never answered from a stored intent, so no idempotency key is taken."""
        with self._lock:
            if session_id in self._deleting:
                raise Refused('session %s is being deleted' % session_id)
            self._deleting.add(session_id)
        try:
            return self._delete(actor, session_id, expected_version, only_entry)
        finally:
            self._deleting.discard(session_id)

    def _delete(self, actor, session_id, expected_version, only_entry):
        s, version = self._row(session_id)
        if s.deleting_at:               # nobody is deleting it: its result was never written
            settled = self._settle_from_disk(s)
            if expected_version == version:             # our own write, not a change to re-read
                expected_version = self._row(session_id)[1]
            s, _ = self._row(session_id)
            if settled['deleted_at']:
                return settled
        deletable = hasattr(self.adapters.get(s.harness_id), 'own_file')
        # why its file cannot go; the command says it only where the file would
        again, why = False, None
        if s.deleted_at:
            if deletable and s.provider_session_ref:
                try:
                    again = any(self._own_files(s))
                except SA.NotRemovable as e:
                    again, why = True, 'nothing was deleted: %s' % e
        elif not deletable:
            why = ('Archeus cannot delete a %s conversation; archive the session '
                   'instead' % s.harness_id)
        elif not s.provider_session_ref and not S.never_opened(s):
            why = ('Archeus does not know which file holds this conversation; '
                   'archive the session instead')
        out = self._do(S.request_delete, actor, session_id=session_id,
                       expected_version=expected_version, again=again,
                       only_entry=only_entry, unremovable=why)
        if out.pop('already', False) or out.get('only_entry'):
            return out
        begun = False
        try:
            path, sides = self._own_files(s)
            found = sides + ([path] if path else [])        # its file last: it makes a retry
            if found and self.clock() - max(map(SA.newest, found)) < RECENT_S:
                raise SA.NotRemovable('it was written to a moment ago: close its terminal '
                                      'first, then delete')
            for p in found:
                if os.path.isdir(p):
                    begun = True
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                    begun = True
        except Exception as e:
            why = str(e) if isinstance(e, SA.NotRemovable) else \
                'its conversation file could not be removed (in use or not permitted)'
            if begun:
                why = 'the delete stopped part way: some of its files may already be gone (one ' \
                      'is in use or not permitted). Close its terminal, then delete again'
            log.warning('session %s: not deleted', s.id, exc_info=True)
            self._do(S.settle_delete, self.system, session_id=session_id, error=why)
            raise Refused(why if begun else 'nothing was deleted: %s' % why)
        return self._do(S.settle_delete, self.system, session_id=session_id,
                        file='removed' if found else 'already_gone')

    def _row(self, session_id):
        with self.db.read() as r:
            row = rows.get(r, entities.Session, session_id)
        if row is None:
            from ..application.lifecycle import NotFound
            raise NotFound(session_id)
        return row.entity, row.version

    def _own_files(self, s):
        """(the conversation file of *s*, or None when no account home holds it; what is
        kept beside it)."""
        if S.never_opened(s):
            return None, []
        with self.db.read() as r:
            accounts = [x.entity for x in rows.where(r, entities.Account)]
        home = None
        if s.account_id is not None:
            account = next((a for a in accounts if a.id == s.account_id), None)
            if account is None:
                raise SA.NotRemovable('the account of this session is not known')
            home = account.home_ref
        homes = [None] + [a.home_ref for a in accounts if a.harness_id == s.harness_id]
        a, ref = self.adapters[s.harness_id], s.provider_session_ref
        path = a.own_file(ref, home, s.cwd, homes)
        return path, a.own_sides(ref, home, s.cwd) if hasattr(a, 'own_sides') else []

    def _settle_from_disk(self, s):
        """Settle a delete whose result was never written: record the file that is gone;
        never remove one here."""
        try:
            gone = not any(self._own_files(s))
        except Exception:
            log.warning('session %s: its file could not be checked', s.id, exc_info=True)
            gone = False
        return self._do(S.settle_delete, self.system, session_id=s.id, **(
            {'file': 'already_gone'} if gone else
            {'error': 'the delete did not finish; nothing more was removed. Delete again '
                      'to finish it'}))

    def _settle_interrupted(self):
        """A Core that stopped between a delete's intent and its result."""
        with self.db.read() as r:
            pending = [x.entity for x in rows.where(r, entities.Session) if x.entity.deleting_at]
        for s in pending:
            try:
                self._settle_from_disk(s)
            except Exception:        # the next start asks again; the others are settled now
                log.warning('session %s: its delete could not be settled', s.id, exc_info=True)

    def _vanish(self, s, why):
        try:
            self._do(S.vanished, self.system, session_id=s.id, reason=why)
            return True
        except Exception as err:               # already LOST: nothing to record
            log.info('session %s: %s', s.id, err)
            return False

    # ── the launcher (§14.4) ──

    def _launch(self, session_id, artifact_sha=None, what='', asks=None):
        """*asks*: the account's own mode, sent with this start only and not kept."""
        s, home = self._session(session_id)
        if not self._do(S.claim_launch, self.system, session_id=s.id,
                        launch_seq=s.launch_seq)['won']:
            return {'launched': False, 'reason': 'nothing to launch'}
        a = self.adapters[s.harness_id]
        try:
            self._checked_cwd(s.cwd, s.project_id)
            first = None
            if artifact_sha:
                path = delivery_path(s.cwd, s.id, artifact_sha)
                if not os.path.exists(path):
                    _deliver(s.cwd, path, artifacts.get(artifact_sha))
                first = opening(s.id, path, what)
            # new when created, and again while no window ever opened (no ref then);
            # any other launch follows a resume, which is what `last_request` records
            spec = SA.SessionSpec(session_id=s.id, cwd=s.cwd, home=home, model=s.model,
                                  effort=s.effort, permission_mode=s.permission_mode or asks,
                                  resume_ref=s.provider_session_ref
                                  if s.last_request else None, opening=first)
            got = a.launch_argv(spec)
            _proc, err = self.node.open_terminal(got.argv, cwd=s.cwd, env=got.env,
                                                 title='Archeus session %s' % s.id)
        except Exception as e:                  # a launch is reported, never raised past here
            log.exception('session %s: launch failed', s.id)
            # the row and the UI show this text: scrub launcher argv, env and home paths
            got, err = None, scrub_shape(redact('%s: %s' % (type(e).__name__, e)))
        settled = self._do(S.launched, self.system, session_id=s.id, launch_seq=s.launch_seq,
                           # a new ref whose window never opened names no conversation
                           provider_session_ref=got.ref if got and (
                               not err or s.provider_session_ref) else None, error=err or None)
        if err:
            err = settled.get('launch_error') or err
        return {'launched': not err, 'error': err or None, 'launch_seq': s.launch_seq}

    # ── signing in to an account (Q500) ──

    def sign_in(self, account_id):
        """Open the tool's own sign-in, for this account's folder, in a terminal window.
        Program, arguments and folder are chosen here, never by the client; no login file
        is read. Refusals carry no path: they are shown on every screen."""
        from claude_sessions import harnesses
        with self.db.read() as r:
            a = queries.get_account(r, account_id)
        if a['node_id']:
            raise Refused('That account belongs to another computer.')
        if a['auth_kind'] != 'subscription_oauth':
            raise Refused('That account uses a key or a provider, so it has no sign-in.')
        if a['harness_id'] not in SIGN_IN:
            raise Refused('Archeus has no sign-in to open for this tool.')
        tool, name, then = SIGN_IN[a['harness_id']]
        ref = a['home_ref']
        var = harnesses.descriptor(tool)['home_env']
        # an account with no folder of its own gets no variable, as its runs get none: they
        # inherit Core's, except pi's, which are pinned to pi's default folder
        own = os.environ.get(var, '') if tool != 'pi' else ''
        # expanded as the login check and the runs expand it: the user only, no variables
        given = os.path.expanduser(ref) if ref else own if own.strip() else None
        folder = given or harnesses.home_dir(tool)
        if folders.unlookable(folder):
            raise Refused('That account’s folder is on a network or device path, so no '
                          'sign-in is opened for it.')
        if ref and not os.path.isdir(folder):
            raise Refused('That account’s folder is not there.')
        argv = [] if tool in harnesses.disabled() else harnesses.login_argv(tool)
        if not argv:
            raise Refused('%s is not installed on this computer, or it is switched off.' % name)
        env = _bare_env()
        if given:
            env[var] = given
        if sys.platform == 'darwin':
            argv = _on_macos(argv, var, given)
        self._open_window(account_id, argv, env, '%s sign-in' % name,
                          'Archeus is already opening a sign-in window for this account. '
                          'Finish there, or close it, then press again.')
        # pi's check looks for the account's own folder, so without one it cannot succeed
        again = (' Then press “Check login again” on this account.'
                 if a['health'] == 'UNAUTHENTICATED' and (ref or tool != 'pi') else '')
        return {'account_id': account_id,
                'text': 'Opening a terminal window on the computer running Archeus. %s%s'
                        % (then, again)}

    # ── a tool's own updater (fyq1811) ──

    def update_tool(self, tool):
        """Open *tool*'s own updater in a terminal window, for the person to read and
        answer: Core picks program and arguments, and nothing is captured."""
        name, argv, why = updates.updater(tool)
        if why:
            raise Refused(why)
        if sys.platform == 'darwin':
            argv = _on_macos(argv)
        self._open_window(
            'update:' + tool, argv, _bare_env(), '%s update' % name,
            'Archeus is already opening an update window for %s. Finish there, or close it, '
            'then press again.' % name, keep_open=True)
        return {'tool': tool,
                'text': 'Opening a terminal window on the computer running Archeus. Close the '
                        'window when it is done, then press Check for updates.'}

    def offer_updates(self, report):
        """Give each tool whose updater can be run the words to confirm it with."""
        for row in report['tools']:
            tool = row['id']
            if tool not in updates.TOOLS or row['state'] not in updates.RUNNABLE:
                continue
            with self.db.read() as r:
                live = [e.entity for state in LIVE
                        for e in rows.listed(r, entities.Execution, state=state)
                        if e.entity.harness_id == tool]
            said = ('A terminal window opens on the computer running Archeus and runs: %s. '
                    % row['command'])
            if live:        # every live execution is a session, and belongs to a mission
                said += ('%s is still running in %s of %s: they may be interrupted, or keep the '
                         'old version until they are started again. '
                         % (row['name'], _count(len(live), 'session'),
                            _count(len({e.mission_id for e in live}), 'mission')))
            # `OPEN` is a listed session, not a live one: a terminal is never supervised
            if row['state'] == 'no_check':
                said = ('Archeus does not check for newer versions of %s; its own updater says '
                        'whether there is one. %s' % (row['name'], said))
            row['confirm'] = said + ('Sessions you opened in a terminal are not counted: Archeus '
                                     'cannot see whether they still run.')
        return report

    def _open_window(self, key, argv, env, title, again, **kw):
        """One window per *key*: *again* refuses a second press while it is likely open."""
        with self._window_lock:
            window, at = self._windows.get(key, (None, None))
            poll = getattr(window, 'poll', None)
            if at is not None and (_clock() - at < SIGN_IN_AGAIN_S or (poll and poll() is None)):
                raise Refused(again)
            window, err = self.node.open_terminal(
                argv, cwd=os.path.expanduser('~'), env=env, title=title, **kw)
            if err:
                raise Refused('No terminal window could be opened: %s'
                              % scrub_shape(redact(err)))
            self._windows[key] = window, _clock()

    # ── boot ──

    def sweep(self):
        """After a restart: expire unsettled launches (never replay them), and
        look for every OPEN or LOST user session's provider session."""
        expired = self._do(S.expire_launches, self.system)['expired']
        self._settle_interrupted()
        with self.db.read() as r:
            live = [x.entity for x in rows.where(r, entities.Session)
                    if x.entity.mode != 'headless' and x.entity.state in ('OPEN', 'LOST')
                    and not x.entity.deleted_at
                    and x.entity.provider_session_ref]
        moved = []
        for s in live:
            try:
                a = self.adapters.get(s.harness_id)
                if a is None or not a.discover().installed:
                    continue                # a harness we cannot ask is not evidence
                got = a.locate(s.provider_session_ref, self._home(s.account_id), s.cwd)
                if got is None and s.state == 'OPEN' and self._vanish(
                        s, 'the provider session is gone'):
                    moved.append((s.id, 'LOST'))
                elif got is not None and s.state == 'LOST':
                    self._do(S.reappeared, self.system, session_id=s.id,
                             transcript_path=got.transcript_path)
                    moved.append((s.id, 'OPEN'))
            except Exception as err:        # one session that cannot be asked ends nothing
                log.warning('session %s: %s', s.id, err)
        return {'expired': expired, 'moved': moved}


def masked(text, homes):
    """One whole version as it may be compared: line endings made one, and redacted whole, so
    that a redaction sees across lines. Raises _NotShown for what is not shown."""
    if '\0' in text:       # UTF-16 and binaries: no redaction pattern would match
        raise _NotShown('binary')
    # `\r\n` against `\n` would show every line as changed, twice the same on a screen
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    if text.count('\n') > DIFF_INPUT_LINES:
        raise _NotShown('too_large')
    return scrub_shape(scrub_text(redact(text), homes))


def drawn(lines, width):
    """The lines of a unified diff as a screen draws them, and how many were cut."""
    out, cut = [], 0
    for line in lines:
        kind = _KIND[line[0]]
        text = line if kind in ('hunk', 'note') else line[1:]
        cut += len(text) > width
        out.append({'kind': kind, 'text': text[:width]})
    return out, cut


def _shown_path(path, cwd, homes):
    """*path* relative to the session's folder when it is inside it; masked either way. The
    transcript names the path, so it is compared as text: asking the file system would
    contact any machine it names (`\\\\host\\share`), with the user's own logon."""
    here, root = (os.path.normcase(os.path.normpath(p)) for p in (path, cwd))
    if _within(here, [root]):
        path = os.path.relpath(os.path.normpath(path), os.path.normpath(cwd)).replace(os.sep, '/')
    path = _HOME_NAME.sub(r'\1…', path)
    return scrub_shape(scrub_text(redact(path), homes))


def _deliver(cwd, path, data):
    """Write the delivery copy through write_atomic (unique O_EXCL temp, then replace),
    but only when its folder really resolves inside `<cwd>/.archeus`: a link at
    `sessions` must not carry the write elsewhere. `.archeus` itself must resolve inside the
    cwd, and that is checked before workdir() creates anything (it writes a .gitignore)."""
    from claude_sessions import config, store
    ns, here = store.workfile(cwd), os.path.realpath(cwd)
    if os.path.islink(ns):
        raise ValueError('%r is a link' % ns)
    if os.path.commonpath([here, os.path.realpath(ns)]) != here:
        raise ValueError('%r is a link out of %r' % (ns, cwd))
    root = os.path.realpath(store.workdir(cwd))
    folder = os.path.realpath(os.path.dirname(path))
    if os.path.commonpath([root, folder]) != root:
        raise ValueError('delivery folder %r is outside %r' % (folder, root))
    os.makedirs(folder, exist_ok=True)
    if not config.write_atomic(path, data.decode('utf-8')):
        raise OSError('could not write the delivery copy %s' % path)


def _epoch(iso):
    if not iso or 'T' not in iso:          # the service writes ISO 8601 with a T, never a space
        return 0.0
    try:
        t = datetime.fromisoformat(iso.replace('Z', '+00:00'))
    except ValueError:
        return 0.0
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()
