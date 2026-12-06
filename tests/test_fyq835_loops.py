"""fyq835: loop registry writes that did not land must not report success, and
an expiry that cannot be read must stop the run instead of letting it go on."""

from claude_sessions import loops


def test_forget_reports_failure_when_the_registry_write_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'x'}])
    monkeypatch.setattr(loops, '_save', lambda rows, cfgdir=None: False)
    assert loops.forget('x', str(tmp_path)) is False


def test_renew_reports_failure_when_the_registry_write_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [{'id': 'x', 'expires': 1.0}])
    monkeypatch.setattr(loops, '_save', lambda rows, cfgdir=None: False)
    ok, _msg = loops.renew('x', str(tmp_path), ttl=30 * 86400)
    assert ok is False


def test_run_once_refuses_an_unreadable_expiry(monkeypatch, tmp_path):
    row = {'id': 'x', 'kind': 'schedule', 'perm': 'auto', 'expires': 'soon'}
    unscheduled, ran = [], []
    monkeypatch.setattr(loops, '_load', lambda cfgdir=None: [row])
    monkeypatch.setattr(loops, '_save', lambda rows, cfgdir=None: True)
    monkeypatch.setattr(loops, 'unschedule', lambda loop_id: unscheduled.append(loop_id))
    monkeypatch.setattr(loops, '_run_claude', lambda r: ran.append(r) or ('', '', 0))
    assert loops.run_once('x', str(tmp_path)) == 0
    assert ran == [], 'a loop with an unreadable expiry ran'
    assert unscheduled == ['x']
