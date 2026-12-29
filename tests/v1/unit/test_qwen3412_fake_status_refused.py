"""T-3412: a refused start on the fake harness must not take an earlier exit code.

T-2718 F4 (r71, S3, REAL at d3fe46ab): `FakeHarness.status()` folded the exit code
from the stream whenever the tombstone had `exit_code` None. A start refused before
the agent ran writes `ended` with `error=` and no exit code, so the fold read the
exit of an earlier process there. The sibling guard in
`claude_code/adapter.py` (`if code is None and not ended.get('error'):`) already
has this check; the fake harness lacked it.
"""

import json

from archeus.harnesses import base
from archeus.harnesses.fake import FakeHarness


def _exec_dir(tmp_path, ended, *events):
    (tmp_path / 'ended').write_text(json.dumps(ended))
    (tmp_path / 'stream.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    # create_time None and an unusable pid: the handle never depends on a live process
    return base.ProcessHandle('exe_refused', 2 ** 22 - 1, None, str(tmp_path))


def test_a_refused_start_does_not_take_the_exit_code_of_an_earlier_process(tmp_path):
    """T-2718 F4: `ended` carries an error and no exit code, and the stream still
    holds the exit of the process that ran here before. The refusal owns the end:
    the code is None, not the earlier 0. Fails if the guard is removed."""
    handle = _exec_dir(tmp_path, {'exit_code': None, 'error': 'refused'},
                       {'type': 'started'}, {'type': 'exit', 'code': 0})
    assert FakeHarness().status(handle) == base.ProcStatus('exited', None)


def test_a_tombstone_without_an_error_still_folds_the_streams_exit_code(tmp_path):
    """The positive case: a tombstone with no `error` (a Core that did not start
    this process) still takes the stream's exit. Fails if the fold is dropped or
    the guard widens to every `exit_code` None."""
    handle = _exec_dir(tmp_path, {'exit_code': None},
                       {'type': 'started', 'pid': 2 ** 22 - 1}, {'type': 'exit', 'code': 3})
    assert FakeHarness().status(handle) == base.ProcStatus('exited', 3)
