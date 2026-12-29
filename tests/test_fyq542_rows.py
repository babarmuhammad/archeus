"""fyq542: e-stop sentinel kept on a failed clear, redeem refund after a timeout, regressions, red first."""

import os

from archeus.node import local
from archeus.node.local import LocalNode


def test_a_failed_clear_puts_the_sentinel_back(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    LocalNode.engage_estop()
    expected = LocalNode.estop_token()
    real_open = open

    def broken_open(path, *args, **kwargs):
        if os.path.basename(str(path)).startswith('STOP.'):   # the moved-aside sentinel fails to read
            raise OSError('read failed')
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(local, 'open', broken_open, raising=False)
    try:
        LocalNode.clear_estop(expected)
    except OSError:
        pass
    assert LocalNode.estop_token() == expected


def test_b_redeem_keeps_the_code_spent_when_the_writer_times_out(monkeypatch):
    from concurrent.futures import TimeoutError as FutureTimeout
    from types import SimpleNamespace

    from archeus.api import routes

    put_back = []

    def run(command, args, **kwargs):
        raise FutureTimeout()               # the writer may still commit after the wait gives up

    req = SimpleNamespace(
        body={'code': 'c', 'platform': 'web'}, peer=None, headers={},
        run=run,
        api=SimpleNamespace(launch=SimpleNamespace(
            take=lambda code: (0, ('p', 'd', ['observe'], None)),
            put_back=lambda code, hit: put_back.append(hit))))
    monkeypatch.setattr(routes, '_loopback', lambda req: None)
    try:
        routes.launch_redeem(req)
    except FutureTimeout:
        pass
    assert put_back == []


def test_c_check_detail_and_baseline_secrets_are_masked():
    from archeus.core.application import queries
    from archeus.core.homes import Homes

    body = {'checks': [{'name': 'n', 'argv': ['x'], 'files': [], 'result': 'fail',
                        'detail': 'pytest --token=abc failed',
                        'baseline': {'detail': 'base --token=abc'}}]}
    out = queries._public_verification(body, Homes([], [], shorts=lambda _: None, path_flavour='windows'))
    assert 'abc' not in repr(out)


def test_d_deeply_nested_channel_line_is_skipped_not_a_stall(tmp_path):
    from archeus.node.mxc_heartbeat import Channel

    ch = Channel(tmp_path)
    line = b'[' * 5000 + b']' * 5000 + b'\n'        # json.loads raises RecursionError on this
    with open(ch.path, 'wb') as f:
        f.write(line)
    assert ch.read() == []
    assert ch.damaged == 1 and ch.offset == len(line)


def test_e_kill_does_not_send_kill_to_a_pid_recycled_during_the_grace(monkeypatch):
    from claude_sessions import proc

    sent = []
    times = iter([100.0, 200.0])                  # same pid, new process after the TERM grace
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(proc, 'process_create_time', lambda pid: next(times, 200.0))
    monkeypatch.setattr(proc, 'pid_alive', lambda pid: True)
    monkeypatch.setattr(proc, '_signal_pid', lambda pid, sig: sent.append(sig))
    monkeypatch.setattr(proc, '_TERM_GRACE', 0.01)
    assert proc.kill_pid_tree(4242, 100.0) is False
    assert 9 not in sent
