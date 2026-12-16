"""T-3481: `output.read` is the one client-facing read of raw harness output, so it
must run BOTH text lanes before it answers — the secret lane (`redact_json`, already
there) and the home-shape lane (`homes.scrub_shape`), the lane `core/homes.py` names
for "free text that echoes a caller's value, where no registry is in reach".

The stream file is the harness process's own stdout/stderr: the least trusted text in
Core, and `ARCHEUS_HOME` itself defaults under the service user's home
(`infra/paths.py`). The harness adapter is NOT trusted to have masked it, so the rig
is the sibling `tests/test_fyq1418_output_tail_redacted.py`'s: `RawAdapter` reads the
stream file itself and hands `base.Snapshot` raw dicts, so only `read()` can mask.
Nothing else in the answer is built by the test.
"""

import json
import os

from archeus.core import homes
from archeus.core.domain import entities, ids
from archeus.core.execution import output
from archeus.harnesses import base
from archeus.infra.paths import ExecPaths


class RawAdapter:
    def inspect(self, handle, offset=0):
        with open(ExecPaths(handle.execution_id).stream, 'rb') as f:
            f.seek(offset)
            data = f.read()
        end = data.rfind(b'\n') + 1
        events = [json.loads(line) for line in data[:end].splitlines() if line.strip()]
        return base.Snapshot(tuple(events), offset + end)


def _exe(tmp_path, monkeypatch):
    """The execution under the test's own monkeypatched home, with a live pid so
    `read` does not refuse, and the stream file of its own ExecPaths."""
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    exe = entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                             mission_id=ids.new_id('mission'), harness_id='fake',
                             pid=os.getpid(), create_time=1.0)
    os.makedirs(ExecPaths(exe.id).dir, exist_ok=True)
    return exe


def _write(exe, *events):
    with open(ExecPaths(exe.id).stream, 'w', encoding='utf-8') as f:
        for e in events:
            f.write(json.dumps(e) + '\n')


def test_the_tail_read_masks_a_home_shape_the_adapter_did_not_mask(tmp_path, monkeypatch):
    exe = _exe(tmp_path, monkeypatch)
    # both spellings of a home the card names: the `C:\Users\<name>\...` drive shape
    # and the posix `/home/<name>/...` one, with the caller's own name marker inside each
    text = 'saved C:/Users/T607victim/secrets/id from /home/t607victim/.ssh'
    _write(exe, {'type': 'text', 'text': text})

    got = output.read(exe, RawAdapter())

    assert got['available']
    dumped = json.dumps(got)
    assert 'T607victim' not in dumped
    assert '/home/t607victim' not in dumped
    assert 'C:/Users/T607victim' not in dumped
    assert homes.REPLACEMENT in dumped


def test_the_secret_lane_still_runs(tmp_path, monkeypatch):
    exe = _exe(tmp_path, monkeypatch)
    secret = 'sk-' + 'q' * 24
    _write(exe, {'type': 'text', 'text': 'key ' + secret},
           {'type': 'text', 'text': 'nothing to hide here'})

    got = output.read(exe, RawAdapter())

    assert got['available'] and len(got['events']) == 2
    # the secret lane still masks what the adapter did not
    assert secret not in json.dumps(got)
    assert got['events'][0]['text'] == 'key [redacted]'
    # ordinary text survives byte-for-byte: the shape lane rewrites nothing else
    assert got['events'][1] == {'type': 'text', 'text': 'nothing to hide here'}


def test_nested_structures_are_walked(tmp_path, monkeypatch):
    exe = _exe(tmp_path, monkeypatch)
    event = {'type': 'nested', 'a': [{'b': '/home/t607victim/x'}, 'plain words', 7, None, True],
             'n': 3, 'z': None, 't': True}
    _write(exe, event)

    got = output.read(exe, RawAdapter())

    assert got['available'] and len(got['events']) == 1
    assert '/home/t607victim' not in json.dumps(got)
    ev = got['events'][0]
    # every string leaf masked, whatever depth it sat at ...
    assert ev['a'][0]['b'] == homes.REPLACEMENT + '/x'
    # ... and every non-string left exactly as it was
    assert ev['a'][1] == 'plain words'
    assert ev['a'][2] == 7 and ev['a'][3] is None and ev['a'][4] is True
    assert ev['n'] == 3 and ev['z'] is None and ev['t'] is True
    # the walk preserves dict-vs-list structure, key order included, and round-trips
    assert list(ev) == list(event)
    assert isinstance(ev['a'], list) and isinstance(ev['a'][0], dict)
    assert json.loads(json.dumps(ev)) == ev
    # the tuple branch of the walk: `redact_json` hands back a list for a tuple
    # (redact.py:467), so the pair the adapters really produce is pinned at the helper
    assert output._shape(('x', '/home/t607victim/y')) == ('x', homes.REPLACEMENT + '/y')
    assert isinstance(output._shape(('x',)), tuple)
