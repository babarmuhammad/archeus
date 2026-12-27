"""The world worker (p4-design-gate §6.1): HEAD check → decide → inspect or
re-evaluate → drift → commit. No task, execution, harness or model.

One pass plans from ONE read snapshot plus a cheap HEAD read per repository
(`plan`), then does each item through writer commands. `pending()` runs the
same `plan`, so the answer to "is there world work?" is exactly the work the
next pass would do — never a guess, and never stale by a poll interval — and
a caller that finds some wakes the worker (§14 A1).

Invariants kept here, and re-checked by the commands:
- an inspection result is committed only if HEAD did not move during the walk;
- an assessment is committed only against the constraint set it evaluated;
- a revision with a COMPLETED inspection by this extractor is never walked
  again — a constraint change re-evaluates the stored payload instead;
- a revision that failed MAX_ATTEMPTS counted times waits for HEAD to move.
"""

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor

from ...infra import folders
from ...infra.artifacts import store as artifacts
from ...infra.db import rows
from ...infra.eventlog import retention
from ..application import errors, world
from ..domain import entities, instants
from ..redact import redact
from . import drift, inspection

log = logging.getLogger('archeus.core')

WORLD_POLL_S = 10.0          # D6: the runtime polls the world at this interval
BACKOFF_S = 60.0
BACKOFF_MAX_S = 3600.0
UNCOUNTED_PAUSE_S = WORLD_POLL_S      # one poll interval, owner Q161
RETAIN_EVERY_S = 86400.0
NETWORK_POLL_S = 60.0       # a network repository that answers: each look is a process


def _away(path):
    """Whether *path* is on a network folder; nothing off this computer is looked at."""
    return bool(folders.unlookable(os.path.normpath(path)))


def _head(path):
    try:
        return inspection.look('head', path), None
    except inspection.Unreadable as e:
        return None, e.reason


def backoff(attempts):
    """Seconds to wait after the *attempts*-th counted failure."""
    # the exponent is capped: a float overflows past 2**1023, and the cap is reached long before
    return 0.0 if attempts == 0 else min(BACKOFF_S * 2 ** min(attempts - 1, 32), BACKOFF_MAX_S)


def _epoch(stamp):
    at = instants.instant(stamp)
    return None if at is None else at.timestamp()


class World:
    def __init__(self, db, *, actor, clock=time.time):
        self.db, self.actor, self.clock = db, actor, clock
        self.on_wake = None          # set by the thread that runs the passes
        self.stopping = lambda: False
        self.pruned_at = None
        self.unread_retry = {}       # inspection id -> (attempts, next try); in memory, so a restart reads again
        # network repository id -> (its HEAD answer, times silent in a row, next look)
        self.away = {}

    # ── planning ──

    def _due(self, failed):
        f = failed.entity
        if f.attempts >= world.MAX_ATTEMPTS:
            return False
        at = _epoch(f.failed_at)
        if at is None:
            return True
        if (f.failure or '').split(':', 1)[0] in world.UNCOUNTED:
            return self.clock() >= at + UNCOUNTED_PAUSE_S
        return self.clock() >= at + backoff(f.attempts)

    def _heads(self, look=True):
        """HEAD of each repository, read with git outside any snapshot (a subprocess
        must not hold the read transaction open). A repository added after this
        read waits for the next pass.

        One on a network folder is asked from a process with a limit, all of them at
        once. One that did not answer is left out until its pause ends; *look* False
        never asks, and answers with what was last seen."""
        with self.db.read() as conn:
            repos = [r.entity for r in rows.repositories(conn)]
        heads, ask = {}, []
        # one no longer listed forgets its pause: added again, it is looked at at once
        if look:                        # on the worker's own thread: `pending` changes nothing
            for gone in set(self.away) - {r.id for r in repos}:
                del self.away[gone]
        for repo in repos:
            if not _away(repo.path):
                heads[repo.id] = _head(repo.path)
                continue
            seen, silent, until = self.away.get(repo.id, (None, 0, 0.0))
            if self.clock() < until:
                if not silent:
                    heads[repo.id] = seen
            elif look:
                ask.append(repo)
            elif seen:
                heads[repo.id] = seen
        if ask:
            with ThreadPoolExecutor(8) as pool:
                for repo, got in zip(ask, pool.map(lambda r: _head(r.path), ask)):
                    silent = got[1] == inspection.SILENT
                    silent = self.away.get(repo.id, (None, 0, 0.0))[1] + 1 if silent else 0
                    pause = backoff(silent) if silent else NETWORK_POLL_S
                    self.away[repo.id] = (got, silent, self.clock() + pause)
                    heads[repo.id] = got
        return heads

    def plan(self, conn, heads):
        """[(action, repository row, detail)] — the work due now. `heads` is
        `_heads()`, read before `conn`'s snapshot was opened."""
        work, sets = [], {}
        for r in rows.repositories(conn):
            repo = r.entity
            if repo.id not in heads:
                continue
            if repo.project_id not in sets:
                cs = world.constraints(conn, repo.project_id)
                sets[repo.project_id] = drift.token(cs)
            head, why = heads[repo.id]
            if head is not None:
                # a current assessment stays current across an extractor
                # upgrade: the architecture machine has no edge for it (D5),
                # so the new extractor walks at the next HEAD move or
                # constraint change, never re-evaluating an old observation
                if (repo.architecture_state in ('CONSISTENT', 'DRIFTED')
                        and repo.last_revision == head
                        and repo.evaluated_against == sets[repo.project_id]):
                    continue
                done = world.completed_inspection(conn, repo.id, head)
                if done is not None:
                    if (repo.architecture_state == 'UNREADABLE'
                            and repo.last_inspection_id == done.entity.id
                            and repo.evaluated_against == sets[repo.project_id]):
                        continue          # capped (Q368): waits for HEAD or a constraint change (Q403)
                    if (repo.architecture_state in ('UNKNOWN', 'STALE')
                            or repo.last_inspection_id != done.entity.id
                            or repo.evaluated_against != sets[repo.project_id]):
                        work.append(('assess', r, {'inspection': done}))
                    continue
            tries = [x for x in rows.where(conn, entities.RepositoryInspection,
                                           repository_id=repo.id,
                                           extractor_version=inspection.EXTRACTOR_VERSION)
                     if x.entity.revision == head and x.entity.state != 'COMPLETED']
            last = tries[-1] if tries else None
            if last is not None and (last.entity.state != 'FAILED' or not self._due(last)):
                continue
            work.append(('inspect' if head else 'unreadable', r,
                         {'head': head, 'why': why, 'retry_of': last and last.entity.id}))
        return work

    def pending(self):
        """How much world work is due now; wakes the worker when there is any."""
        heads = self._heads(look=False)     # a status request never waits for a server
        with self.db.read() as conn:
            n = len(self.plan(conn, heads))
        if n and self.on_wake is not None:
            self.on_wake()
        return n

    # ── doing ──

    def _run(self, command, **kw):
        return self.db.writer.execute(command, dict(kw, actor=self.actor))

    def retain(self):
        """The event log is pruned when Core starts, then once a day (T-2179)."""
        now = self.clock()
        if self.pruned_at is None or now - self.pruned_at >= RETAIN_EVERY_S:
            self.pruned_at = now
            try:
                self.db.writer.execute(retention.prune, {})
            except Exception as err:            # housekeeping never ends the pass loop
                log.warning('the event-log prune did not complete: %s', err)

    def sweep(self):
        self.retain()
        return self._run(world.sweep_inspections)['failed']

    def pass_once(self):
        self.retain()
        heads = self._heads()
        with self.db.read() as conn:
            work = self.plan(conn, heads)
        # a network repository's inspection may take its whole limit: the others first
        work.sort(key=lambda w: w[0] == 'inspect' and _away(w[1].entity.path))
        progressed = False
        for action, r, detail in work:
            if self.stopping():
                break
            if getattr(self, '_' + action)(r.entity, **detail) is not False:
                progressed = True
        return {'changed': progressed, 'done': len(work)}

    def _unreadable(self, repo, head, why, retry_of):
        b = self._run(world.begin_inspection, repository_id=repo.id, revision=None,
                      retry_of=retry_of)
        self._run(world.fail_inspection, inspection_id=b['inspection_id'], failure=why)

    def _failed(self, repo, iid, why):
        if why == inspection.SILENT:        # its HEAD is asked again after a pause
            self.away[repo.id] = (None, 1, self.clock() + backoff(1))
        self._run(world.fail_inspection, inspection_id=iid, failure=why)

    def _inspect(self, repo, head, why, retry_of):
        b = self._run(world.begin_inspection, repository_id=repo.id, revision=head,
                      retry_of=retry_of)
        iid = b['inspection_id']
        try:
            obs, payload = inspection.look('inspect', repo.path)
        except inspection.Unreadable as e:
            self._failed(repo, iid, e.reason)
            return
        except Exception as e:           # an extractor bug fails this inspection, not Core
            log.exception('inspection of %s failed', repo.path)
            self._run(world.fail_inspection, inspection_id=iid,
                      failure=redact('error: %s: %s' % (type(e).__name__, e)))
            return
        try:
            after = inspection.look('head', repo.path)
        except inspection.Unreadable as e:
            if e.reason == inspection.SILENT:
                self._failed(repo, iid, e.reason)
                return
            after = None
        if after != head:
            # the walk read files of more than one revision: nothing is kept
            self.away.pop(repo.id, None)    # the HEAD kept there is the old one
            self._run(world.fail_inspection, inspection_id=iid, failure='revision_moved_during')
            return
        data = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
        sha = artifacts.put(data)
        previous = self._previous(repo.id, head)
        change, models = None, []
        if previous is not None:
            try:
                before = json.loads(artifacts.get(previous.payload_sha256))
            except (OSError, ValueError) as e:
                # a missing or corrupt baseline blob must not strand this inspection
                # RUNNING (and every later one behind it): this pass has no diff
                log.warning('baseline of %s unreadable, no diff this pass: %s', repo.path, e)
                before = None
            if before is not None:
                change = inspection.diff(before, payload, previous.to_dict(), obs)
                models = inspection.models_added(before, payload)
        self._run(world.complete_inspection, inspection_id=iid, observation=obs,
                  payload_sha256=sha, payload_size=len(data), diff_from_previous=change,
                  models_added=models)
        self._assess(repo, iid, payload)

    def _assess(self, repo, inspection=None, payload=None):
        iid = inspection if isinstance(inspection, str) else inspection.entity.id
        if payload is None:
            held = self.unread_retry.get(iid)
            if held is not None and self.clock() < held[1]:
                return False
            try:
                payload = json.loads(artifacts.get(inspection.entity.payload_sha256))
            except OSError as e:
                # a transient read error is no assessment and no count (Q403); a persistent one
                # waits on the backoff schedule (Q413), so the next polls do not read it again
                attempts = (held[0] if held else 0) + 1
                self.unread_retry[iid] = (attempts, self.clock() + backoff(attempts))
                log.warning('payload of %s not readable now, not assessed: %s', repo.path, e)
                return False
            except ValueError as e:
                # a corrupt payload is no assessment this pass; the count goes on the
                # repository, and the cap makes it UNREADABLE (Q368)
                self.unread_retry.pop(iid, None)
                log.warning('payload of %s unreadable, not assessed: %s', repo.path, e)
                self._run(world.record_unreadable, repository_id=repo.id, inspection_id=iid)
                return False
            self.unread_retry.pop(iid, None)
        with self.db.read() as conn:
            cs = world.constraints(conn, repo.project_id)
        findings = drift.evaluate(payload, cs)
        try:
            self._run(world.record_assessment, repository_id=repo.id, inspection_id=iid,
                      findings=findings, evaluated_against=drift.token(cs))
        except errors.LOST_RACE as e:
            # a constraint was declared (or the row moved) after we read: the
            # next pass sees the new set and evaluates again
            log.info('world lost a race on %s: %s', repo.id, e)

    def _previous(self, repository_id, head):
        with self.db.read() as conn:
            done = [x.entity for x in rows.where(conn, entities.RepositoryInspection,
                                                 repository_id=repository_id, state='COMPLETED')
                    if x.entity.revision != head]
        return done[-1] if done else None
