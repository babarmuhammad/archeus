import json
import os

import pytest

from archeus.harnesses import hook

# one valid execution id: `exe_` plus 26 Crockford characters, the first one 0-7
EID = 'exe_' + '0' + 'A' * 25
NONCE = 'ab' * 16


def _env(tmp_path, eid=EID):
    return {'ARCHEUS_HOME': str(tmp_path), 'ARCHEUS_EXECUTION_ID': eid,
            'ARCHEUS_HOOK_TOKEN': 'hook_t'}


def _dirs(tmp_path, *names, eid=EID):
    d = os.path.join(str(tmp_path), 'run', 'exec', eid)
    for name in names:
        os.makedirs(os.path.join(d, name), exist_ok=True)
    return d


def _read(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


@pytest.fixture(autouse=True)
def _fixed_nonce(monkeypatch):
    real = os.urandom
    monkeypatch.setattr(os, 'urandom', lambda n: bytes.fromhex(NONCE) if n == 16 else real(n))


def _spy_os(monkeypatch):
    # both OS seams recorded in call order and still doing their real work
    seen = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, 'fsync', lambda fd: (seen.append('fsync'), real_fsync(fd))[1])
    monkeypatch.setattr(os, 'replace',
                        lambda a, b: (seen.append('replace'), real_replace(a, b))[1])
    return seen


def test_halted_records_its_data_before_the_name(tmp_path, monkeypatch):
    box = os.path.join(_dirs(tmp_path, 'req'), 'req')
    tmp_name = 'halted.json.%d.tmp' % os.getpid()
    seen = []
    real_fsync, real_replace = os.fsync, os.replace

    def spy_fsync(fd):
        seen.append('fsync')
        # open(..., 'w') is buffered: fsync must see the flushed bytes, not an empty file
        with open(os.path.join(box, tmp_name), encoding='utf-8') as r:
            assert r.read().startswith('{"seq": 3'), 'fsync synced an unflushed buffer'
        return real_fsync(fd)
    monkeypatch.setattr(os, 'fsync', spy_fsync)
    monkeypatch.setattr(os, 'replace',
                        lambda a, b: (seen.append('replace'), real_replace(a, b))[1])
    hook._halted(box, 3, 'emergency stop')
    assert seen == ['fsync', 'replace']
    record = _read(os.path.join(box, 'halted.json'))
    assert set(record) == {'seq', 'reason', 'at'}
    assert record['seq'] == 3 and record['reason'] == 'emergency stop'
    assert isinstance(record['at'], float)
    assert os.listdir(box) == ['halted.json']


def test_the_request_is_durable_before_it_becomes_answerable(tmp_path, monkeypatch):
    seen = _spy_os(monkeypatch)
    box = os.path.join(_dirs(tmp_path, 'req'), 'req')
    seq = hook._reserve(box, {'tool': 'Read', 'nonce': 'n'})
    assert seen == ['fsync', 'replace']
    assert sorted(os.listdir(box)) == sorted(['%d.lock' % seq, '%d.req.json' % seq])
    assert _read(os.path.join(box, '%d.req.json' % seq)) == {'tool': 'Read', 'nonce': 'n',
                                                             'seq': seq}


def test_the_precompact_backstop_is_durable_too(tmp_path, monkeypatch):
    seen = _spy_os(monkeypatch)
    d = _dirs(tmp_path, 'req')
    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'auto'},
                    _env(tmp_path)) == ('continue', '')
    assert seen == ['fsync', 'replace']
    record = _read(os.path.join(d, 'req', 'precompact.json'))
    assert set(record) == {'at', 'trigger'}
    assert record['trigger'] == 'auto' and isinstance(record['at'], float)


def test_a_hook_that_cannot_fsync_does_not_publish(tmp_path, monkeypatch):
    def broken(_fd):
        raise OSError(22, 'synthetic')
    monkeypatch.setattr(os, 'fsync', broken)
    d = _dirs(tmp_path, 'req')
    box = os.path.join(d, 'req')

    hook._halted(box, 3, 'emergency stop')
    assert not os.path.exists(os.path.join(box, 'halted.json'))

    try:
        hook._reserve(box, {'tool': 'Read', 'nonce': 'n'})
    except OSError:
        pass
    assert not os.path.exists(os.path.join(box, '1.req.json'))
    assert not os.path.exists(os.path.join(box, '1.req.part'))

    assert hook.run({'hook_event_name': 'PreCompact', 'trigger': 'auto'},
                    _env(tmp_path)) == ('continue', '')
    assert not os.path.exists(os.path.join(box, 'precompact.json'))
