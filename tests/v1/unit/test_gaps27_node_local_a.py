"""T-1963 — probes of `archeus/node/local.py` helpers that the existing node-local files do not
reach: the hook mailbox's request names and answered-pair filter (local.py:1046-1093), `respond`'s
echo (1096-1108), `run_check`'s finite-timeout and argv contract (1390-1431), `_stream`'s timeout
(2302-2378) and the listing record bounds of `_Records` (2389-2415), plus the seed path boundary
(2543-2550). Every OS seam is faked in-process: `subprocess.Popen` records its arguments and never
starts anything; no pipe, socket or container is opened; paths live under tmp_path.

Strict xfails name the source line and the premise they break:
- run_check (local.py:1417) hands any timeout to Popen.wait: NaN, inf and True are not refused,
  although attest._finite refuses them (the house rule, used at local.py:294 and 659).
- _stream (local.py:2313-2347) starts the child before it checks the timeout that arms its kill
  timer, so a non-finite timeout starts a child with no deadline. No current caller passes one.
- run_check (local.py:1412) catches OSError only: an argv holding a NUL byte makes Popen raise
  ValueError, which escapes instead of coming back as the `error` the docstring promises.
"""

import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from archeus.node import local


class _Child:
    def __init__(self, returncode=0, write=b''):
        self.returncode, self.write, self.waited = returncode, write, []

    def wait(self, timeout=None):
        self.waited.append(timeout)
        return self.returncode


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(local, '_ANSWERED', {})


@pytest.fixture
def spawn(monkeypatch):
    rec = SimpleNamespace(calls=[], child=_Child(), killed=[])

    def fake(argv, **kw):
        rec.calls.append((argv, kw))
        if kw.get('stdout') is not None:
            kw['stdout'].write(rec.child.write)
        return rec.child

    monkeypatch.setattr(subprocess, 'Popen', fake)
    monkeypatch.setattr(local.proc, 'kill_tree', lambda child: rec.killed.append(child))
    return rec


@pytest.fixture
def mailbox(monkeypatch, tmp_path):
    box, res = tmp_path / 'req', tmp_path / 'res'
    box.mkdir()
    res.mkdir()
    monkeypatch.setattr(local, 'ExecPaths',
                        lambda execution_id: SimpleNamespace(req=str(box), res=str(res)))
    return SimpleNamespace(box=box, res=res)


# ── the hook mailbox: request names, answered pairs, the answer's echo ──

def test_pending_requests_takes_only_canonical_sequence_names(mailbox):
    for name in ('0.req.json', '1.req.json', '10.req.json', '007.req.json', '².req.json',
                 '3.req.json.bak', 'x.req.json', '4.res.json'):
        (mailbox.box / name).write_text(json.dumps({'nonce': name}), encoding='utf-8')
    got = local.LocalNode.pending_requests('exec-1')
    assert [seq for seq, _body in got] == [0, 1, 10]
    assert got[0][1] == {'nonce': '0.req.json'}


def test_pending_requests_hides_only_pairs_answered_with_the_same_nonce(mailbox):
    (mailbox.box / '1.req.json').write_text(json.dumps({'nonce': 'n1'}))
    (mailbox.res / '1.res.json').write_text(json.dumps({'nonce': 'n1', 'decision': 'allow'}))
    os.utime(mailbox.res / '1.res.json', ns=(0, 0))
    (mailbox.box / '2.req.json').write_text(json.dumps({'nonce': 'n2'}))
    (mailbox.res / '2.res.json').write_text(json.dumps({'nonce': 'stale'}))
    (mailbox.box / '3.req.json').write_text('{not json')
    got = local.LocalNode.pending_requests('exec-1')
    assert got == [(2, {'nonce': 'n2'}), (3, None)]


def test_respond_echoes_the_request_nonce_and_digest(mailbox):
    request = {'nonce': 'n-7', 'tool': 'Bash'}
    local.LocalNode.respond('exec-1', 4, request, 'allow', 'because')
    answer = json.loads((mailbox.res / '4.res.json').read_text(encoding='utf-8'))
    assert answer == {'decision': 'allow', 'reason': 'because', 'nonce': 'n-7',
                      'digest': local.hook.request_digest(request)}


def test_respond_to_an_unreadable_request_echoes_nothing(mailbox):
    local.LocalNode.respond('exec-1', 5, None, 'deny', 'unreadable')
    answer = json.loads((mailbox.res / '5.res.json').read_text(encoding='utf-8'))
    assert answer == {'decision': 'deny', 'reason': 'unreadable', 'nonce': None, 'digest': None}


# ── run_check: the finite timeout, the raw exit code, the bytes it keeps ──

def test_run_check_hands_a_finite_fractional_timeout_to_the_wait_unchanged(spawn, tmp_path):
    spawn.child = _Child(returncode=0)
    local.LocalNode.run_check(str(tmp_path), ['tool'], timeout=2.5,
                              out_path=str(tmp_path / 'o' / 'out.log'))
    assert spawn.child.waited == [2.5]
    assert spawn.killed == []


def test_run_check_reports_a_signal_death_as_its_raw_code(spawn, tmp_path):
    spawn.child = _Child(returncode=-9)
    r = local.LocalNode.run_check(str(tmp_path), ['tool'], timeout=5,
                                  out_path=str(tmp_path / 'out.log'))
    assert (r['exit_code'], r['error'], r['truncated']) == (-9, None, False)


def test_run_check_keeps_output_bytes_exactly_as_written(spawn, tmp_path):
    raw = b'\xff\x00 ok\x1b[31m\r\n'
    spawn.child = _Child(returncode=0, write=raw)
    r = local.LocalNode.run_check(str(tmp_path), ['tool'], timeout=5,
                                  out_path=str(tmp_path / 'out.log'))
    assert r['output'] == raw and r['output_bytes'] == len(raw)


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/local.py:1417 run_check passes an unchecked timeout to child.wait: NaN, inf "
    "and True reach Popen and the wait (CPython turns NaN/inf into ValueError/OverflowError "
    "there, after the child is started); attest._finite refuses them, as local.py:294 and 659 do"))
@pytest.mark.parametrize('timeout', [float('nan'), float('inf'), True], ids=['nan', 'inf', 'true'])
def test_run_check_refuses_a_non_finite_or_bool_timeout_before_spawning(spawn, tmp_path, timeout):
    try:
        local.LocalNode.run_check(str(tmp_path), ['tool'], timeout=timeout,
                                  out_path=str(tmp_path / 'out.log'))
    except Exception:
        pass
    assert spawn.calls == []


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/local.py:1412 run_check catches OSError only: an argv with a NUL byte makes "
    "Popen raise ValueError (CPython), which escapes instead of the `error` the docstring at "
    "1391-1394 promises for a command that could not run; argv_of keeps NUL in arguments"))
def test_run_check_reports_a_nul_in_argv_as_a_run_error(spawn, monkeypatch, tmp_path):
    def refuse(argv, **kw):
        raise ValueError('embedded null byte')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    r = local.LocalNode.run_check(str(tmp_path), ['tool', 'a\x00b'], timeout=5,
                                  out_path=str(tmp_path / 'out.log'))
    assert r['exit_code'] is None and r['error']


# ── _stream: the timeout arms the kill before any child can outlive it ──

class _Sink:
    def feed(self, chunk):
        pass

    def end(self):
        pass

    def abort(self):
        pass


class _Stop(Exception):
    pass


@pytest.mark.xfail(strict=True, reason=(
    "archeus/node/local.py:2313 and 2347 _stream starts the child before threading.Timer takes "
    "its timeout; a NaN or inf timeout starts git with no deadline (Timer's thread dies on the "
    "bad wait), and nothing refuses it first. No current caller passes one (latent)"))
@pytest.mark.parametrize('timeout', [float('nan'), float('inf')], ids=['nan', 'inf'])
def test_store_stream_refuses_a_non_finite_timeout_before_starting_git(monkeypatch, tmp_path,
                                                                       timeout):
    calls = []

    def fake(argv, **kw):
        calls.append(argv)
        raise _Stop()
    monkeypatch.setattr(subprocess, 'Popen', fake)
    try:
        local._stream(['git', 'version'], str(tmp_path), None, None, _Sink(), timeout)
    except BaseException:
        pass
    assert calls == []


# ── listing records: bounded while they arrive, reassembled across chunks ──

class _Collect(local._Records):
    def __init__(self):
        super().__init__()
        self.taken = []

    def take(self, rec):
        self.taken.append(rec)


def test_listing_records_are_reassembled_across_chunks():
    got = _Collect()
    got.feed(b'ab\x00c')
    got.feed(b'd\x00\x00')
    got.end()
    assert got.taken == [b'ab', b'cd', b'']


def test_listing_ending_inside_a_record_is_refused():
    got = _Collect()
    got.feed(b'ab\x00c')
    with pytest.raises(local.StoreError, match='ends inside a record'):
        got.end()


def test_listing_record_past_its_size_is_refused_before_its_nul_arrives(monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_RECORD', 8)
    got = _Collect()
    with pytest.raises(local.StoreError, match='past 8 bytes'):
        got.feed(b'x' * 9)


def test_listing_record_count_and_total_bounds_refuse(monkeypatch):
    monkeypatch.setattr(local, 'SEED_MAX_ENTRIES', 2)
    got = _Collect()
    with pytest.raises(local.StoreError, match='at record 3'):
        got.feed(b'a\x00b\x00c\x00')
    monkeypatch.setattr(local, 'SEED_MAX_ENTRIES', 1)
    monkeypatch.setattr(local, 'SEED_MAX_RECORD', 4)
    with pytest.raises(local.StoreError, match='a listing past 4 bytes'):
        _Collect().feed(b'abcde')


# ── the seed's path bounds: exact edges ──

def test_seed_path_accepts_exactly_the_path_limit_and_refuses_one_more():
    prefix = 10
    local._seed_path('a' * (local.SEED_MAX_PATH - prefix - 1), prefix)
    with pytest.raises(local.StoreError, match='too deep or too long'):
        local._seed_path('a' * (local.SEED_MAX_PATH - prefix), prefix)


def test_seed_path_accepts_the_depth_limit_and_refuses_one_more():
    local._seed_path('/'.join(['d'] * local.SEED_MAX_DEPTH), 0)
    with pytest.raises(local.StoreError, match='too deep or too long'):
        local._seed_path('/'.join(['d'] * (local.SEED_MAX_DEPTH + 1)), 0)
