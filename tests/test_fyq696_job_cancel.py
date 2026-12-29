from claude_sessions import gui_api


def test_cancel_of_a_reaped_job_without_procs_still_stops_its_loop(monkeypatch):
    job = gui_api.new_job('probe')
    job['status'] = 'error'
    monkeypatch.setitem(gui_api._JOBS, job['id'], job)
    assert gui_api.job_cancel(job['id']) is False
    assert job['cancel_event'].is_set()
    assert job['cancelled'] is True
    assert job['status'] == 'error'
