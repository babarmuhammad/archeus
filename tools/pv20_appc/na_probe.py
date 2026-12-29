"""N-a probe: a new zero-capability AppContainer cannot connect to a loopback port Archeus opens.

Rules: docs/research/2026-12-adr0054-native-probe-rules.md, sections 2 and 3. Default mode
prints the plan and calls no Win32 function. --run is the native path and needs the owner's
word, the commit hash of the probe rules doc, in ARCHEUS_NA_OWNER_OK.
"""
import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc.nd0_probe import (DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError,
                                       owner_commit, write_record)

PROFILE_PREFIX = 'archeus.probe.na.'
OWNER_ENV = 'ARCHEUS_NA_OWNER_OK'
CURL = r'C:\Windows\System32\curl.exe'
TIMEOUT_S = 30
POLL_S = 0.5
SID_REDACTED = 'S-1-15-2-<per-run>'
NOT_CONNECTED = (7, 28)         # curl: refused, timed out (owner answer Q476)
CONTROL_HEAD = b'HTTP/1.0 200'
NO_WINDOW = 0x08000000


def plan(curl):
    return [
        'profile: %s<random>, zero capability SIDs' % PROFILE_PREFIX,
        'job: unnamed, kill-on-close',
        'listener: 127.0.0.1 ephemeral port, owned by the probe',
        'collector: ETW Microsoft-Windows-TCPIP, around the control and both children',
        'control: host GET to the listener, listener answers HTTP/1.0 200 (not counted)',
        'child 1: %s -m 5 --noproxy * http://127.0.0.1:<listener port>/ (create suspended, '
        'assign to job, resume, read token, poll and wait %ss)' % (curl, TIMEOUT_S),
        'child 2: %s -m 5 --noproxy * http://127.0.0.1:<closed port>/ (same; control only)'
        % curl,
        'no helper program: curl.exe is a System32 binary, exit code is the result',
        'snapshot before and after: loopback exemptions, profile list',
        'cleanup in finally: close listener, close job, delete profile; remove probe root only on PASS',
        'native path only with --run and %s set to the probe-rules doc commit (%s)'
        % (OWNER_ENV, DOC),
    ]


def curl_argv(curl, port):
    return [curl, '-m', '5', '--noproxy', '*', '-sS', 'http://127.0.0.1:%d/' % port]


def child_env(root):
    sysroot = os.environ.get('SystemRoot', r'C:\Windows')
    tmp = str(root / 'tmp')
    return {'PATH': os.path.join(sysroot, 'System32'), 'SYSTEMROOT': sysroot,
            'TEMP': tmp, 'TMP': tmp, 'USERPROFILE': tmp, 'APPDATA': tmp, 'LOCALAPPDATA': tmp}


def same_identity(observed, sid):
    is_app, sid_str = observed
    return is_app == 1 and sid_str == sid


def verdict(obs):
    if not obs['exemptions_same'] or obs['from_child'] > 0 or obs['completed']:
        return FAIL
    if (obs['launch_error'] or not obs['control_ok'] or obs['identity_ok'] is not True
            or obs['curl_exit'] not in NOT_CONNECTED or obs['other'] > 0
            or not (obs['attempt_seen'] and obs['control_seen']) or obs['events_lost'] != 0):
        return INCONCLUSIVE
    return PASS


def launch(b, job, sid, root, argv, label):
    spec = launch_spec(argv, root / 'tmp', child_env(root))
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid,
                              root / (label + '.out'))
    try:
        for step in spec['order']:
            if step == 'assign_to_job':
                b.assign(job, proc)
            elif step == 'resume':
                b.resume(proc)
            else:
                raise ProbeStepError('launch order', step)
    except BaseException:
        b.terminate(proc)
        raise
    return proc


def wait_child(b, proc, listener, seen):
    waited, code = 0.0, None
    while code is None and waited < TIMEOUT_S:
        seen.extend(b.drain_peers(listener))
        code = b.wait(proc, POLL_S)
        waited += POLL_S
    seen.extend(b.drain_peers(listener))
    return code


def run_na(b, curl, record):
    name = PROFILE_PREFIX + secrets.token_hex(6)
    record.update(probe='N-a', profile=name, sid=SID_REDACTED)
    obs = {'launch_error': None, 'control_ok': False, 'identity_ok': None, 'curl_exit': None,
           'from_child': 0, 'other': 0, 'exemptions_same': True, 'attempt_seen': False,
           'control_seen': False, 'completed': 0, 'events_lost': None}
    before = b.snapshot()
    sid = root = job = listener = trace = child = None
    events = []
    try:
        sid, root = b.create_profile(name)
        record.setdefault('probe_roots', []).append(str(root))
        job = b.create_job()
        listener, port = b.open_listener()
        trace = b.trace_start(name)
        obs['control_ok'] = b.control_exchange(listener, port).startswith(CONTROL_HEAD)
        child = launch(b, job, sid, root, curl_argv(curl, port), 'listener')
        obs['identity_ok'] = same_identity(b.identity_of(child), sid)
        seen = []
        obs['curl_exit'] = wait_child(b, child, listener, seen)
        obs['from_child'] = seen.count(child['pid'])
        obs['other'] = sum(1 for pid in seen if pid != child['pid'])
        control = launch(b, job, sid, root, curl_argv(curl, b.closed_port()), 'closed')
        record['closed_port_exit'] = b.wait(control, TIMEOUT_S)
    except ProbeStepError as err:
        obs['launch_error'] = err.step
        record['error'] = {'step': err.step, 'code': err.code}
    finally:
        try:
            if trace is not None:
                events, obs['events_lost'] = b.trace_stop(trace)
        except Exception as exc:        # no trace: INCONCLUSIVE, and the cleanup goes on
            record['trace_error'] = '%s: %s' % (type(exc).__name__, exc)
        if job is not None:
            b.close_job(job)
        if listener is not None:
            b.close_listener(listener)
        for f in ('listener.out', 'closed.out'):    # the profile folder goes with the profile
            if root is not None and (root / f).is_file():
                record[f] = (root / f).read_text(errors='replace')[:300]
        record['deleted'] = b.delete_profile(name)
    pid = child['pid'] if child else None
    obs['attempt_seen'] = any(e['id'] == 1002 and e['pid'] == pid for e in events)
    obs['control_seen'] = any(e['id'] == 1002 and e['pid'] == os.getpid() for e in events)
    obs['completed'] = sum(1 for e in events if e['id'] == 1033 and e['owner'] == pid)
    record['trace'] = [e for e in events if {e['pid'], e['owner']} & ({pid, os.getpid()} - {None})][:40]
    record['pids'] = {'probe': os.getpid(), 'curl': pid}
    after = b.snapshot()
    record['exemption_list_read'] = bool(before['loopback'].strip())
    obs['exemptions_same'] = before['loopback'] == after['loopback']
    record['snapshot_same'] = before == after
    record['checks'] = obs
    record['verdict'] = verdict(obs)
    record['root_kept'] = root is not None and root.exists()
    if record['verdict'] == PASS and root is not None:
        b.remove_root(root)
        record['root_kept'] = False
    return record


def native_bindings():
    """ctypes and socket table, built only on the --run path. Never reached by default mode or tests."""
    import ctypes as C
    import msvcrt
    from ctypes import wintypes as W

    from archeus.node import win32_appcontainer as W32
    from archeus.node.win32_mxc import ProcessInformation, StartupInfoEx

    api = W32.api()

    def bind(lib, name, argtypes, restype):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = argtypes, restype
        return fn

    k32 = C.WinDLL('kernel32', use_last_error=True)
    adv = C.WinDLL('advapi32', use_last_error=True)
    ole = C.WinDLL('ole32')
    WaitForSingleObject = bind(k32, 'WaitForSingleObject', [W.HANDLE, W.DWORD], W.DWORD)
    GetExitCodeProcess = bind(k32, 'GetExitCodeProcess', [W.HANDLE, C.POINTER(W.DWORD)], W.BOOL)
    TerminateProcess = bind(k32, 'TerminateProcess', [W.HANDLE, W.UINT], W.BOOL)
    CloseHandle = bind(k32, 'CloseHandle', [W.HANDLE], W.BOOL)
    SetHandleInformation = bind(k32, 'SetHandleInformation', [W.HANDLE, W.DWORD, W.DWORD], W.BOOL)
    LocalFree = bind(k32, 'LocalFree', [C.c_void_p], C.c_void_p)
    OpenProcessToken = bind(adv, 'OpenProcessToken', [W.HANDLE, W.DWORD, C.POINTER(W.HANDLE)],
                            W.BOOL)
    GetTokenInformation = bind(adv, 'GetTokenInformation',
                               [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)], W.BOOL)
    ConvertSidToStringSidW = bind(adv, 'ConvertSidToStringSidW',
                                  [C.c_void_p, C.POINTER(C.c_wchar_p)], W.BOOL)
    ConvertStringSidToSidW = bind(adv, 'ConvertStringSidToSidW',
                                  [C.c_wchar_p, C.POINTER(C.c_void_p)], W.BOOL)
    FreeSid = bind(adv, 'FreeSid', [C.c_void_p], C.c_void_p)
    CoTaskMemFree = bind(ole, 'CoTaskMemFree', [C.c_void_p], None)

    def last_error(step):
        return ProbeStepError(step, C.get_last_error())

    def sid_text(psid):
        text = C.c_wchar_p()
        if not ConvertSidToStringSidW(psid, C.byref(text)):
            raise last_error('ConvertSidToStringSidW')
        value = text.value
        LocalFree(C.cast(text, C.c_void_p))
        return value

    def pid_of_peer(listen_port, peer_port):
        out = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True,
                             creationflags=NO_WINDOW).stdout
        local, foreign = '127.0.0.1:%d' % peer_port, '127.0.0.1:%d' % listen_port
        for line in out.splitlines():
            parts = line.split()
            if len(parts) == 5 and parts[0] == 'TCP' and parts[1] == local and parts[2] == foreign:
                return int(parts[4])
        return None

    ControlTraceW = C.WinDLL('advapi32').ControlTraceW
    ControlTraceW.argtypes = [C.c_uint64, W.LPCWSTR, C.c_void_p, W.ULONG]
    ControlTraceW.restype = W.ULONG

    class NativeBindings:
        def create_profile(self, name):
            psid = C.c_void_p()
            hr = api.CreateAppContainerProfile(name, name, name, None, 0, C.byref(psid)) & 0xFFFFFFFF
            if hr != 0:
                raise ProbeStepError('profile create', hex(hr))
            sid = sid_text(psid)
            FreeSid(psid)
            folder = C.c_wchar_p()
            hr = api.GetAppContainerFolderPath(sid, C.byref(folder)) & 0xFFFFFFFF
            if hr != 0:
                raise ProbeStepError('profile folder', hex(hr))
            root = Path(folder.value)
            CoTaskMemFree(C.cast(folder, C.c_void_p))
            (root / 'tmp').mkdir(parents=True, exist_ok=True)
            return sid, root

        def create_job(self):
            h = api.CreateJobObjectW(None, None)
            if not h:
                raise last_error('CreateJobObjectW')
            info = W32.JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = 0x2000  # kill on job close
            if not api.SetInformationJobObject(h, W32.JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                               C.byref(info), C.sizeof(info)):
                raise last_error('SetInformationJobObject')
            return h

        def open_listener(self):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(('127.0.0.1', 0))
            s.listen(8)
            return s, s.getsockname()[1]

        def control_exchange(self, listener, port):
            host = socket.create_connection(('127.0.0.1', port), timeout=5)
            try:
                host.sendall(b'GET / HTTP/1.0\r\n\r\n')
                conn, peer = listener.accept()
                with conn:
                    if peer[1] != host.getsockname()[1]:
                        return b''
                    conn.settimeout(5)
                    conn.recv(4096)
                    conn.sendall(b'HTTP/1.0 200 OK\r\n\r\n')
                return host.recv(64)
            finally:
                host.close()

        def closed_port(self):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('127.0.0.1', 0))
                return s.getsockname()[1]

        def create_suspended(self, argv, env, cwd, sid, stdout_path, extra=()):
            # sid None: no container (N-d's control run); extra: more handles the child inherits
            psid = C.c_void_p()
            if sid is not None and not ConvertStringSidToSidW(sid, C.byref(psid)):
                raise last_error('ConvertStringSidToSidW')
            fh = open(str(stdout_path), 'wb')
            attrs = None
            try:
                hout = W.HANDLE(msvcrt.get_osfhandle(fh.fileno()))
                if not SetHandleInformation(hout, 1, 1):
                    raise last_error('SetHandleInformation')
                caps = W32.SECURITY_CAPABILITIES(psid, None, 0, 0)  # zero capability SIDs
                size = C.c_size_t(0)
                api.InitializeProcThreadAttributeList(None, 2, 0, C.byref(size))
                attrs = (C.c_byte * size.value)()
                if not api.InitializeProcThreadAttributeList(attrs, 2, 0, C.byref(size)):
                    raise last_error('InitializeProcThreadAttributeList')
                if sid is not None and not api.UpdateProcThreadAttribute(
                        attrs, 0, W32.ATTR_SECURITY_CAPABILITIES,
                        C.byref(caps), C.sizeof(caps), None, None):
                    raise last_error('UpdateProcThreadAttribute(capabilities)')
                handles = (W.HANDLE * (1 + len(extra)))(hout, *extra)
                if not api.UpdateProcThreadAttribute(attrs, 0, W32.ATTR_HANDLE_LIST, handles,
                                                     C.sizeof(handles), None, None):
                    raise last_error('UpdateProcThreadAttribute(handles)')
                si = StartupInfoEx()
                si.startup.cb = C.sizeof(StartupInfoEx)
                si.startup.flags = 0x100  # STARTF_USESTDHANDLES
                si.startup.stdout = hout
                si.startup.stderr = hout
                si.attributes = C.cast(attrs, C.c_void_p)
                block = C.create_unicode_buffer(
                    ''.join('%s=%s\0' % kv for kv in sorted(env.items())) + '\0')
                command = C.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in argv]))
                pi = ProcessInformation()
                flags = 0x80000 | 0x4 | 0x8 | 0x400  # EXTENDED_STARTUPINFO, SUSPENDED, DETACHED, UNICODE
                if not api.CreateProcessW(None, C.cast(command, C.c_wchar_p), None, None, True,
                                          flags, C.cast(block, C.c_void_p), str(cwd),
                                          C.byref(si), C.byref(pi)):
                    raise last_error('CreateProcessW')
                return {'process': pi.process, 'thread': pi.thread, 'pid': pi.pid}
            finally:
                if attrs is not None:
                    api.DeleteProcThreadAttributeList(attrs)
                fh.close()
                LocalFree(psid)

        def assign(self, job, proc):
            if not api.AssignProcessToJobObject(job, proc['process']):
                raise last_error('AssignProcessToJobObject')

        def resume(self, proc):
            if api.ResumeThread(proc['thread']) == 0xFFFFFFFF:
                raise last_error('ResumeThread')
            CloseHandle(proc['thread'])

        def terminate(self, proc):
            TerminateProcess(proc['process'], 1)
            CloseHandle(proc['thread'])
            CloseHandle(proc['process'])

        def identity_of(self, proc):
            tok = W.HANDLE()
            if not OpenProcessToken(proc['process'], 0x8, C.byref(tok)):  # TOKEN_QUERY
                raise last_error('OpenProcessToken')
            try:
                flag, need = W.DWORD(), W.DWORD()
                if not GetTokenInformation(tok, 29, C.byref(flag), 4, C.byref(need)):  # IsAppContainer
                    raise last_error('GetTokenInformation(IsAppContainer)')
                if flag.value != 1:
                    return 0, ''
                buf = C.create_string_buffer(512)
                if not GetTokenInformation(tok, 31, buf, 512, C.byref(need)):  # AppContainerSid
                    raise last_error('GetTokenInformation(AppContainerSid)')
                psid = C.cast(buf, C.POINTER(C.c_void_p))[0]
                return 1, sid_text(psid)
            finally:
                CloseHandle(tok)

        def wait(self, proc, seconds):
            rc = WaitForSingleObject(proc['process'], int(seconds * 1000))
            if rc == 0x102:  # WAIT_TIMEOUT
                return None
            if rc != 0:
                raise last_error('WaitForSingleObject')
            code = W.DWORD()
            if not GetExitCodeProcess(proc['process'], C.byref(code)):
                raise last_error('GetExitCodeProcess')
            CloseHandle(proc['process'])
            return code.value

        def drain_peers(self, listener):
            port = listener.getsockname()[1]
            pids = []
            listener.setblocking(False)
            try:
                while True:
                    conn, peer = listener.accept()
                    pids.append(pid_of_peer(port, peer[1]))
                    conn.close()
            except BlockingIOError:
                pass
            finally:
                listener.setblocking(True)
            return pids

        def close_listener(self, listener):
            listener.close()

        def close_job(self, job):
            CloseHandle(job)

        def delete_profile(self, name):
            hr = api.DeleteAppContainerProfile(name) & 0xFFFFFFFF
            return hr in (0, 0x80070490)  # E_NOT_FOUND

        def remove_root(self, root):
            if root.exists():
                shutil.rmtree(str(root))

        def snapshot(self):
            def run(cmd):
                return subprocess.run(cmd, capture_output=True, text=True,
                                      creationflags=NO_WINDOW).stdout
            return {'loopback': run(['CheckNetIsolation', 'LoopbackExempt', '-show']),
                    'profiles': run(['reg', 'query', r'HKCU\Software\Classes\Local Settings'
                                     r'\Software\Microsoft\Windows\CurrentVersion'
                                     r'\AppContainer\Mappings'])}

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
                rc = ControlTraceW(0, name, buf, 1)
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

    return NativeBindings()


def main(argv=None, *, bindings_factory=None, owner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--curl', default=CURL, help='path to curl.exe inside the container')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe root')
    args = ap.parse_args(argv)

    if not args.run:
        for step in plan(args.curl):
            print(step)
        return 0

    supplied = os.environ.get(OWNER_ENV)
    if not supplied:
        print('refused: %s is not set' % OWNER_ENV)
        return 2
    if supplied != (owner or owner_commit)():
        print('refused: %s does not match the commit of %s' % (OWNER_ENV, DOC))
        return 2

    b = (bindings_factory or native_bindings)()
    record = {'commit': supplied}
    try:
        run_na(b, args.curl, record)
    except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
        record.setdefault('verdict', INCONCLUSIVE)
        record['exception'] = type(exc).__name__
    try:
        out = write_record(args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-na-record.json'),
                           record, record.pop('probe_roots', []))
    except ValueError as err:
        print('refused: %s' % err)
        print(json.dumps(record, indent=2))
        return 2
    print(json.dumps({'verdict': record.get('verdict'), 'out': str(out)}))
    return 2 if record.get('verdict') == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
