"""Triage r55 rows built on fyq393, native tier (G40-G46). Fakes only: no AppContainer,
Job, ACL or admin is touched. Each section names its survey row.
"""

import json
import os
import sys
import threading
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core.domain import ids
from archeus.node import mxc_boundary, mxc_heartbeat, mxc_ledger, mxc_native, mxc_resources


# ── 9088-F5: Channel.read takes the channel lock (G41) ──

def test_a_read_in_progress_is_not_overlapped_by_a_second_reader(tmp_path, monkeypatch):
    channel = mxc_heartbeat.Channel(tmp_path)
    channel.append({'kind': 'beat', 'seq': 1, 'sent_at': 1.0})
    channel.append({'kind': 'beat', 'seq': 2, 'sent_at': 2.0})
    real = mxc_heartbeat._well_formed
    second, started = [], []

    def overlapping(message):
        if not started:
            thread = threading.Thread(target=lambda: second.append(channel.read()))
            started.append(thread)
            thread.start()
            thread.join(0.5)
        return real(message)

    monkeypatch.setattr(mxc_heartbeat, '_well_formed', overlapping)
    first = channel.read()
    monkeypatch.setattr(mxc_heartbeat, '_well_formed', real)
    started[0].join(5)
    assert [m['seq'] for m in first] == [1, 2]
    assert second == [[]]


# ── 9088-F6 (mxc_boundary part): the residue log is written as bytes (G40) ──

def test_the_residue_log_lines_end_in_lf_with_no_carriage_return(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path / 'ledger')
    boundary = mxc_boundary.MxcBoundary(
        ledger=ledger, jobs=None, clock=lambda: 12.5, win32=None, sdk_root=None,
        pins=None, schema_validator=None, process_reader=None)
    boundary.delete_profile(ids.new_id('execution'))
    with open(os.path.join(ledger.root, mxc_boundary.RESIDUE), 'rb') as stream:
        data = stream.read()
    assert data.endswith(b'\n') and b'\r' not in data


# ── 9089-F5: a grant whose path has a space is accepted (G44) ──

def test_a_grant_path_with_a_space_is_accepted_and_a_tab_is_still_refused():
    grants = mxc_resources._grants([{'resource': 'C:\\Program Files\\x', 'access': 'ro'}],
                                   'grants')
    assert grants == (('C:\\Program Files\\x', 'ro'),)
    with pytest.raises(mxc_resources.ResourceRecordError):
        mxc_resources._grants([{'resource': 'C:\\a\tb', 'access': 'ro'}], 'grants')


# ── 9089-F3: the staged policy is the canonical ASCII form the ledger digests (G43) ──

class _PolicyApi:
    def protected_policy(self, data):
        self.data = data
        return 'C:\\staged\\policy.json', 'handle'

    def remove_policy(self, path, handle):
        pass


# ── 9089-F4: a launcher exit is reported when a grandchild holds a pipe (G43) ──

def test_a_launcher_exit_is_reported_when_a_grandchild_keeps_a_pipe_open():
    from v1.unit.test_mxc_native_gaps import launched
    api, child = launched(exit=17, reads={1: [], 2: []})
    assert child.wait(timeout=0.5) == 17
    assert api.events.count('kill') == 0


def test_the_staged_policy_bytes_are_the_canonical_ascii_form():
    api = _PolicyApi()
    transport = mxc_native.Transport(api, None, clock=lambda: 0.0, pause=lambda s: None,
                                     output_limit=8)
    raw = {'version': '1.0.0', 'process': {'cwd': 'C:\\\u00fcn\u00ee', 'timeout': 10}}
    transport.stage_policy(raw)
    assert api.data == json.dumps(raw, sort_keys=True, separators=(',', ':'),
                                  ensure_ascii=True).encode('ascii')
