"""T-2216 Qwen audit, findings F6 and F7 (sources: archeus/node/mxc_native.py
Transport.stage_policy and archeus/node/local.py LocalNode.end_state, with
claude_sessions/proc.py run).

Git is faked at proc.run's subprocess seam, and the policy api is a fake ledger, so the
file runs the same on Windows, Linux and macOS. The fake applies the decoding kwargs
proc.run actually passes, so the byte loss is the real one.
"""

import hashlib
import subprocess
from types import SimpleNamespace

import pytest

from archeus.node import local, mxc, mxc_native as native
from claude_sessions import proc

ABS = 'C:\\Archeus\\policy.json'


class FakePolicyApi:
    def __init__(self, handles):
        self.handles = list(handles)
        self.closed, self.removed = [], []

    def protected_policy(self, data):
        return ABS, self.handles.pop(0)

    def remove_policy(self, path, handle):
        self.removed.append((path, handle))

    def close_handle(self, handle):
        self.closed.append(handle)


@pytest.mark.xfail(strict=True, reason='F6 archeus/node/mxc_native.py:65-68 duplicate-path '
                   'branch raises without close_handle on the new handle')
def test_f6_duplicate_policy_path_releases_the_new_handle_and_keeps_the_lease():
    api = FakePolicyApi([101, 102])
    transport = native.Transport(api, object())
    transport.stage_policy({'process': {}})
    with pytest.raises(mxc.MxcUnavailable, match='already leased'):
        transport.stage_policy({'process': {}})
    assert 102 in api.closed
    assert api.removed == []
    assert transport._policies == {ABS: 101}


def _fake_git(monkeypatch, outputs, contents=None):
    def run(args, **kw):
        sub = args[2]
        if sub == 'hash-object':
            lines = [line for line in kw['input'].split('\n') if line]
            out = ''.join(hashlib.sha1(contents[line]).hexdigest() + '\n' for line in lines)
            return subprocess.CompletedProcess(args, 0, stdout=out, stderr='')
        raw = outputs[sub]
        return subprocess.CompletedProcess(args, 0, stdout=raw.decode(kw['encoding'], kw['errors']),
                                           stderr='')
    monkeypatch.setattr(proc, 'subprocess', SimpleNamespace(run=run, DEVNULL=-3))
    monkeypatch.setattr(proc, 'which', lambda name, path=None, avoid=(): '/fake/bin/git')


@pytest.mark.xfail(strict=True, reason='F7 archeus/node/local.py:1165-1167 via '
                   'claude_sessions/proc.py:74 errors=ignore drops invalid bytes before hashing')
def test_f7_an_edit_that_differs_only_in_invalid_utf8_changes_the_digest(monkeypatch, tmp_path):
    outputs = {'rev-parse': b'abc123\n', 'ls-files': b''}
    _fake_git(monkeypatch, outputs)
    outputs['diff'] = b'+caf\xe9\n'
    before = local.LocalNode.end_state(str(tmp_path))
    outputs['diff'] = b'+caf\xe8\n'
    after = local.LocalNode.end_state(str(tmp_path))
    assert before is None or before != after


@pytest.mark.xfail(strict=True, reason='F7 archeus/node/local.py:1173-1175 joins names with a '
                   'newline for --stdin-paths, so x\\ny is split into two operands')
def test_f7_a_newline_in_an_untracked_name_is_hashed_as_one_path(monkeypatch, tmp_path):
    outputs = {'rev-parse': b'abc123\n', 'diff': b'', 'ls-files': b'x\0x\ny\0y\0'}
    contents = {'x': b'one', 'y': b'two', 'x\ny': b'first'}
    _fake_git(monkeypatch, outputs, contents)
    before = local.LocalNode.end_state(str(tmp_path))
    contents['x\ny'] = b'second'
    after = local.LocalNode.end_state(str(tmp_path))
    assert before is None or before != after
