"""The relay beside the CLI (archeus/node/relay/relay.cs) and its build on this PC
(archeus/node/relay_build.py). The relay is compiled here with relay_harness.cs, so that its
own code runs over standard input and output against the real `Channel`."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import pytest

from archeus.node import pipe_channel as P
from archeus.node import relay_build as R
from archeus.node.isolation import IsolationUnavailable
from v1.unit.test_broker_gaps import Resp, broker, issued, request

WAIT = 30
HERE = os.path.dirname(os.path.abspath(__file__))
CHILD = os.path.join(HERE, 'relay_child.py')
needs_compiler = pytest.mark.skipif(
    not sys.platform.startswith('win'),
    reason="the relay is built with the compiler that comes with Windows")


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / 'home'
    path.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(path))
    return path


def refused(reason):
    class Check:
        def __enter__(self):
            self.ctx = pytest.raises(IsolationUnavailable)
            self.info = self.ctx.__enter__()
            return self

        def __exit__(self, *exc):
            out = self.ctx.__exit__(*exc)
            assert self.info.value.reason == reason, self.info.value
            assert self.info.value.detail
            return out
    return Check()


def built(home):
    return [p for p in (home / 'runtime').iterdir()] if (home / 'runtime').exists() else []


# ── the build ──

def test_the_source_is_the_one_the_constant_names():
    with open(R.SOURCE, 'rb') as f:
        assert hashlib.sha256(f.read()).hexdigest() == R.SOURCE_SHA256


def test_a_source_with_one_changed_byte_is_refused(home, tmp_path, monkeypatch):
    with open(R.SOURCE, 'rb') as f:
        data = bytearray(f.read())
    data[10] ^= 1
    changed = tmp_path / 'relay.cs'
    changed.write_bytes(data)
    monkeypatch.setattr(R, 'SOURCE', str(changed))
    with refused('relay_source'):
        R.relay_program()
    assert not built(home)


def test_a_missing_compiler_refuses_and_path_is_not_asked(home, tmp_path, monkeypatch):
    (tmp_path / 'csc.exe').write_bytes(b'not this one')
    monkeypatch.setenv('PATH', str(tmp_path))
    monkeypatch.setenv('SystemRoot', str(tmp_path))
    monkeypatch.setattr(R, '_windows_dir', lambda: str(tmp_path / 'nowhere'))
    with refused('relay_compiler'):
        R.relay_program()
    assert not built(home)


@needs_compiler
def test_the_compiler_is_given_an_environment_of_its_own(home, monkeypatch):
    ran, run = [], subprocess.run
    monkeypatch.setattr(subprocess, 'run', lambda cmd, **kw: ran.append(kw) or run(cmd, **kw))
    monkeypatch.setenv('LIB', str(home))
    R.relay_program()
    assert sorted(ran[0]['env']) == ['SystemRoot', 'TEMP', 'TMP']


@needs_compiler
def test_the_program_is_built_once_and_checked_before_every_use(home, monkeypatch):
    monkeypatch.setenv('SystemRoot', str(home))         # not where the compiler is looked for
    exe = R.relay_program()
    assert os.path.isfile(exe) and os.path.dirname(os.path.dirname(exe)) == str(home / 'runtime')
    monkeypatch.setattr(R, '_compile', lambda *a: pytest.fail('built again'))
    assert R.relay_program() == exe
    with open(exe, 'ab') as f:
        f.write(b'\0')
    with refused('relay_program'):
        R.relay_program()


@needs_compiler
@pytest.mark.parametrize('added', ['relay.exe.config', 'other'])
def test_a_built_folder_holding_anything_else_is_refused(home, added):
    exe = R.relay_program()
    with open(os.path.join(os.path.dirname(exe), added), 'wb') as f:
        f.write(b'<configuration/>')
    with refused('relay_program'):
        R.relay_program()


@needs_compiler
def test_a_build_without_its_record_is_refused_and_not_written_over(home):
    exe = R.relay_program()
    os.remove(exe + '.sha256')
    with refused('relay_program'):
        R.relay_program()
    assert os.listdir(os.path.dirname(exe)) == [os.path.basename(exe)]


@needs_compiler
def test_a_failed_build_leaves_nothing_behind(home, tmp_path, monkeypatch):
    broken = tmp_path / 'relay.cs'
    broken.write_bytes(b'not C#')
    monkeypatch.setattr(R, 'SOURCE', str(broken))
    monkeypatch.setattr(R, 'SOURCE_SHA256', hashlib.sha256(b'not C#').hexdigest())
    with refused('relay_build'):
        R.relay_program()
    assert not built(home)


@needs_compiler
def test_two_builds_at_once_leave_one_whole_program(home, monkeypatch):
    both = threading.Barrier(2, timeout=WAIT)
    compiled = R._compile

    def compile_then_wait(*args):
        compiled(*args)
        both.wait()                     # both have a program before either moves it into place
    monkeypatch.setattr(R, '_compile', compile_then_wait)
    got, failed = [], []

    def go():
        try:
            got.append(R.relay_program())
        except Exception as err:
            failed.append(err)
    threads = [threading.Thread(target=go) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(WAIT * 2)
    assert not failed and len(got) == 2 and got[0] == got[1]
    assert [p.name for p in built(home)] == [os.path.basename(os.path.dirname(got[0]))]
    assert R.relay_program() == got[0]


# ── the relay, over standard input and output ──

@pytest.fixture(scope='module')
def harness():
    folder = tempfile.mkdtemp()
    exe = os.path.join(folder, 'harness.exe')
    r = subprocess.run([R.compiler(), '-nologo', '-optimize+', '-main:Harness', '-out:' + exe,
                        R.SOURCE, os.path.join(HERE, 'relay_harness.cs')],
                       capture_output=True, text=True, errors='replace', timeout=120)
    assert r.returncode == 0, r.stdout
    yield exe
    shutil.rmtree(folder, ignore_errors=True)


class Stream:
    """The pipe's server end, as `Channel` holds it, over the relay's standard streams."""

    def __init__(self, proc):
        self.proc = proc

    def read(self, n):
        return os.read(self.proc.stdout.fileno(), n)

    def write(self, data):
        view = memoryview(data)
        while view:
            view = view[os.write(self.proc.stdin.fileno(), view):]

    def close(self):
        self.proc.stdin.close()


@pytest.fixture
def relay(harness):
    """start(*child arguments) -> the relay process; its stderr is what the child says."""
    procs, folders = [], []

    def start(*args, serve=None, streams=8, env=None):
        folder = tempfile.mkdtemp()     # short: a socket path holds about 107 bytes
        folders.append(folder)
        proc = subprocess.Popen(
            [harness, os.path.join(folder, 's'), sys.executable, CHILD, *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0,
            env=env)
        procs.append(proc)
        proc.said = []
        proc.listener = threading.Thread(
            target=lambda: proc.said.extend(iter(proc.stderr.readline, b'')), daemon=True)
        proc.listener.start()
        if serve:
            proc.channel = P.Channel(Stream(proc), serve, streams=streams,
                                     request_bytes=1 << 24, write_s=WAIT, read_s=WAIT)
            proc.core = threading.Thread(target=proc.channel.run, daemon=True)
            proc.core.start()
        return proc
    yield start
    for proc in procs:
        if proc.poll() is None:
            # the child ends by itself once its connections are cut
            if not proc.stdin.closed:
                proc.stdin.close()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(proc.pid)],
                               capture_output=True, timeout=30)
                proc.wait(10)
        if hasattr(proc, 'channel'):
            proc.channel.close()
            proc.core.join(WAIT)
        for f in (proc.stdin, proc.stdout, proc.stderr):
            f.close()
    for folder in folders:
        shutil.rmtree(folder, ignore_errors=True)


def both_opened(proc):
    """Reads what the relay sends, with no `Channel`, until both of its requests are in."""
    got, opened = b'', 0
    while opened < 2:
        got += os.read(proc.stdout.fileno(), 65536)
        while len(got) >= P.HEADER.size:
            kind, _, size = P.HEADER.unpack(got[:P.HEADER.size])
            opened += kind == P.OPEN
            got = got[P.HEADER.size + size:]


def reports(proc, code=0, wait=WAIT):
    assert proc.wait(wait) == code, proc.said
    proc.listener.join(WAIT)
    return {d['name']: d for d in map(json.loads, proc.said)}


def whole(data):
    return {'how': 'eof', 'bytes': len(data), 'sha': hashlib.sha256(data).hexdigest()}


def assert_whole(report, data):
    assert {k: report[k] for k in ('how', 'bytes', 'sha')} == whole(data)


def read_request(rfile):
    word, size = rfile.readline().split()
    body = rfile.read(int(size))
    assert body == word[:1] * int(size)
    return word.decode()


@needs_compiler
def test_two_requests_side_by_side_come_back_unmixed(relay):
    both = threading.Barrier(2, timeout=WAIT)

    def serve(rfile, write, abort):
        word = read_request(rfile)
        both.wait()
        for _ in range(50):
            write(word.encode() * 1000)
    got = reports(relay('two', serve=serve))
    assert_whole(got['a'], b'aaaa' * 50000)
    assert_whole(got['b'], b'bbbb' * 50000)


@needs_compiler
def test_several_megabytes_cross_in_both_directions(relay):
    answer = os.urandom(5 << 20)

    def serve(rfile, write, abort):
        read_request(rfile)             # 5 MB, checked byte for byte
        write(answer)
    assert_whole(reports(relay('one', 'big', str(5 << 20), serve=serve))['one'], answer)


@needs_compiler
def test_more_connections_than_the_wire_takes_wait_their_turn(relay):
    now, most, lock = [0], [0], threading.Lock()

    def serve(rfile, write, abort):
        read_request(rfile)
        with lock:
            now[0] += 1
            most[0] = max(most[0], now[0])
        time.sleep(0.2)
        write(b'ok')
        with lock:
            now[0] -= 1
    got = reports(relay('many', '20', serve=serve))
    assert len(got) == 20 and most[0] == 8
    for r in got.values():
        assert_whole(r, b'ok')


@needs_compiler
@pytest.mark.parametrize('how', ['abort', 'pipe', 'killed', 'half-closed'])
def test_a_cut_in_the_middle_is_a_broken_connection(relay, how):
    """No length is announced, so only the way the connection ends tells."""
    go = threading.Event()

    def serve(rfile, write, abort):
        read_request(rfile)
        write(b'first')
        assert go.wait(WAIT)
        if how in ('abort', 'half-closed'):
            abort()
        elif how == 'pipe':
            proc.channel.close()
        else:
            proc.kill()
            proc.wait(WAIT)
    # a CLI that has said it sends no more leaves nothing of the relay waiting on its socket
    proc = relay('midway', *[how] * (how == 'half-closed'), serve=serve)
    deadline = time.monotonic() + WAIT
    while not proc.said and time.monotonic() < deadline:
        time.sleep(0.01)
    go.set()
    got = reports(proc, code=1 if how == 'killed' else 0)     # the child outlives a killed relay
    assert got['head']['seen'] and got['rest']['how'] == 'broken'


@needs_compiler
def test_the_pipes_end_cuts_every_open_connection(relay):
    waiting = threading.Semaphore(0)

    def serve(rfile, write, abort):
        read_request(rfile)
        waiting.release()
        time.sleep(2)
    proc = relay('two', serve=serve)
    assert waiting.acquire(timeout=WAIT) and waiting.acquire(timeout=WAIT)
    proc.stdin.close()
    got = reports(proc)
    assert got['a']['how'] == got['b']['how'] == 'broken'


@needs_compiler
@pytest.mark.parametrize('frame', [(9, 1, b''), (P.OPEN, 1, b''), (P.DATA, 9, b'x'),
                                   (P.END, 1, b'x'), (P.DATA, 1, b''),
                                   (P.DATA, 1, b'x' * (P.MAX_FRAME + 1))])
def test_bytes_that_are_no_frame_end_the_pipe_and_cut_all(relay, frame):
    proc = relay('two')
    both_opened(proc)
    kind, sid, payload = frame
    try:
        Stream(proc).write(P.HEADER.pack(kind, sid, len(payload)) + payload)
    except OSError:
        pass                            # it need not take all of what is no frame
    ended = reports(proc)
    assert ended['a']['how'] == ended['b']['how'] == 'broken'


@needs_compiler
def test_connections_beyond_the_bound_wait_until_one_ends(relay):
    def serve(rfile, write, abort):
        read_request(rfile)
        write(b'ok')
    got = reports(relay('crowd', serve=serve))
    assert got['early']['answered'] is False
    assert_whole(got['late'], b'ok')


@needs_compiler
def test_an_upstream_cut_without_a_length_is_not_a_complete_answer(relay):
    class Breaks(Resp):
        def read1(self, n):
            if self._c:
                return self._c.pop(0)
            raise OSError('gone')
    b, _ = broker(send=lambda *a: Breaks(chunks=(b'data: half',)))
    _, token, _ = issued(b)
    raw = request(token=token).read()

    def serve(rfile, write, abort):
        read_request(rfile)
        import io
        b.serve(io.BytesIO(raw), write, 'archeus.x', abort=abort)
    got = reports(relay('one', 'word', '1', serve=serve))['one']
    assert got['how'] == 'broken'


@needs_compiler
def test_a_connection_nobody_reads_is_cut_and_holds_up_no_other(relay):
    over = threading.Event()

    def serve(rfile, write, abort):
        word = read_request(rfile)
        if word == 'flood':
            try:
                for _ in range(512):        # 32 MiB, more than one connection may hold
                    write(b'x' * 65536)
            finally:
                over.set()
        else:
            if word == 'after':             # the flood is all sent, or was cut
                assert over.wait(WAIT)
            write(b'ok')
    got = reports(relay('slow', serve=serve))
    assert_whole(got['quick'], b'ok')
    assert got['slow']['how'] == 'broken' and got['slow']['bytes'] < 32 << 20


@needs_compiler
def test_a_cli_that_closes_is_told_to_core(relay):
    stopped = threading.Event()

    def serve(rfile, write, abort):
        if read_request(rfile) != 'forever':
            assert stopped.wait(WAIT)       # Core is told while the CLI is still running
            return write(b'ok')
        try:
            while True:
                write(b'x' * 1000)
                time.sleep(0.005)
        except OSError:
            stopped.set()
            raise
    got = reports(relay('gives-up', serve=serve))
    assert_whole(got['after'], b'ok')
    assert stopped.wait(WAIT)


@needs_compiler
def test_the_cli_does_not_hold_the_handle(relay):
    proc = relay('handles')
    out = b''.join(iter(lambda: os.read(proc.stdout.fileno(), 65536), b''))
    assert reports(proc)['handles']['reads'] is False and out == b''


@needs_compiler
def test_the_exit_code_and_the_arguments_come_through(relay):
    args = ['two words', 'a"quote', 'ends\\', '', 'back\\"slash']
    got = reports(relay('exit', '37', *args), code=37)
    assert got['args']['args'] == args


@needs_compiler
def test_stress_of_closes_leaves_every_place_free(relay):
    """A stress run, not proof that the relay waits before it reads: with that line taken out it
    has passed every time. It shows that the relay still serves after thousands of closes. The
    evidence for the wait is `test_control_a_plain_receive_misses_closes`."""
    def serve(rfile, write, abort):
        read_request(rfile)
        write(b'ok')
    proc = relay('quick-closes', '8', serve=serve)        # seconds of closes, not a count
    assert_whole(reports(proc, wait=4 * WAIT)['late'], b'ok')


@pytest.mark.skipif(not os.environ.get('ARCHEUS_SOCKET_CONTROL'),
                    reason='a measurement of Windows, about a minute: set ARCHEUS_SOCKET_CONTROL')
@needs_compiler
def test_control_a_plain_receive_misses_closes(tmp_path):
    exe = str(tmp_path / 'control.exe')
    r = subprocess.run([R.compiler(), '-nologo', '-out:' + exe,
                        os.path.join(HERE, 'relay_close_control.cs')],
                       capture_output=True, text=True, errors='replace', timeout=120)
    assert r.returncode == 0, r.stdout
    got = {}
    for how in ('plain', 'poll'):
        folder = tempfile.mkdtemp()
        try:
            r = subprocess.run([exe, os.path.join(folder, 's'), how, '30'], capture_output=True,
                               text=True, timeout=90)
            got[how] = [int(n) for n in r.stdout.split()]         # closes, never returned
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    print('closes, receives that never returned:', got)
    assert got['plain'][1] > 0 and got['poll'][1] == 0, got


@needs_compiler
def test_a_reader_that_keeps_up_gets_more_than_one_connection_may_hold(relay):
    def serve(rfile, write, abort):
        read_request(rfile)
        for _ in range(20):             # 20 MiB, never much of it unread
            write(b'x' * (1 << 20))
            time.sleep(0.05)
    assert_whole(reports(relay('one', 'long', '1', serve=serve))['one'], b'x' * (20 << 20))


@needs_compiler
def test_a_request_the_cli_has_finished_sending_ends_for_core_too(relay):
    seen = []

    def serve(rfile, write, abort):
        seen.append(rfile.read())       # all of it: nothing here counts the bytes
        write(b'ok')
    assert_whole(reports(relay('sent-all', serve=serve))['one'], b'ok')
    assert seen == [b'word 3\nwww']


@needs_compiler
def test_core_learns_of_the_pipes_end_while_the_cli_still_runs(relay):
    proc = relay('stays')
    both_opened(proc)
    Stream(proc).write(P.HEADER.pack(9, 1, 0))
    since = time.monotonic()
    while os.read(proc.stdout.fileno(), 65536):
        pass
    assert time.monotonic() - since < 4     # the child stays for 8 s
    assert reports(proc)['a']['how'] == 'broken'


@needs_compiler
def test_names_in_the_environment_that_differ_only_in_case_do_not_stop_the_start(relay):
    env = dict(os.environ, Path=os.environ['PATH'])
    assert {'PATH', 'Path'} <= set(env)
    assert reports(relay('exit', '7', env=env), code=7)['args']


@needs_compiler
@pytest.mark.parametrize('program', ['bare', 'relative', 'batch', 'rootless'])
def test_only_a_full_path_to_a_program_is_started(harness, tmp_path, program):
    mark = tmp_path / 'started'
    batch = tmp_path / 'child.cmd'
    batch.write_text('echo 1 > "%s"\n' % mark)
    cmd = os.path.join(os.environ['SystemRoot'], 'System32', 'cmd.exe')
    command = {'bare': ['cmd.exe', '/c', str(batch)],
               'relative': [os.path.relpath(cmd, os.path.splitdrive(cmd)[0] + os.sep),
                            '/c', str(batch)],
               'rootless': [os.path.splitdrive(cmd)[1], '/c', str(batch)],
               'batch': [str(batch)]}[program]
    folder = tempfile.mkdtemp()
    try:
        r = subprocess.run([harness, os.path.join(folder, 's'), *command], input=b'',
                           cwd=os.path.splitdrive(cmd)[0] + os.sep, capture_output=True,
                           timeout=WAIT)
        assert r.returncode == 250 and not mark.exists() and not os.listdir(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@needs_compiler
def test_the_program_ends_while_its_write_to_core_is_still_waiting(relay):
    proc = relay('leaves')              # nobody reads what the relay writes
    assert reports(proc, code=5)['leaving']


@needs_compiler
@pytest.mark.parametrize('which', ['hStdInput', 'hStdOutput', 'hStdError'])
def test_the_built_program_takes_no_standard_handle_for_its_pipe(home, tmp_path, which):
    """The CLI gets those. The handle here is NUL: a pipe is never put there."""
    import msvcrt
    exe, mark = R.relay_program(), tmp_path / 'started'
    folder = tempfile.mkdtemp()
    try:
        with open(os.devnull, 'r+b') as nothing:
            handle = msvcrt.get_osfhandle(nothing.fileno())
            os.set_handle_inheritable(handle, True)
            info = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESTDHANDLES,
                                          lpAttributeList={'handle_list': [handle]},
                                          **{which: handle})
            proc = subprocess.run(
                [exe, str(handle), os.path.join(folder, 's'), sys.executable, '-c',
                 'open(%r, "w")' % str(mark)], startupinfo=info, timeout=WAIT)
        assert proc.returncode == 250 and not mark.exists()
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@needs_compiler
def test_the_built_program_starts_nothing_without_its_pipe(home, tmp_path):
    mark = tmp_path / 'started'
    r = subprocess.run(
        [R.relay_program(), '0', os.path.join(str(tmp_path), 's'), sys.executable, '-c',
         'open(%r, "w")' % str(mark)], capture_output=True, timeout=WAIT)
    assert r.returncode == 250 and not mark.exists()
