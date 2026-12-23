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


def roots(conn):
    """[(label, folder)]: every Claude Code account on this computer that Archeus
    knows, then the default login. One per real folder."""
    from claude_sessions import config
    default = config.resolve_config_dir(None)
    found = [(a.label, a.home_ref or default) for a in
             (x.entity for x in rows.where(conn, entities.Account))
             if a.harness_id == 'claude_code' and a.node_id is None]
    found.append(('default', default))
    out, seen = [], set()
    for label, path in found:
        path = os.path.expanduser(path or '')
        real = os.path.normcase(os.path.realpath(path))
        if os.path.isabs(path) and os.path.isdir(path) and real not in seen:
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
        try:
            ids |= {x.casefold() for x in diskgc._referenced_sessions(d)}
        except diskgc._Unreadable:
            skipped[d] = _REFERENCES
    return ids, skipped


def _policy(folder):
    """(days, from the person's settings) or None when the settings cannot be read:
    the default could be shorter than what they chose."""
    from claude_sessions import diskgc, hooks
    got = diskgc.policy(folder)
    return None if hooks._unreadable(folder) else got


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
        policy = _policy(d)
        why = skipped.get(d) or (None if policy else _SETTINGS)
        days, from_settings = policy or (diskgc.DEFAULT_DAYS, False)
        account = {'label': label, 'folder': d, 'days': days, 'from_settings': from_settings,
                   'skipped': why, 'items': []}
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
            'caches': [dict(_total(v), store=k) for k, v in sorted(stores.items())],
            'conversations': sorted(({'project': i['project'], 'date': i['date'], 'bytes': i['size']}
                                     for i in a['items'] if i['group'] == 'conversations'),
                                    key=lambda c: (c['date'], c['project']))})
    return dict({g: _total([i for i in everything if i['group'] == g]) for g in GROUPS},
                state='ready', preview_id=preview['id'], accounts=accounts)


_RUNNING = {'state': 'running', 'preview_id': None, 'accounts': [],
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

    def _busy(self):
        return self._worker is not None and self._worker.is_alive()

    def _start(self, job, target, *args):
        self._job = job
        self._worker = threading.Thread(target=target, args=args, name='archeus-cleanup',
                                        daemon=True)
        self._worker.start()

    def _expire(self):
        now = self.clock()
        for k in [k for k, e in self._previews.items() if e['until'] <= now]:
            del self._previews[k]
        while len(self._previews) > KEEP:
            del self._previews[next(iter(self._previews))]

    # ── look ──

    def preview(self):
        with self._lock:
            self._expire()
            if self._busy():
                if self._job is not None:
                    return _RUNNING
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
                return _RUNNING
            if self._unseen == out['id']:
                self._unseen = None
            entry = self._previews.get(out['id'])
            if entry is None:
                raise Conflict(_STALE)
            return _view(entry['preview'])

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
                entry['groups'] = groups
                self._start(preview_id, self._apply, actor, entry, groups)
            worker = self._worker
        if entry['result'] is None:
            worker.join(DEADLINE_S)
        if entry['result'] is not None:
            return entry['result']
        if not worker.is_alive():
            raise Conflict('the removal did not finish: look again')
        return {'state': 'running', 'removed': 0, 'bytes': 0, 'kept': 0, 'failed': 0,
                'skipped': []}

    def _apply(self, actor, entry, groups):
        try:
            entry['result'] = self._remove(actor, entry['preview'], groups)
        except Exception:
            log.exception('disk clean-up: the removal failed')

    def _remove(self, actor, preview, groups):
        from claude_sessions import diskgc
        done = {'removed': 0, 'bytes': 0, 'kept': 0, 'failed': 0}
        skipped = {}
        with self.db.read() as r:
            folders = roots(r)
        known = {d for _label, d in folders}
        read_at = None
        for a in preview['accounts']:
            d = a['folder']
            items = [i for i in a['items'] if i['group'] in groups]
            if not items:
                continue
            policy = _policy(d) if d in known else None
            if policy is None:
                skipped[a['label']] = _SETTINGS if d in known else _FOLDER
                continue
            cutoff = time.time() - policy[0] * 86400
            for i in items:
                # ponytail: references are read again once a second, not once a file
                if read_at is None or time.monotonic() - read_at > 1:
                    ids, unreadable = _references(self.db, folders)
                    read_at = time.monotonic()
                if d in unreadable:
                    skipped[a['label']] = unreadable[d]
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
        try:
            self.db.writer.execute(_record, {'actor': actor, 'payload': {
                'files': done['removed'], 'bytes': done['bytes'], 'kept': done['kept'],
                'failed': done['failed'], 'skipped_accounts': len(skipped), 'groups': groups}})
        except Exception:       # the files are gone: the person is still told what happened
            log.exception('disk clean-up: the event was not recorded')
        return dict(done, state='done',
                    skipped=[{'account': k, 'why': v} for k, v in skipped.items()])


def _record(tx, *, actor, payload):
    tx.append(new_event('disk.cleaned', Ref('principal', actor.id), actor, payload=payload))
