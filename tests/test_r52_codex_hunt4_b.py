"""R52 codex hunt 4, probes for claude_sessions/hooks.py add_hook (concurrent
read-modify-write of settings.json) and claude_sessions/ui.py progress runners
(cancel kills only the direct child and never reaps or joins).

Fakes only: tmp_path for settings.json, a fake Popen object, no real child.
"""

import io
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import hooks, memory, proc as _proc, quota, ui


@pytest.mark.xfail(strict=True, reason='add_hook load-append-save is not serialised: '
                   'two concurrent adds both load the file and the later save erases the other')
def test_concurrent_add_hook_keeps_both_additions(tmp_path, monkeypatch):
    real_load = hooks._load
    gate = threading.Barrier(2, timeout=0.5)

    def load_then_meet(cfgdir=None):
        s = real_load(cfgdir)
        try:
            gate.wait()
        except threading.BrokenBarrierError:
            pass
        return s
    monkeypatch.setattr(hooks, '_load', load_then_meet)

    threads = [threading.Thread(target=hooks.add_hook,
                                args=('Stop', cmd),
                                kwargs={'cfgdir': str(tmp_path)})
               for cmd in ('echo one', 'echo two')]
    for t in threads:
        t.start()
    for t in threads:
        t.join(10)

    monkeypatch.setattr(hooks, '_load', real_load)
    stop = real_load(str(tmp_path))['hooks']['Stop']
    commands = sorted(h['command'] for e in stop for h in e['hooks'])
    assert commands == ['echo one', 'echo two']


class _FakeProc:
    pid = 4242

    def __init__(self):
        self.calls = []
        self.alive = True
        self.stdin = io.StringIO()
        self.stdout = io.StringIO('')
        self.stderr = io.StringIO('')

    def poll(self):
        return None if self.alive else 0

    def kill(self):
        self.calls.append('kill')

    def wait(self, timeout=None):
        self.calls.append('wait')
        return 0


@pytest.mark.xfail(strict=True, reason='progress runner cancel calls proc.kill() on the direct '
                   'child only, never kill_tree, and neither reaps nor joins the reader threads')
@pytest.mark.parametrize('runner', ['run_with_progress', 'run_with_progress_stdin'])
def test_esc_cancel_kills_the_tree_and_reaps_the_child(runner, monkeypatch):
    fake = _FakeProc()

    def tree_kill(p):
        p.calls.append('kill_tree')
        p.alive = False
    monkeypatch.setattr(_proc, 'kill_tree', tree_kill)
    monkeypatch.setattr(memory._tls, 'silent', False, raising=False)
    monkeypatch.setattr(quota, 'preflight', lambda args, env: (env, False))
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'poll_event', lambda: ('esc', None))
    monkeypatch.setattr(ui.render, 'render_frame', lambda *a, **k: None)
    monkeypatch.setattr('subprocess.Popen', lambda *a, **k: fake)

    call = getattr(ui, runner)
    args = (['claude'], 'prompt', ('A', 'B'), 'label') if runner.endswith('stdin') \
        else (['claude'], ('A', 'B'), 'label')
    out, cancelled = call(*args)

    assert (out, cancelled) == (None, True)
    assert 'kill_tree' in fake.calls, fake.calls
    assert 'kill' not in fake.calls, fake.calls
    assert 'wait' in fake.calls, fake.calls
