"""Repeated JSON keys at the sites that judge a pinned, sealed or hash-checked object: the MXC
package metadata (archeus/node/staging.py), the staged manifest's file list (same module),
the store's pin record (archeus/node/local.py) and the ledger's record line and anchor
(archeus/node/mxc_ledger.py). Last-wins parsing makes the parsed value differ from the bytes
an approver or a hash judged; each refusal here must be a StoreError, a PinError or a
ValueError. Strict xfail until the site's commit flips it."""

import hashlib
import json
import os
from types import SimpleNamespace

import pytest

from archeus.core.domain import ids
from archeus.node import isolation as iso
from archeus.node import local, mxc_ledger, staging

EID = ids.new_id('execution')
SHA = 'c' * 64


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def test_a_pinned_package_with_a_repeated_key_is_refused(tmp_path):
    root = tmp_path / 'sdk'
    (root / 'bin' / 'x64').mkdir(parents=True)
    package = (b'{"version": "9.9.9", "name": "@microsoft/mxc-sdk", "version": "1.0.1"}')
    (root / 'package.json').write_bytes(package)
    (root / 'bin' / 'x64' / 'wxc-exec.exe').write_bytes(b'exe')
    pins = {'package.json': _sha(package), staging.MXC_EXE: _sha(b'exe')}
    with pytest.raises(staging.StageError):
        staging.verify_mxc(str(root), pins=pins)


def test_a_stage_manifest_with_a_repeated_files_key_is_refused(tmp_path):
    top = tmp_path / 'stage'
    top.mkdir()
    (top / 'a.txt').write_bytes(b'abc')
    raw = (b'{"files": [["z.txt", 1, "' + b'0' * 64 + b'"]], "files": [["a.txt", 3, "'
           + _sha(b'abc').encode() + b'"]]}')
    (top / staging.MANIFEST).write_bytes(raw)
    with pytest.raises(staging.StageError):
        staging._tree(str(top))


def test_a_pin_record_with_a_repeated_key_is_not_the_one_core_sealed(tmp_path, monkeypatch):
    store = tmp_path / 'store'
    store.mkdir()
    pin = tmp_path / 'pin'
    pin.mkdir()
    (pin / 'proj.owned').write_bytes(b'')
    (pin / 'proj.json').write_bytes(b'{"a": 2, "a": 1}')
    monkeypatch.setattr(local, 'repo_store', lambda project_id: str(store))
    monkeypatch.setattr(local, 'STORE_MAX', None)
    monkeypatch.setattr(local, '_outside_executions', lambda paths, workdirs: None)
    monkeypatch.setattr(local, '_pin_files', lambda workdirs: str(pin))
    monkeypatch.setattr(local, '_git_version', lambda workdirs: '2.49.0')
    monkeypatch.setattr(local, '_layout', lambda store, owned: None)
    monkeypatch.setattr(local, '_pin_record', lambda store, version: {'a': 1})
    with pytest.raises(local.StoreError, match='not the one Core sealed'):
        local.LocalNode.store_open('proj', workdirs=[])


def test_a_ledger_line_whose_record_repeats_a_key_is_invalid():
    rec = {'execution_id': EID, 'op': 'intent', 'seq': 0, 'version': 1,
           'prev': mxc_ledger.GENESIS, 'requested_policy_digest': SHA, 'planned': [],
           'applied': [], 'observed': {}}
    canonical = mxc_ledger._json(rec)
    dup = canonical.replace(b'{', b'{"seq": 0, ', 1)
    line = (b'{"length": %d, "record": %s, "sha256": "%s"}\n'
            % (len(canonical), dup, _sha(canonical).encode()))
    assert mxc_ledger.read_records(line, EID)[1] is True


def test_a_ledger_anchor_with_a_repeated_key_is_refused(tmp_path):
    ledger = mxc_ledger.Ledger(tmp_path)
    with open(ledger._anchor_path(EID), 'wb') as f:
        f.write(b'{"records": 9, "records": 1, "sha256": "' + SHA.encode() + b'"}')
    with pytest.raises(ValueError):
        ledger._anchor(EID)


def test_a_ledger_line_with_no_repeated_key_still_reads(tmp_path):
    rec = {'execution_id': EID, 'op': 'intent', 'seq': 0, 'version': 1,
           'prev': mxc_ledger.GENESIS, 'requested_policy_digest': SHA, 'planned': [],
           'applied': [], 'observed': {}}
    records, invalid = mxc_ledger.read_records(mxc_ledger._line(rec), EID)
    assert invalid is False and len(records) == 1


def test_an_unrepeated_manifest_and_package_still_pass(tmp_path):
    top = tmp_path / 'stage'
    top.mkdir()
    (top / 'a.txt').write_bytes(b'abc')
    raw = b'{"files": [["a.txt", 3, "' + _sha(b'abc').encode() + b'"]]}'
    (top / staging.MANIFEST).write_bytes(raw)
    assert staging._tree(str(top)) == _sha(raw)


class _IsolationBoundary:
    def available(self):
        return True

    def derive_sid(self, execution_id):
        return 'S-1-15-2-' + str(len(execution_id))


def _isolation_record(execution_id, **over):
    d = {'execution_id': execution_id, 'profile': iso.profile_name(execution_id),
         'sid': _IsolationBoundary().derive_sid(execution_id), 'state': 'established',
         'reason': '', 'failure': '', 'conditions': {'identity': [True, '']}, 'planned': [],
         'applied': [], 'pid': 4242, 'create_time': 1.5, 'capabilities': [], 'owned': True,
         'preexisting': False, 'attempts': 0, 'at': 11.0, 'updated': 22.0, 'gen': 1}
    d.update(over)
    return d


def _isolation_authority(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path))
    os.makedirs(iso.isolation_dir(), exist_ok=True)
    return iso.Isolation(SimpleNamespace(_registry=lambda line: None),
                         boundary=_IsolationBoundary())


def test_an_isolation_record_that_is_valid_is_read_with_its_pid(tmp_path, monkeypatch):
    auth = _isolation_authority(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    with open(iso.isolation_state(execution_id), 'w', encoding='utf-8') as f:
        json.dump(_isolation_record(execution_id), f)
    assert auth.record(execution_id).pid == 4242


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/isolation.py:762 record() reads the "
                   "isolation record with json.load, which keeps the last of two equal keys; the "
                   "pid it returns is then the one _process_state checks against the OS")
def test_an_isolation_record_that_repeats_its_pid_is_not_trusted(tmp_path, monkeypatch):
    auth = _isolation_authority(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    body = json.dumps(_isolation_record(execution_id), sort_keys=True)
    with open(iso.isolation_state(execution_id), 'w', encoding='utf-8') as f:
        f.write(body.replace('{', '{"pid": 9, ', 1))
    assert auth.record(execution_id).state == 'invalid'


def test_a_quarantine_line_with_a_repeated_op_is_skipped_and_one_with_one_op_is_read(
        tmp_path, monkeypatch):
    auth = _isolation_authority(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    line = {'op': 'quarantine', 'execution_id': execution_id,
            'profile': iso.profile_name(execution_id),
            'sid': _IsolationBoundary().derive_sid(execution_id), 'planned': [],
            'reason': 'why', 'at': 1.0}
    with open(iso.quarantine_log(), 'w', encoding='utf-8') as f:
        f.write(json.dumps(line, sort_keys=True) + '\n')
    assert auth._ledger()[execution_id][1]['op'] == 'quarantine'


@pytest.mark.xfail(strict=True, reason="defect: archeus/node/isolation.py:1366 _ledger() reads "
                   "each quarantine line with json.loads, which keeps the last of two equal "
                   "keys; the op it returns decides the reclaim (released or quarantine)")
def test_a_quarantine_line_that_repeats_its_op_is_skipped(tmp_path, monkeypatch):
    auth = _isolation_authority(tmp_path, monkeypatch)
    execution_id = ids.new_id('execution')
    base = {'op': 'quarantine', 'execution_id': execution_id,
            'profile': iso.profile_name(execution_id),
            'sid': _IsolationBoundary().derive_sid(execution_id), 'planned': [],
            'reason': 'why', 'at': 1.0}
    text = json.dumps(base, sort_keys=True).replace('{', '{"op": "released", ', 1)
    with open(iso.quarantine_log(), 'w', encoding='utf-8') as f:
        f.write(text + '\n')
    assert auth._ledger() == {}
