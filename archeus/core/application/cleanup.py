"""The disk clean-up (P22-43, Q469): first a list of what it would remove, then
removal of exactly that list.

The walk and its rules are `claude_sessions.diskgc`'s; Core never lets it delete.
What this adds: a conversation any Core session or execution record names is
never listed, nothing reached through a link is listed, and each file is checked
again right before it is removed. Preview ids live in memory, not in the
database. Both steps run on a worker thread, outside any transaction, one at a
time. No path leaves this module.

`claude_sessions` is imported inside the functions: it loads the process module
(fyq907)."""

import hashlib
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

from ...harnesses import sessions as SA
from ...infra.db import rows
from ..domain import entities
from ..domain.events import new_event
from ..domain.values import Ref
from .world import Conflict

log = logging.getLogger('archeus.cleanup')

#: under the terminal client's 10 s request timeout
DEADLINE_S = 8
#: how long a list can still be applied, and how many are kept
KEEP_S, KEEP = 900, 8
GROUPS = ('caches', 'conversations')
_STALE = 'this list is unknown or has expired: look again'

_RECORDS = 'the session records of Archeus could not be read'
_REFERENCES = 'a reference file could not be read'
_SETTINGS = 'its settings file could not be read'
_FOLDER = 'its folder could not be read'
_UNUSABLE = 'its clean-up setting is not a number of days Archeus can use'


def roots(conn):
    """[(label, folder)]: every Claude Code account on this computer that Archeus
    knows, then the default login when there is something at its place. One per real
    folder; one that is not a folder stays, to be said."""
    from claude_sessions import config
    default = config.resolve_config_dir(None)
    found = [(a.label, a.home_ref or default) for a in
             (x.entity for x in rows.where(conn, entities.Account))
             if a.harness_id == 'claude_code' and a.node_id is None]
    if os.path.lexists(os.path.expanduser(default or '')):
        found.append(('default', default))
    out, seen = [], set()
    for label, path in found:
        path = os.path.expanduser(path or '')
        real = os.path.normcase(os.path.realpath(path))
        if os.path.isabs(path) and real not in seen:
            seen.add(real)
            out.append((label, path))
    return out


def _recorded(db):
    """The conversations any session or execution record names, casefolded:
    archived, deleted, a mission's or a person's own, running or not."""
    found = set()
    with db.read() as r:
        for s in (x.entity for x in rows.where(r, entities.Session)):
            if s.provider_session_ref:
                found.add(s.provider_session_ref)
            if s.transcript_path:
                found.add(os.path.splitext(os.path.basename(s.transcript_path))[0])
        for e in (x.entity for x in rows.where(r, entities.Execution)):
            ref = (e.adapter_state or {}).get('session')
            if ref:
                found.add(str(ref))
    return {x.casefold() for x in found}


def _entries(path):
    try:
        with os.scandir(path) as found:
            return list(found)
    except FileNotFoundError:
        return []


def _live(folder, cutoff):
    """The ids whose conversation under `projects/*/` (or `*/archived/`) was written
    since *cutoff*: their snapshots are still in use. Links are followed, since reading
    harms nothing. OSError: it cannot be told."""
    from claude_sessions import store
    found = set()
    for project in _entries(store.projects_root(folder)):
        if not project.is_dir():
            continue
        for e in _entries(project.path) + (
                _entries(os.path.join(project.path, 'archived'))
                if os.path.isdir(os.path.join(project.path, 'archived')) else []):
            if e.name.endswith('.jsonl'):
                try:
                    written = e.stat().st_mtime
                except FileNotFoundError:
                    continue
                if written >= cutoff:
                    found.add(e.name[:-len('.jsonl')].casefold())
    return found


def _references(db, folders):
    """(casefolded ids never to touch, {folder: why it is skipped whole})."""
    from claude_sessions import diskgc
    try:
        ids = _recorded(db)
    except Exception:
        log.exception('disk clean-up: the session records could not be read')
        return set(), {d: _RECORDS for _label, d in folders}
    skipped = {}
    # one account's reference protects the file in every account: folders can be shared
    for _label, d in folders:
        if not os.path.isdir(d):
            skipped[d] = _FOLDER
            continue
        days, _from_settings, why = _policy(d)
        try:
            ids |= {x.casefold() for x in diskgc._referenced_sessions(d)}
            # with no usable limit, every conversation of it counts as lately written
            ids |= _live(d, 0 if why else time.time() - days * 86400)
        except diskgc._Unreadable:
            skipped[d] = _REFERENCES
        except OSError:
            skipped[d] = _FOLDER
    return ids, skipped


def _policy(folder):
    """(days, from the person's settings, why the account is skipped). A limit that
    is set but not used as written skips it: the default, or another number, could be
    shorter than what the person chose."""
    from claude_sessions import diskgc, hooks
    settings = hooks._load(folder)
    if hooks._unreadable(folder):
        return diskgc.DEFAULT_DAYS, False, _SETTINGS
    if 'cleanupPeriodDays' not in settings:
        return diskgc.DEFAULT_DAYS, False, None
    value, days = settings['cleanupPeriodDays'], diskgc.policy_days(folder)
    if isinstance(value, bool) or value not in (days, str(days)):
        return diskgc.DEFAULT_DAYS, False, _UNUSABLE
    return days, True, None


def _linked(folder):
    """The stores that are a link or junction: nothing behind them is listed."""
    from claude_sessions import diskgc
    real = os.path.realpath(folder)
    return [n for n in diskgc.PRUNABLE + ('projects',)
            if os.path.lexists(os.path.join(folder, n))
            and os.path.normcase(os.path.realpath(os.path.join(folder, n)))
            != os.path.normcase(os.path.join(real, n))]


def _keys(parts):
    """The session ids a file could belong to: `<store>/<id>/...` or `<id>.ext`."""
    name = parts[-1] if parts[0] == 'projects' else parts[1]
    return {name.casefold(), os.path.splitext(name)[0].casefold()}


def _project(path):
    """The last folder name of the conversation's directory: never the whole path,
    and not the encoded folder name, which spells it."""
    from claude_sessions import transcripts
    try:
        for obj in transcripts.iter_json(path, prefilter='"cwd"'):
            cwd = obj.get('cwd') if isinstance(obj, dict) else None
            if isinstance(cwd, str) and cwd:
                if os.path.normcase(os.path.normpath(cwd)) == os.path.normcase(
                        os.path.expanduser('~')):
                    return '(home folder)'
                name = re.split(r'[\\/]+', cwd.rstrip('\\/'))[-1]
                return ''.join(c for c in name if c.isprintable()).strip(':')[:80] or '(unknown)'
    except (OSError, ValueError):
        pass
    return '(unknown)'


def _scan(db):
    from claude_sessions import diskgc
    with db.read() as r:
        folders = roots(r)
    ids, skipped = _references(db, folders)
    accounts, listed = [], []
    for label, d in folders:
        days, from_settings, why = _policy(d)
        why = _FOLDER if not os.path.isdir(d) else why or skipped.get(d)
        account = {'label': label, 'folder': d, 'days': days, 'from_settings': from_settings,
                   'skipped': why, 'linked': [] if why else _linked(d), 'items': []}
        accounts.append(account)
        if why:
            continue
        found = []
        try:
            diskgc._sweep(d, time.time() - days * 86400, ids, False, found)
        except OSError:
            account['skipped'] = _FOLDER
            continue
        for store, path, _st in found:
            parts = tuple(os.path.relpath(path, d).split(os.sep))
            if _keys(parts) & ids:
                continue
            try:
                # a plain file of this folder, reached through no link below it
                if SA._own_file(d, *parts) is None:
                    continue
                st = os.lstat(path)
            except (SA.NotRemovable, OSError):
                continue
            item = {'store': store, 'parts': parts, 'size': st.st_size, 'mtime': st.st_mtime_ns,
                    'group': 'conversations' if store == 'projects' else 'caches'}
            if store == 'projects':
                item['project'] = _project(path)
                item['date'] = datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime('%Y-%m-%d')
            account['items'].append(item)
            listed.append((os.path.join(d, *parts), st.st_size, st.st_mtime_ns))
    digest = hashlib.sha256()
    for row in sorted(listed):
        digest.update(repr(row).encode('utf-8', 'surrogatepass'))
    return {'id': digest.hexdigest(), 'accounts': accounts}


def _total(items):
    return {'files': len(items), 'bytes': sum(i['size'] for i in items)}


def _view(preview):
    accounts, everything = [], []
    for a in preview['accounts']:
        stores = {}
        for i in a['items']:
            everything.append(i)
            if i['group'] == 'caches':
                stores.setdefault(i['store'], []).append(i)
        accounts.append({
            'account': a['label'], 'days': a['days'],
            'days_from': 'settings' if a['from_settings'] else 'default', 'skipped': a['skipped'],
            'linked': a['linked'],
            'caches': [dict(_total(v), store=k) for k, v in sorted(stores.items())],
            'conversations': sorted(({'project': i['project'], 'date': i['date'], 'bytes': i['size']}
                                     for i in a['items'] if i['group'] == 'conversations'),
                                    key=lambda c: (c['date'], c['project']))})
    return {**{g: _total([i for i in everything if i['group'] == g]) for g in GROUPS},
            'state': 'ready', 'preview_id': preview['id'], 'accounts': accounts}


def _not_yet(state):
    return {'state': state, 'preview_id': None, 'accounts': [], 'removal': None,
            'caches': {'files': 0, 'bytes': 0}, 'conversations': {'files': 0, 'bytes': 0}}


class Cleaner:
    """One Core's previews and the one worker that looks or removes."""

    def __init__(self, db):
        self.db = db
        self.clock = time.monotonic
        self._lock = threading.Lock()
        self._worker, self._job = None, None    # _job: None (looking) or the id being removed
        self._previews = {}                     # id -> {'preview', 'until', 'groups', 'result'}
        self._unseen = None                     # a finished look nobody has been given yet
        self._untold = None                     # a removal's outcome nobody has been given

    def _busy(self):
        return self._worker is not None and self._worker.is_alive()

    def _start(self, job, target, *args):
        self._job = job
        self._worker = threading.Thread(target=target, args=args, name='archeus-cleanup',
                                        daemon=True)
        self._worker.start()

    def _expire(self):
        now = self.clock()
        removing = self._job if self._busy() else None      # its list stays until it ends
        for k in [k for k, e in self._previews.items() if e['until'] <= now and k != removing]:
            del self._previews[k]
        while len(self._previews) > KEEP:
            del self._previews[next(k for k in self._previews if k != removing)]

    # ── look ──

    def preview(self):
        with self._lock:
            self._expire()
            if self._busy():
                if self._job is not None:
                    return _not_yet('removing')
                out = self._out
            elif self._unseen is not None and self._unseen in self._previews:
                out, self._unseen = {'id': self._unseen}, None
            else:
                out = self._out = {}
                self._start(None, self._look, out)
            worker = self._worker
        if worker is not None:
            worker.join(DEADLINE_S)
        with self._lock:
            if 'id' not in out:
                if 'failed' in out:
                    raise Conflict('the look could not be finished: the Core log says why')
                return _not_yet('running')
            if self._unseen == out['id']:
                self._unseen = None
            entry = self._previews.get(out['id'])
            if entry is None:
                raise Conflict(_STALE)
            told, self._untold = self._untold, None
            return dict(_view(entry['preview']), removal=told)

    def _look(self, out):
        try:
            preview = _scan(self.db)
        except Exception:
            log.exception('disk clean-up: the look failed')
            out['failed'] = True
            return
        with self._lock:
            self._previews.pop(preview['id'], None)     # newest last, and not yet applied
            self._previews[preview['id']] = {'preview': preview, 'until': self.clock() + KEEP_S,
                                             'groups': None, 'result': None}
            self._unseen = out['id'] = preview['id']
            self._expire()

    # ── remove ──

    def remove(self, actor, preview_id, groups):
        groups = sorted(set(groups))
        if not groups or not set(groups) <= set(GROUPS):
            raise ValueError('groups names caches, conversations or both')
        with self._lock:
            self._expire()
            entry = self._previews.get(preview_id)
            if entry is None:
                raise Conflict(_STALE)
            if entry['groups'] not in (None, groups):
                raise Conflict('this list was already used: look again')
            if entry['result'] is None and not (self._busy() and self._job == preview_id):
                if self._busy():
                    raise Conflict('Archeus is still looking or removing: try again in a moment')
                if entry['groups'] is not None:     # it started and ended without a result
                    raise Conflict('the removal did not finish: look again')
                entry['groups'], self._unseen = groups, None
                self._start(preview_id, self._apply, actor, entry, groups)
            worker = self._worker
        if entry['result'] is None:
            worker.join(DEADLINE_S)
        if entry['result'] is not None:
            with self._lock:
                if self._untold is entry['result']:
                    self._untold = None
            return entry['result']
        if not worker.is_alive():
            raise Conflict('the removal did not finish: look again')
        return {'state': 'running', 'removed': 0, 'bytes': 0, 'kept': 0, 'failed': 0,
                'stopped': False, 'skipped': []}

    def _apply(self, actor, entry, groups):
        try:
            result = self._remove(actor, entry['preview'], groups)
            with self._lock:
                entry['result'] = self._untold = result
        except Exception:
            log.exception('disk clean-up: the removal failed')
        finally:
            entry['until'] = self.clock() + KEEP_S

    def _remove(self, actor, preview, groups):
        done = {'removed': 0, 'bytes': 0, 'kept': 0, 'failed': 0}
        skipped, stopped = [], False        # a list: two accounts may carry one label
        try:
            self._take(preview, groups, done, skipped)
        except Exception:
            log.exception('disk clean-up: the removal stopped before the end')
            stopped = True
        try:
            self.db.writer.execute(_record, {'actor': actor, 'payload': {
                'files': done['removed'], 'bytes': done['bytes'], 'kept': done['kept'],
                'failed': done['failed'], 'skipped_accounts': len(skipped), 'groups': groups,
                'stopped': stopped}})
        except Exception:       # the files are gone: the person is still told what happened
            log.exception('disk clean-up: the event was not recorded')
        return {**done, 'state': 'done', 'stopped': stopped, 'skipped': skipped}

    def _take(self, preview, groups, done, skipped):
        """Remove the shown files, counting into *done* as it goes."""
        from claude_sessions import diskgc
        with self.db.read() as r:
            folders = roots(r)
        known = {d for _label, d in folders}
        read_at = None
        for a in preview['accounts']:
            d = a['folder']
            items = [i for i in a['items'] if i['group'] in groups]
            if not items:
                continue
            if d in known and os.path.isdir(d):
                days, _from_settings, why = _policy(d)
            else:
                why = _FOLDER
            if why:
                skipped.append({'account': a['label'], 'why': why})
                continue
            cutoff = time.time() - days * 86400
            for i in items:
                # a conversation cannot be brought back: what refers to it is read again
                # right before each one. ponytail: caches reuse a reading for a second
                if i['group'] == 'conversations' or read_at is None \
                        or time.monotonic() - read_at > 1:
                    ids, unreadable = _references(self.db, folders)
                    read_at = time.monotonic()
                if d in unreadable:
                    skipped.append({'account': a['label'], 'why': unreadable[d]})
                    break
                try:
                    path = None if _keys(i['parts']) & ids else SA._own_file(d, *i['parts'])
                    st = None if path is None else os.lstat(path)
                except (SA.NotRemovable, OSError):
                    st = None
                if st is None or (st.st_size, st.st_mtime_ns) != (i['size'], i['mtime']) \
                        or st.st_mtime >= cutoff:
                    done['kept'] += 1
                elif diskgc._remove(path, d):
                    done['removed'] += 1
                    done['bytes'] += st.st_size
                else:
                    done['failed'] += 1


def _record(tx, *, actor, payload):
    tx.append(new_event('disk.cleaned', Ref('principal', actor.id), actor, payload=payload))
