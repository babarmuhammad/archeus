"""archeus/core/automation/worker.py `Automations._fire_due`: a schedule whose claim raises must not
keep the schedules after it from firing. Each id is its own try: it is held and retried after a
backoff, then quarantined after MAX_ATTEMPTS, and the loop goes on to the next id. The database
and the due list are fakes; no store, no thread."""

from contextlib import contextmanager

from archeus.core.application import automations as A
from archeus.core.automation import worker
from archeus.core.domain import ids


class _Writer:
    def __init__(self, poison):
        self.poison, self.ran = poison, []

    def execute(self, fn, args):
        aid = args['automation_id']
        if aid == self.poison:
            raise RuntimeError('boom for %s' % aid)
        self.ran.append(aid)
        return {'runs': ['run_%s' % aid]}


class _DB:
    def __init__(self, poison):
        self.writer = _Writer(poison)

    @contextmanager
    def read(self):
        yield None


def _due(ids_):
    return [type('Due', (), {'id': i})() for i in ids_]


def _worker(monkeypatch, due, poison, now):
    monkeypatch.setattr(A, 'due', lambda conn, when: _due(due))
    monkeypatch.setattr(A, 'refused_schedules', lambda conn: [])  # fyq1512b: the tick's re-arm read
    db = _DB(poison)
    return worker.Automations(db, actor=None, clock=lambda: now[0]), db.writer


def test_a_schedule_whose_claim_raises_does_not_stop_the_schedules_after_it(monkeypatch):
    poison, good = ids.new_id('automation'), ids.new_id('automation')
    w, writer = _worker(monkeypatch, [poison, good], poison, [0.0])
    assert w._fire_due() is True
    assert writer.ran == [good]
    assert poison in w.schedules_held


def test_a_poisoned_schedule_is_quarantined_after_its_attempts_and_the_good_one_keeps_firing(
        monkeypatch):
    poison, good = ids.new_id('automation'), ids.new_id('automation')
    now = [0.0]
    w, writer = _worker(monkeypatch, [poison, good], poison, now)
    for _ in range(worker.MAX_ATTEMPTS):
        now[0] += 10 ** 6            # past every backoff, so each pass retries the poison
        w._fire_due()
    assert 'quarantined' in w.schedule_faults.get(poison, '')
    assert writer.ran == [good] * worker.MAX_ATTEMPTS
