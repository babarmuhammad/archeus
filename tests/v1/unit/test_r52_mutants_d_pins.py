"""Pins for the R52 third-wave fixes that no existing probe guards (tools/mutate_r52_d.py).
"""

import sys

from claude_sessions import proc


def test_proc_run_answers_none_when_its_timeout_expires():
    assert proc.run([sys.executable, '-c', 'import time; time.sleep(6)'], timeout=1) is None
