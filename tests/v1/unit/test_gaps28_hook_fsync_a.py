"""T-3184: the hook publishes each mailbox file only after its bytes are fsynced.

`archeus/harnesses/hook.py` writes three mailbox files and publishes each one as
write -> `os.replace`: `halted.json` through `_write_json` (hook.py:121-133, called
by `_halted` at hook.py:145-151), `<seq>.req.json` in `_reserve` (hook.py:200-206)
and `precompact.json` through `_write_json` from the PreCompact branch of `run`
(hook.py:226-234). Without `f.flush()` + `os.fsync(f.fileno())` before the rename,
the power-loss models this codebase writes against can land the rename ahead of
the bytes it names, and Core finds a 0-byte or half-written file at a real address
— a lost request or a lost halt. The convention is the artifact store's
(infra/artifacts/store.py:44-49, pinned by
`test_bytes_are_fsynced_before_the_address_appears` in
test_gaps_infra_artifacts_store.py) and this file copies that test's seam: a
stand-in `os` monkeypatched onto `hook.os` whose `fsync` and `replace` append to a
call list and delegate to the real functions, so the pin is an ordering assertion
and makes no claim about OS error text.

Per site the assertions are: the call list is exactly `['fsync', 'replace']`, the
rename's src is the tmp/part the writer opened and its dest the real mailbox name,
the fsynced fd holds the whole record (so a missing `f.flush()` — which would sync
an empty buffer — is red), and the destination does not exist yet while the fsync
runs. Everything is in-process under tmp_path; no process, no network.
"""

import json
import os

from archeus.harnesses import hook

EID = 'exe_' + '0' + 'A' * 25
TOKEN = 'hook_' + 'k' * 20


class _FakeOs:
    """A seam for `hook.os`: everything delegates to the real `os`, `fsync` and
    `replace` are recorded in call order, and at fsync time the directory is
    snapshotted so a rename that outran the bytes (or an unflushed buffer) shows."""

    def __init__(self, watch=None, dest=None):
        self.calls = []
        self.replace_args = None
        self.watch = watch            # box to list when fsync runs
        self.dest = dest              # the address that must not exist yet
        self.fsync_fd_size = None     # st_size of the fd that was fsynced
        self.fsync_contents = None    # {name: text} of the pending tmp/part
        self.dest_at_fsync = None

    def __getattr__(self, name):
        return getattr(os, name)      # path, makedirs, isdir, scandir, open, O_*,
                                      # close, remove, getpid, urandom, lstat: real

    def fsync(self, fd):
        self.calls.append('fsync')
        self.fsync_fd_size = os.fstat(fd).st_size
        if self.watch is not None:
            pending = {}
            for name in os.listdir(self.watch):
                if name.endswith('.tmp') or name.endswith('.req.part'):
                    with open(os.path.join(self.watch, name), encoding='utf-8') as f:
                        pending[name] = f.read()
            self.fsync_contents = pending
        if self.dest is not None:
            self.dest_at_fsync = os.path.exists(self.dest)
        return os.fsync(fd)

    def replace(self, src, dest):
        self.calls.append('replace')
        self.replace_args = (src, dest)
        return os.replace(src, dest)


def _env(tmp_path):
    return {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': EID,
            'ARCHEUS_HOOK_TOKEN': TOKEN}


def _read(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def _tmp_src(src, box, name):
    """The rename's source must be the writer's own pid-named tmp / `.req.part`,
    never the destination itself (a direct write straight to the real name)."""
    base = os.path.basename(src)
    assert os.path.dirname(src) == box
    assert base not in ('halted.json', 'precompact.json') and not base.endswith('.json')
    if name:
        assert base == '%s.%d.tmp' % (name, os.getpid())
    else:
        assert base.endswith('.req.part')


# ── 1. halted.json (_halted -> _write_json, hook.py:121-133, 145-151) ──

def test_halted_is_fsynced_before_its_name_appears(tmp_path, monkeypatch):
    box = os.path.join(str(tmp_path), 'req')
    dest = os.path.join(box, 'halted.json')
    fake = _FakeOs(watch=box, dest=dest)
    monkeypatch.setattr(hook, 'os', fake)

    hook._halted(box, 7, 'boom')                          # swallows OSError: the
    assert fake.calls == ['fsync', 'replace']             # call list is the evidence

    src, got = fake.replace_args
    _tmp_src(src, box, 'halted.json')
    assert got == dest
    assert list(fake.fsync_contents) == ['halted.json.%d.tmp' % os.getpid()]
    text = fake.fsync_contents[os.path.basename(src)]
    assert json.loads(text) == {'seq': 7, 'reason': 'boom', 'at': json.loads(text)['at']}
    assert fake.fsync_fd_size == len(text), 'fsync ran on an unflushed or wrong fd'
    assert fake.dest_at_fsync is False, 'the name existed while the bytes were syncing'
    assert _read(dest)['reason'] == 'boom'
    assert sorted(os.listdir(box)) == ['halted.json']


# ── 2. <seq>.req.json (_reserve, hook.py:200-206) ──

def test_reserve_fsyncs_the_part_before_it_becomes_answerable(tmp_path, monkeypatch):
    box = os.path.join(str(tmp_path), 'req')
    fake = _FakeOs(watch=box)
    monkeypatch.setattr(hook, 'os', fake)

    seq = hook._reserve(box, {'a': 1})

    assert seq == 1 and isinstance(seq, int), 'the sequence number is still returned'
    assert fake.calls == ['fsync', 'replace']
    src, dest = fake.replace_args
    _tmp_src(src, box, '')
    assert src == os.path.join(box, '%d.req.part' % seq)
    assert dest == os.path.join(box, '%d.req.json' % seq)
    text = fake.fsync_contents['%d.req.part' % seq]
    assert json.loads(text) == {'a': 1, 'seq': seq}
    assert fake.fsync_fd_size == len(text), 'fsync ran on an unflushed or wrong fd'
    assert sorted(os.listdir(box)) == ['%d.lock' % seq, '%d.req.json' % seq], \
        'no part left behind'
    assert _read(dest) == {'a': 1, 'seq': seq}


def test_reserve_fsyncs_every_attempt_of_a_contended_number(tmp_path, monkeypatch):
    """A lost race must not skip the fsync: the second attempt writes a new part and
    still publishes it only after its bytes are durable."""
    box = os.path.join(str(tmp_path), 'req')
    os.makedirs(box, exist_ok=True)
    with open(os.path.join(box, '1.lock'), 'w', encoding='utf-8') as f:
        f.write('')                                  # a concurrent hook holds 1
    fake = _FakeOs(watch=box)
    monkeypatch.setattr(hook, 'os', fake)

    seq = hook._reserve(box, {'a': 1})

    assert seq == 2
    assert fake.calls == ['fsync', 'replace']
    assert fake.replace_args[1] == os.path.join(box, '2.req.json')


# ── 3. precompact.json (the PreCompact branch of run, hook.py:226-234) ──

def test_precompact_is_fsynced_before_it_appears(tmp_path, monkeypatch):
    box = os.path.join(str(tmp_path), 'run', 'exec', EID, 'req')
    dest = os.path.join(box, 'precompact.json')
    fake = _FakeOs(watch=box, dest=dest)
    monkeypatch.setattr(hook, 'os', fake)

    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'manual'},
                    _env(tmp_path)) == ('continue', '')
    assert fake.calls == ['fsync', 'replace']

    src, got = fake.replace_args
    _tmp_src(src, box, 'precompact.json')
    assert got == dest          # the real address, and nothing before it
    text = fake.fsync_contents['precompact.json.%d.tmp' % os.getpid()]
    rec = json.loads(text)
    assert set(rec) == {'at', 'trigger'} and rec['trigger'] == 'manual'
    assert fake.fsync_fd_size == len(text), 'fsync ran on an unflushed or wrong fd'
    assert fake.dest_at_fsync is False
    assert _read(dest) == rec
    assert sorted(os.listdir(box)) == ['precompact.json']
