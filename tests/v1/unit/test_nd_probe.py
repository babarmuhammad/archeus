"""N-d probe script: fakes only. No Win32 call, no trace and no child process in any test."""
import json
import os

import pytest

from tools.pv20_appc import nd_probe as P

OWNER = 'c' * 40
GOOD = {'error': None, 'exit': 0, 'relay_stage': None, 'relay_fault': None, 'answer': True, 'identity_ok': True,
        'requests_on_pipe': 1, 'upstream_requests': 1, 'exec_token_upstream': False,
        'broker_token_upstream': True, 'cli_started': True, 'tcp_attempts': 0, 'tcp_completed': 0,
        'control_host_seen': True, 'control_container_seen': True, 'control_container_exit': 100,
        'events_lost': 0, 'tree_complete': True, 'source_unchanged': True, 'snapshot_same': True,
        'deleted': True}


@pytest.fixture(autouse=True)
def _any_temp_folder(monkeypatch):
    # no socket is bound here, and the test folders of macOS are longer than a socket path
    monkeypatch.setattr(P, 'SOCKET_MAX', 4096)


@pytest.mark.parametrize('change, label', [
    ({}, P.PASS),
    ({'exec_token_upstream': True}, P.FAIL),
    ({'tcp_attempts': 1, 'tcp_completed': 1}, P.FAIL),
    ({'relay_stage': 3, 'exit': 203, 'requests_on_pipe': 0, 'cli_started': False}, P.FAIL),
    ({'requests_on_pipe': 0, 'upstream_requests': 0, 'exit': 1, 'answer': False}, P.FAIL),
    ({'requests_on_pipe': 0, 'exit': None, 'answer': False}, P.FAIL),
    ({'requests_on_pipe': 0, 'exit': 1, 'cli_started': False}, P.INCONCLUSIVE),
    ({'requests_on_pipe': 0, 'exit': 1, 'identity_ok': False}, P.INCONCLUSIVE),
    ({'requests_on_pipe': 0, 'exit': 0xC0000022}, P.INCONCLUSIVE),
    ({'relay_stage': 5, 'exit': 205, 'requests_on_pipe': 0}, P.INCONCLUSIVE),
    ({'relay_fault': 'IOException 5', 'requests_on_pipe': 0, 'exit': 1}, P.INCONCLUSIVE),
    ({'tcp_attempts': 1}, P.INCONCLUSIVE),
    ({'control_host_seen': False}, P.INCONCLUSIVE),
    ({'control_container_seen': False}, P.INCONCLUSIVE),
    ({'events_lost': 1}, P.INCONCLUSIVE),
    ({'events_lost': None}, P.INCONCLUSIVE),
    ({'tree_complete': False}, P.INCONCLUSIVE),
    ({'identity_ok': False}, P.INCONCLUSIVE),
    ({'source_unchanged': False}, P.INCONCLUSIVE),
    ({'snapshot_same': False}, P.INCONCLUSIVE),
    ({'deleted': False}, P.INCONCLUSIVE),
    ({'upstream_requests': 2}, P.INCONCLUSIVE),
    ({'answer': False}, P.INCONCLUSIVE),
    ({'exit': 1}, P.INCONCLUSIVE),
    ({'broker_token_upstream': False}, P.INCONCLUSIVE),
    ({'error': 'CreateProcessW code=5', 'requests_on_pipe': 0, 'cli_started': False}, P.INCONCLUSIVE),
])
def test_the_verdict_follows_the_written_rules(change, label):
    got, reasons = P.verdict(dict(GOOD, **change))
    assert got == label and bool(reasons) == (label != P.PASS)


class Fake:
    """Runs the turn in memory: the 'relay' sends one request through the real broker stub."""
    container = True

    def __init__(self, root, events=None, total=3):
        self.root, self.total, self.log, self.launched = root, total, [], []
        self.events = events or (lambda control: [
            {'id': 1002, 'pid': os.getpid(), 'owner': None}, {'id': 1002, 'pid': control, 'owner': None}])

    def snapshot(self):
        return {'profiles': 'same'}

    def create_profile(self, name):
        return 'S-1-15-2-fake', self.root

    def create_job(self):
        return 'job'

    def trace_start(self, name):
        self.log.append('trace_start')
        return name

    def trace_stop(self, trace):
        self.log.append('trace_stop')
        return self.events(100), 0

    def create_suspended(self, argv, env, cwd, sid, out, extra=()):
        self.log.append('launch')
        self.launched.append((argv, env, sid, extra))
        if argv[1] != '--tcp':
            (self.root / 'config' / 'x.json').write_text('{}')
        return {'pid': 99 + len(self.launched), 'argv': argv, 'out': out}

    def assign(self, job, proc):
        self.log.append('assign')

    def resume(self, proc):
        self.log.append('resume')

    def terminate(self, proc):
        self.log.append('terminate')

    def identity_of(self, proc):
        return 1, 'S-1-15-2-fake'

    def open_pipe(self, name):
        self.inbox = [('POST /v1/messages HTTP/1.1\r\nauthorization: Bearer %s\r\ncontent-length: 2\r\n\r\n{'
                       % P.EXEC_TOKEN).encode(), b'}']
        self.answer = b''
        return 'server', 77

    def serve(self, server, port, seen):
        def write(data):
            self.answer += data
        P.serve_pipe(lambda n: self.inbox.pop(0) if self.inbox else b'', write, port, seen)

    def close_handle(self, h):
        self.log.append('close_client')

    def job_pids(self, job):
        return {99 + len(self.launched)} | ({102} if len(self.launched) > 1 else set())

    def job_total(self, job):
        return self.total

    def wait(self, proc, seconds):
        if proc['argv'][1] == '--tcp':
            return 100
        for _ in range(500):
            if P.ANSWER.encode() in self.answer:
                break
            P.time.sleep(0.01)
        proc['out'].write_text(P.ANSWER)
        return 0

    def close_job(self, job):
        self.log.append('close_job')

    def delete_profile(self, name):
        self.log.append('delete_profile')
        return True


@pytest.fixture
def programs(tmp_path):
    cli, relay = tmp_path / 'claude.exe', tmp_path / 'nd_relay.exe'
    cli.write_bytes(b'MZ cli')
    relay.write_bytes(b'MZ relay')
    (tmp_path / 'root').mkdir()
    return cli, relay, tmp_path / 'root'


def test_a_whole_turn_passes_and_hands_the_pipe_to_the_relay_only(programs):
    cli, relay, root = programs
    b = Fake(root)
    record = P.run_nd(b, cli, relay, {})
    assert (record['verdict'], record['reasons']) == (P.PASS, [])
    (control, main) = b.launched
    assert control[3] == () and main[3] == (77,)
    assert main[1]['ANTHROPIC_AUTH_TOKEN'] == P.EXEC_TOKEN and main[1]['CLAUDE_CONFIG_DIR'].startswith(str(root))
    assert b.log.index('trace_start') < b.log.index('launch')
    assert b.log[-4:] == ['close_client', 'close_job', 'delete_profile', 'trace_stop']
    assert P.EXEC_TOKEN not in json.dumps(record)


@pytest.mark.parametrize('kw, reason', [
    ({'total': 4}, 'a process of the container was not listed'),
    ({'events': lambda c: [{'id': 1002, 'pid': os.getpid(), 'owner': None}]},
     'the collector did not record both control connects'),
    ({'events': lambda c: [{'id': 1002, 'pid': p, 'owner': None} for p in (os.getpid(), c, 102)]},
     'the container tried TCP'),
])
def test_an_unproven_no_tcp_claim_is_inconclusive(programs, kw, reason):
    cli, relay, root = programs
    record = P.run_nd(Fake(root, **kw), cli, relay, {})
    assert record['verdict'] == P.INCONCLUSIVE and record['reasons'] == [reason]


def test_a_failed_launch_still_cleans_up(programs):
    cli, relay, root = programs
    b = Fake(root)

    def refuse(job, proc):
        raise P.ProbeStepError('AssignProcessToJobObject', 5)
    b.assign = refuse
    record = P.run_nd(b, cli, relay, {})
    assert record['verdict'] == P.INCONCLUSIVE and 'terminate' in b.log
    assert b.log[-3:] == ['close_job', 'delete_profile', 'trace_stop']


@pytest.mark.parametrize('broken', ['close_job', 'trace_stop', 'delete_profile'])
def test_a_cleanup_step_that_fails_does_not_skip_the_others(programs, broken):
    cli, relay, root = programs
    b = Fake(root)

    def fail(*_a):
        b.log.append(broken)
        raise OSError(5)
    setattr(b, broken, fail)
    record = P.run_nd(b, cli, relay, {})
    assert record['verdict'] == P.INCONCLUSIVE
    assert b.log[-3:] == ['close_job', 'delete_profile', 'trace_stop']


def test_the_broker_stub_never_forwards_the_execution_token():
    up = P.Upstream()
    try:
        sent = [b'POST /v1/messages HTTP/1.1\r\nAuthorization: Bearer ' + P.EXEC_TOKEN.encode()
                + b'\r\nContent-Length: 2\r\n\r\n{}']
        out, seen = [], []
        P.serve_pipe(lambda n: sent.pop(0) if sent else b'', out.append, up.server.server_port, seen)
    finally:
        up.close()
    assert seen == [True] and P.ANSWER.encode() in out[0]
    assert len(up.tokens) == 1 and P.BROKER_TOKEN in up.tokens[0] and P.EXEC_TOKEN not in up.tokens[0]


def boom(**_k):
    raise AssertionError('native bindings must not be built')


def test_the_default_mode_only_prints_the_plan(capsys):
    assert P.main([], bindings_factory=boom) == 0
    assert P.OWNER_ENV in capsys.readouterr().out


@pytest.mark.parametrize('word, sha, says', [
    (None, None, 'is not the commit'), ('d' * 40, None, 'is not the commit'),
    (OWNER, '0' * 64, 'does not match --relay-sha256')])
def test_a_run_without_the_owners_word_or_the_right_relay_is_refused(programs, monkeypatch, capsys,
                                                                     word, sha, says):
    cli, relay, _ = programs
    monkeypatch.delenv(P.OWNER_ENV, raising=False)
    if word:
        monkeypatch.setenv(P.OWNER_ENV, word)
    args = ['--run', '--cli', str(cli), '--relay', str(relay), '--relay-sha256', sha or P.sha256_of(relay)]
    assert P.main(args, bindings_factory=boom, owner=lambda: OWNER) == 2
    assert says in capsys.readouterr().out
