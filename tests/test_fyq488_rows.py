import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class _World:
    """A worker's world: one pass that stays in progress until the test releases it."""

    def __init__(self):
        self.in_pass, self.release, self.finished = threading.Event(), threading.Event(), threading.Event()

    def sweep(self):
        return []

    def pass_once(self):
        self.in_pass.set()
        self.release.wait(5)
        self.finished.set()
        return {'changed': False}

    def pending(self):
        return 0


class _Writer:
    commit_count = 0

    def wake(self):
        pass

    def wait_commit(self, seen, timeout, until=None):
        end = time.monotonic() + timeout
        while time.monotonic() < end and not (until and until()):
            time.sleep(0.01)


class _Db:
    def __init__(self, world):
        self.writer = _Writer()
        self.world = world
        self.finished_at_close = None

    def close(self, *, drain=True):
        self.finished_at_close = self.world.finished.is_set()


def test_core_stop_closes_the_database_only_after_a_planning_pass_ends():
    from archeus.core import runtime
    world = _World()
    db = _Db(world)
    plan = runtime.WorldLoop(world, db, poll_s=0.01, name='archeus-plan')
    core = runtime.Core.__new__(runtime.Core)
    for name in ('api', 'server', 'metrics', 'automation', 'policy', 'verify', 'intent',
                 'knowledge', 'world', 'exec', 'loop', 'pv20', 'lock', '_log_handler'):
        setattr(core, name, None)
    core.plan, core.db = plan, db
    core._done = threading.Event()
    plan.start()
    assert world.in_pass.wait(5)
    release = threading.Timer(0.3, world.release.set)
    release.start()
    try:
        core.stop()
    finally:
        world.release.set()
        release.cancel()
        plan.join(5)
    assert db.finished_at_close is True
