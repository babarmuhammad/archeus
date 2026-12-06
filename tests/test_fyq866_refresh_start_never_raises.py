"""fyq866: starting the usage refresh never raises, whatever Thread.start raises."""
import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq866-refresh-')
os.environ['ARCHEUS_HOME'] = os.path.join(_HOME, 'home')
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest  # noqa: E402

from claude_sessions import gui_api  # noqa: E402


class _ThreadThatFailsToStart:
    def __init__(self, *args, **kwargs):
        pass

    def start(self):
        raise OSError('resource limit')


def test_a_refresh_thread_failing_with_an_os_error_does_not_raise_and_frees_the_lock(monkeypatch):
    monkeypatch.setattr(gui_api.threading, 'Thread', _ThreadThatFailsToStart)
    gui_api._start_usage_refresh(object())
    assert gui_api._usage_refresh_lock.acquire(blocking=False)
    gui_api._usage_refresh_lock.release()
