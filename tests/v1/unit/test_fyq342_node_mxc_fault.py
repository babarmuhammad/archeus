"""A pump that faulted is not a process that ended: `_process_state` must not call it gone.

MxcChild.wait returns 1 for a pump fault, the same value as a launch that ended with code 1.
Reading that as 'gone' lets the profile delete run while the launcher may still hold the
profile. A fault answers 'unknown', which quarantines the record. A clean exit stays 'gone'.
"""

from types import SimpleNamespace

from archeus.node import isolation as iso
from archeus.node.mxc_context import MxcChild

EID = 'exec-1'


class _Process:
    def attach(self, write, read):
        pass


class _Launch:
    def __init__(self, error=None):
        self.pid, self.process, self.error = 77, _Process(), error
        self.cancels = []

    def wait(self, cancelled=None):
        if self.error is not None:
            raise self.error
        return 0

    def cancel(self, reason='cancelled'):
        self.cancels.append(reason)


def _paths(tmp_path):
    prompt = tmp_path / 'prompt.txt'
    prompt.write_bytes(b'hi')
    return SimpleNamespace(prompt=str(prompt), stream=str(tmp_path / 'stream.log'))


def _isolation(child):
    a = iso.Isolation.__new__(iso.Isolation)
    a._boundary = None
    a._live = {EID: child}
    return a


def _record():
    return iso.IsolationRecord(execution_id=EID, profile=iso.profile_name(EID), sid='S-1',
                               state='torn_down', owned=True, pid=None, create_time=None)


def test_a_faulted_pump_is_unknown_not_gone(tmp_path):
    child = MxcChild(_Launch(error=RuntimeError('pump broke')), _paths(tmp_path))
    child.start()
    assert child.wait(5) == 1 and child.fault is not None
    assert _isolation(child)._process_state(_record(), 0) == 'unknown'


def test_a_clean_child_is_still_gone(tmp_path):
    child = MxcChild(_Launch(), _paths(tmp_path))
    child.start()
    assert child.wait(5) == 0
    assert _isolation(child)._process_state(_record(), 0) == 'gone'
