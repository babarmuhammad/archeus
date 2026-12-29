import time

from claude_sessions import gui_api, notify


def test_cancel_of_a_reaped_job_with_a_live_proc_sets_the_cancel_event(monkeypatch):
    job = gui_api.new_job('probe')
    job['status'] = 'error'
    job['procs'].append(object())
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    monkeypatch.setattr(gui_api._proc, 'kill_tree', lambda p: None)
    assert gui_api.job_cancel(job['id']) is False
    assert job['cancel_event'].is_set()
    assert job['cancelled'] is True
    assert job['status'] == 'error'


def test_cancel_of_a_finished_job_without_procs_leaves_the_event_alone(monkeypatch):
    job = gui_api.new_job('probe')
    job['status'] = 'done'
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    assert gui_api.job_cancel(job['id']) is False
    assert not job['cancel_event'].is_set()
    assert job['cancelled'] is False


def test_thread_cancel_does_not_overwrite_a_reaped_error_status(monkeypatch):
    monkeypatch.setattr(notify, 'job_finished', lambda *a, **k: None)

    def body():
        gui_api._JOBCTX.job['status'] = 'error'
        gui_api._JOBCTX.job['error'] = 'abandoned after 1h'
        raise gui_api.JobCancelled()

    jid = gui_api.start_job('probe', body)
    deadline = time.time() + 5
    while time.time() < deadline and not gui_api._JOBS[jid]['ended']:
        time.sleep(0.01)
    job = gui_api._JOBS[jid]
    assert job['status'] == 'error'
    assert job['error'] == 'abandoned after 1h'
