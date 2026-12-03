"""fyq613 2390-F7: cancel_running_jobs must not cancel a job that finished after its snapshot.

job_cancel sets status='cancelled' unconditionally; the snapshot in cancel_running_jobs
is taken under the lock but each cancel runs later, so a job can finish in between."""
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq613_2390_')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

from claude_sessions import gui_api  # noqa: E402


def test_job_finishing_after_the_snapshot_keeps_its_done_status(monkeypatch):
    job = gui_api.new_job('fyq613 finishes late')
    with gui_api._JOBS_LOCK:
        gui_api._JOBS[job['id']] = job
    real_cancel = gui_api.job_cancel

    def finish_then_cancel(jid):
        job['status'] = 'done'
        return real_cancel(jid)

    monkeypatch.setattr(gui_api, 'job_cancel', finish_then_cancel)
    try:
        gui_api.cancel_running_jobs()
    finally:
        with gui_api._JOBS_LOCK:
            gui_api._JOBS.pop(job['id'], None)
    assert job['status'] == 'done'
