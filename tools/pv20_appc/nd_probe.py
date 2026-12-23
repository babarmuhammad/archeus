"""N-d probe: the Claude CLI completes one request from inside an AppContainer without TCP.

Path: CLI -> AF_UNIX socket file -> relay in the container -> a pipe handle Core (here: the
probe) opened and handed down -> broker stub -> upstream stub on the host. Rules: section 6 of
docs/research/2026-12-adr0054-native-probe-rules.md. Default mode prints the plan. --control runs
the same code with no container, to prove the harness. --run is the native path and needs the
commit hash of the rules doc in ARCHEUS_ND_OWNER_OK.
"""
import argparse
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

from tools.pv20_appc.nd0_probe import (DOC, FAIL, INCONCLUSIVE, PASS, REDIRECT_DIRS, ProbeStepError,
                                       child_env, free_closed_port, owner_commit, sha256_of,
                                       source_intact, stage_cli, write_record)

PROFILE_PREFIX = 'archeus.probe.nd.'
OWNER_ENV = 'ARCHEUS_ND_OWNER_OK'
TIMEOUT_S = 120
POLL_S = 0.02
SOCKET_MAX = 107                # sun_path is 108 bytes with its terminator
EXEC_TOKEN = 'nd-synthetic-exec-token'
BROKER_TOKEN = 'nd-synthetic-broker-token'
ANSWER = 'ND-STUB-ANSWER-7'
RELAY_STAGE = re.compile(r'relay stage (\d) (.*)')
RELAY_FAULT = re.compile(r'relay fault (.*)')
NO_WINDOW = 0x08000000


def plan(cli, relay):
    return ['profile: %s<random>, zero capability SIDs; kill-on-close job' % PROFILE_PREFIX,
            'collector: ETW Microsoft-Windows-TCPIP, started first, stopped last',
            'control 1: a connect by the probe itself; control 2: one by the relay in the container',
            'relay: %s, bound to an AF_UNIX file, given one pipe handle the probe opened' % relay,
            'child of the relay: a copy of %s -p hi, wait %ss' % (cli, TIMEOUT_S),
            'broker stub swaps the token; upstream stub on 127.0.0.1 answers a fixed text',
            'cleanup in finally: job, profile, trace; snapshot before and after',
            'native path only with --run and %s set to the probe-rules doc commit' % OWNER_ENV]


def verdict(o):
    """(label, reasons). A FAIL names a transport fact; anything unproven is INCONCLUSIVE."""
    fails, unknown = [], []
    if o['exec_token_upstream']:
        fails.append('the upstream received the credential of the execution')
    if o['tcp_completed']:
        fails.append('the container completed a TCP connection')
    if o['relay_stage'] in (2, 3, 4):
        fails.append('the relay could not open its socket file (stage %d)' % o['relay_stage'])
    elif o['relay_stage'] is not None:
        unknown.append('the relay failed before or after its socket (stage %d)' % o['relay_stage'])
    elif o['exit'] is not None and o['exit'] >= 0xC0000000:
        unknown.append('a child could not start')
    elif o['relay_fault'] and not o['requests_on_pipe']:
        unknown.append('the relay failed while it served the CLI')
    elif not o['requests_on_pipe']:
        (fails if o['cli_started'] and o['identity_ok'] else unknown).append('no request reached the pipe')
    if o['error']:
        unknown.append('step %s' % o['error'])
    if not o['identity_ok']:
        unknown.append('the container identity was not observed')
    if not (o['control_host_seen'] and o['control_container_seen']):
        unknown.append('the collector did not record both control connects')
    if o['events_lost'] != 0:
        unknown.append('the collector lost events')
    if not o['tree_complete']:
        unknown.append('a process of the container was not listed')
    if o['tcp_attempts'] and not o['tcp_completed']:
        unknown.append('the container tried TCP')
    if not o['source_unchanged'] or not o['snapshot_same'] or not o['deleted']:
        unknown.append('cleanup')
    if o['requests_on_pipe'] and not (o['exit'] == 0 and o['answer'] and o['upstream_requests'] == 1
                                      and o['broker_token_upstream']):
        unknown.append('the request reached the pipe but the turn did not finish as specified')
    if fails:
        return FAIL, fails + unknown
    return (INCONCLUSIVE, unknown) if unknown else (PASS, [])


def answer_stream():
    def ev(name, **data):
        return 'event: %s\ndata: %s\n\n' % (name, json.dumps(dict(data, type=name)))
    return (ev('message_start', message={
        'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': 'stub', 'content': [],
        'stop_reason': None, 'stop_sequence': None, 'usage': {'input_tokens': 1, 'output_tokens': 1}})
        + ev('content_block_start', index=0, content_block={'type': 'text', 'text': ''})
        + ev('content_block_delta', index=0, delta={'type': 'text_delta', 'text': ANSWER})
        + ev('content_block_stop', index=0)
        + ev('message_delta', delta={'stop_reason': 'end_turn', 'stop_sequence': None},
             usage={'output_tokens': 3})
        + ev('message_stop')).encode()


class Upstream:
    """The provider stand-in: counts requests and notes which synthetic token each carried."""

    def __init__(self):
        self.tokens = []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers['content-length']))
                outer.tokens.append(' '.join(v for _, v in self.headers.items()))
                body = answer_stream()
                self.send_response(200)
                self.send_header('content-type', 'text/event-stream')
                self.send_header('content-length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def split_request(buf):
    """(path, body) once *buf* holds a whole request, else None."""
    head, sep, body = buf.partition(b'\r\n\r\n')
    size = re.search(rb'(?im)^content-length: *(\d+)\r?$', head)
    if not sep or len(body) < int(size.group(1) if size else 0):
        return None
    return head.split(b' ')[1].decode('ascii'), body


def serve_pipe(read, write, upstream_port, seen):
    """The broker stand-in: one request from the pipe, the same body upstream, broker token only."""
    buf = b''
    while split_request(buf) is None:
        chunk = read(65536)
        if not chunk:
            return
        buf += chunk
    seen.append(EXEC_TOKEN.encode() in buf)
    path, body = split_request(buf)
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (upstream_port, path), data=body, headers={
        'content-type': 'application/json', 'authorization': 'Bearer ' + BROKER_TOKEN})
    with urllib.request.urlopen(req, timeout=30) as resp:
        out = resp.read()
    write(b'HTTP/1.1 200 OK\r\ncontent-type: text/event-stream\r\ncontent-length: %d\r\n'
          b'connection: close\r\n\r\n' % len(out) + out)


def launch(b, job, argv, env, cwd, sid, out, extra=()):
    proc = b.create_suspended(argv, env, cwd, sid, out, extra=extra)
    try:
        b.assign(job, proc)
        b.resume(proc)
    except BaseException:
        b.terminate(proc)
        raise
    return proc


def wait_tree(b, job, proc, pids, limit):
    end = time.monotonic() + limit
    code = None
    while code is None and time.monotonic() < end:
        pids.update(b.job_pids(job))
        code = b.wait(proc, POLL_S)
    pids.update(b.job_pids(job))
    return code


def run_nd(b, cli, relay, record, keep_dir=None):
    name = PROFILE_PREFIX + secrets.token_hex(6)
    record.update(probe='N-d', profile=name, container=b.container)
    o = {'error': None, 'exit': None, 'relay_stage': None, 'relay_fault': None, 'answer': False, 'identity_ok': False,
         'requests_on_pipe': 0, 'upstream_requests': 0, 'exec_token_upstream': False,
         'broker_token_upstream': False, 'cli_started': False, 'tcp_attempts': 0, 'tcp_completed': 0,
         'control_host_seen': False, 'control_container_seen': False, 'control_container_exit': None,
         'events_lost': None, 'tree_complete': False, 'source_unchanged': False,
         'snapshot_same': False, 'deleted': False}
    before = b.snapshot()
    root = job = trace = events = None
    staged, seen, tree, control_pid = [], [], set(), None
    upstream, listener = Upstream(), socket.create_server(('127.0.0.1', 0))
    try:
        sid, root = b.create_profile(name)
        for sub in REDIRECT_DIRS:
            os.makedirs(str(root / sub), exist_ok=True)
        sock = root / 'r.sock'
        if len(str(sock).encode()) > SOCKET_MAX:
            raise ProbeStepError('socket path too long', len(str(sock).encode()))
        staged = [stage_cli(p, root / 'bin') for p in (relay, cli)]
        env = dict(child_env(root, free_closed_port()), ANTHROPIC_AUTH_TOKEN=EXEC_TOKEN)
        job = b.create_job()
        trace = b.trace_start(name)
        port = listener.getsockname()[1]
        socket.create_connection(('127.0.0.1', port), 5).close()

        proc = launch(b, job, [staged[0]['path'], '--tcp', str(port)], env, root / 'tmp', sid,
                      root / 'control.out')
        control_pid = proc['pid']
        o['control_container_exit'] = wait_tree(b, job, proc, set(), 40)

        server, client = b.open_pipe(name)
        broker = threading.Thread(target=b.serve, args=(server, upstream.server.server_port, seen),
                                  daemon=True)
        broker.start()
        try:
            argv = [staged[0]['path'], str(client), str(sock), staged[1]['path'], '-p', 'hi',
                    '--debug-file', str(root / 'tmp' / 'debug.log')]
            t0 = time.monotonic()
            proc = launch(b, job, argv, env, root / 'tmp', sid, root / 'run.out', extra=(client,))
        finally:
            b.close_handle(client)      # from here the relay holds the only client end
        tree.add(proc['pid'])
        o['identity_ok'] = b.identity_of(proc) == ((1, sid) if b.container else (0, ''))
        o['exit'] = wait_tree(b, job, proc, tree, TIMEOUT_S)
        record['seconds'] = round(time.monotonic() - t0, 1)
        tree.discard(control_pid)
        # TotalProcesses counts every process the job ever held: a missed one cannot hide
        o['tree_complete'] = b.job_total(job) == len(tree) + 1
        record['processes'] = len(tree)
        broker.join(5)
        out = (root / 'run.out').read_text(errors='replace')
        o['answer'] = ANSWER in out
        stage = RELAY_STAGE.search(out)
        o['relay_stage'] = int(stage.group(1)) if stage else None
        fault = RELAY_FAULT.search(out)
        o['relay_fault'] = fault.group(1).strip() if fault else None
        record['relay_error'] = stage.group(2).strip() if stage else None
        o['cli_started'] = any((root / 'config').iterdir())
    except ProbeStepError as err:
        o['error'] = '%s code=%s' % (err.step, err.code)
    finally:
        def step(what, call):           # one failed step must not skip the next ones
            try:
                return call()
            except Exception as exc:
                o['error'] = o['error'] or '%s %s' % (what, type(exc).__name__)

        def keep():
            for f in ('run.out', 'control.out', 'tmp/debug.log'):
                if keep_dir is not None and root is not None and (root / f).is_file():
                    shutil.copy2(str(root / f), str(keep_dir / Path(f).name))
        if job is not None:
            step('close job', lambda: b.close_job(job))
        step('close listeners', lambda: (upstream.close(), listener.close()))
        step('keep output', keep)
        o['source_unchanged'] = bool(staged) and all(source_intact(s) for s in staged)
        o['deleted'] = bool(step('delete profile', lambda: b.delete_profile(name)))
        if trace is not None:
            events, o['events_lost'] = step('trace', lambda: b.trace_stop(trace)) or (None, None)
    record['relay_sha256'] = staged[0]['source_sha256'] if staged else None
    record['cli_sha256'] = staged[1]['source_sha256'] if len(staged) > 1 else None
    o['snapshot_same'] = b.snapshot() == before
    o['requests_on_pipe'] = len(seen)
    o['upstream_requests'] = len(upstream.tokens)
    o['exec_token_upstream'] = any(EXEC_TOKEN in t for t in upstream.tokens)
    o['broker_token_upstream'] = any(BROKER_TOKEN in t for t in upstream.tokens)
    asked = [e['pid'] for e in events or () if e['id'] == 1002]
    o['control_host_seen'] = os.getpid() in asked
    o['control_container_seen'] = control_pid is not None and control_pid in asked
    o['tcp_attempts'] = sum(1 for pid in asked if pid in tree)
    o['tcp_completed'] = sum(1 for e in events or () if e['id'] == 1033 and e['owner'] in tree)
    ours = tree | {control_pid, os.getpid()}
    record['tcp_events'] = [e for e in events or () if e['pid'] in ours or e['owner'] in ours][:40]
    record['own_pids'] = {'probe': os.getpid(), 'container_control': control_pid, 'tree': sorted(tree)}
    record['checks'] = o
    record['verdict'], record['reasons'] = verdict(o)
    return record


def native_bindings(container=True):
    """Win32 calls on top of N-a's table. Built only by --run and --control."""
    import ctypes as C
    import msvcrt
    from ctypes import wintypes as W

    from tools.pv20_appc import na_probe

    base = na_probe.native_bindings()
    k32 = C.WinDLL('kernel32', use_last_error=True)
    adv = C.WinDLL('advapi32', use_last_error=True)
    k32.CreateNamedPipeW.argtypes = [W.LPCWSTR] + [W.DWORD] * 6 + [C.c_void_p]
    k32.CreateNamedPipeW.restype = W.HANDLE
    k32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, C.c_void_p, W.DWORD, W.DWORD, W.HANDLE]
    k32.CreateFileW.restype = W.HANDLE
    k32.CloseHandle.argtypes = [W.HANDLE]
    k32.FlushFileBuffers.argtypes = [W.HANDLE]
    k32.QueryInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p]
    adv.ControlTraceW.argtypes = [C.c_uint64, W.LPCWSTR, C.c_void_p, W.ULONG]
    adv.ControlTraceW.restype = W.ULONG
    bad = W.HANDLE(-1).value

    def query(job, cls, buf):
        if not k32.QueryInformationJobObject(job, cls, buf, C.sizeof(buf), None):
            raise ProbeStepError('QueryInformationJobObject', C.get_last_error())

    class Native:
        def __getattr__(self, name):
            return getattr(base, name)

        def create_profile(self, name):
            if container:
                return base.create_profile(name)
            self.control_root = Path(tempfile.mkdtemp(prefix='nd-control-'))
            return None, self.control_root

        def delete_profile(self, name):
            if container:
                return base.delete_profile(name)
            shutil.rmtree(str(self.control_root), ignore_errors=True)
            return not self.control_root.exists()

        def open_pipe(self, name):
            path = '\\\\.\\pipe\\' + name
            # duplex, first instance only, remote clients refused, one instance; default DACL
            server = k32.CreateNamedPipeW(path, 0x3 | 0x80000, 0x8, 1, 65536, 65536, 0, None)
            if server == bad:
                raise ProbeStepError('CreateNamedPipeW', C.get_last_error())
            client = k32.CreateFileW(path, 0xC0000000, 0, None, 3, 0, None)
            if client == bad:
                raise ProbeStepError('CreateFileW(pipe)', C.get_last_error())
            os.set_handle_inheritable(client, True)
            return server, client

        def serve(self, server, upstream_port, seen):
            fd = msvcrt.open_osfhandle(server, os.O_BINARY)

            def read(n):
                try:
                    return os.read(fd, n)
                except OSError:         # the relay ended: a broken pipe is the end of input
                    return b''
            try:
                serve_pipe(read, lambda data: os.write(fd, data), upstream_port, seen)
                k32.FlushFileBuffers(server)
            finally:
                os.close(fd)

        def close_handle(self, h):
            k32.CloseHandle(h)

        def job_pids(self, job):
            buf = (C.c_size_t * 257)()  # JOBOBJECT_BASIC_PROCESS_ID_LIST: two DWORDs, then the PIDs
            query(job, 3, buf)
            return set(buf[1:1 + (buf[0] >> 32)])

        def job_total(self, job):
            buf = (W.DWORD * 12)()      # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION.TotalProcesses
            query(job, 1, buf)
            return buf[9]

        def trace_start(self, name):
            path = os.path.join(tempfile.gettempdir(), name + '.etl')
            done = subprocess.run(['logman', 'start', name, '-p', 'Microsoft-Windows-TCPIP', '-o', path,
                                   '-bs', '256', '-nb', '16', '128', '-ets'],
                                  capture_output=True, creationflags=NO_WINDOW)
            if done.returncode:
                raise ProbeStepError('logman start', done.returncode)
            return name, path

        def trace_stop(self, trace):
            name, path = trace
            size = 120 + 2 * 2048       # EVENT_TRACE_PROPERTIES plus room for both names
            buf = C.create_string_buffer(size)
            C.c_uint32.from_buffer(buf, 0).value = size
            C.c_uint32.from_buffer(buf, 112).value = 120
            C.c_uint32.from_buffer(buf, 116).value = 120 + 2048
            try:
                rc = adv.ControlTraceW(0, name, buf, 1)
                if rc:
                    subprocess.run(['logman', 'stop', name, '-ets'], capture_output=True,
                                   creationflags=NO_WINDOW, timeout=30)
                    raise ProbeStepError('ControlTraceW', rc)
                return self.read_trace(path), (C.c_uint32.from_buffer(buf, 88).value
                                               + C.c_uint32.from_buffer(buf, 96).value)
            finally:
                Path(path).unlink(missing_ok=True)      # it holds other programs' connections

        def read_trace(self, path):
            script = ("Get-WinEvent -FilterHashtable @{Path='%s';Id=1002,1033} -Oldest | ForEach-Object "
                      "{ '{0} {1} {2}' -f $_.Id, $_.ProcessId, ([regex]::Match($_.Message,"
                      "'PID = (\\d+)').Groups[1].Value) }" % path)
            out = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script],
                                 capture_output=True, text=True, creationflags=NO_WINDOW, timeout=180).stdout
            events = []
            for line in out.splitlines():
                f = line.split()
                events.append({'id': int(f[0]), 'pid': int(f[1]),
                               'owner': int(f[2]) if len(f) > 2 else None})
            return events

    native = Native()
    native.container = container
    return native


def main(argv=None, *, bindings_factory=None, owner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--run', action='store_true')
    mode.add_argument('--control', action='store_true', help='the same run without a container')
    ap.add_argument('--cli', default='claude.exe', help='path to the native Claude CLI')
    ap.add_argument('--relay', default='nd_relay.exe', help='the compiled nd_relay.cs')
    ap.add_argument('--relay-sha256', default='')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe root')
    args = ap.parse_args(argv)

    if not (args.run or args.control):
        for step in plan(args.cli, args.relay):
            print(step)
        return 0
    supplied = os.environ.get(OWNER_ENV)
    if args.run and (not supplied or supplied != (owner or owner_commit)()):
        print('refused: %s is not the commit of %s' % (OWNER_ENV, DOC))
        return 2
    for path in (args.cli, args.relay):
        if not path.lower().endswith('.exe') or not Path(path).is_file():
            print('refused: --cli and --relay must be existing native programs')
            return 2
    if sha256_of(args.relay) != args.relay_sha256.lower():
        print('refused: the relay does not match --relay-sha256')
        return 2

    out = Path(args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-nd-record.json'))
    out.parent.mkdir(parents=True, exist_ok=True)
    record = {'commit': supplied if args.run else None}
    try:
        run_nd((bindings_factory or native_bindings)(container=args.run), args.cli, args.relay, record,
               keep_dir=out.parent)
    except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
        record.update(verdict=INCONCLUSIVE, exception='%s: %s' % (type(exc).__name__, exc))
    write_record(out, record)
    print(json.dumps(record, indent=2))
    return 2 if record['verdict'] == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
