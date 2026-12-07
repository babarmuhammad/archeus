"""N-c probe: can Core attribute a pipe client to the execution it launched.

Reads the facts (client PID from GetNamedPipeClientProcessId, Job membership, creation time
from the held process handle, live token identity) and hands the PID, creation time and
process read to archeus/node/attest.py attest_pipe_client, the one decision. This script only
maps the attestor's refusals to a verdict. PID reuse is checked by the attestor against the
creation time recorded at launch (A-ACE-1206).

Rules: docs/research/2026-12-adr0054-native-probe-rules.md, sections 2, 2.1, 5 and 8. Default
mode prints the plan and calls no binding. --run needs the owner's word (the commit hash of
the rules doc) in ARCHEUS_NC_OWNER_OK, a helper named by the owner (--helper, --helper-sha256,
section 2.1), and the N-b record (--nb-record) reading PASS.
"""
import argparse
import ctypes as C
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from ctypes import wintypes as W
from pathlib import Path

from archeus.node import attest
from archeus.node.appcontainer_spec import launch_spec
from tools.pv20_appc.nd0_probe import (DOC, FAIL, INCONCLUSIVE, PASS, ProbeStepError,
                                       owner_commit, sha256_of)

PROFILE_PREFIX = 'archeus.probe.nc.'
PIPE_PREFIX = 'archeus-probe-nc-'
PIPE_ROOT = '\\\\.\\pipe\\'
OWNER_ENV = 'ARCHEUS_NC_OWNER_OK'
TIMEOUT_S = 30
ALIVE = 259  # STILL_ACTIVE
SID_REDACTED = 'S-1-15-2-<per-run>'
# the probe starts the helper itself, so the helper's launcher is this probe's own image
LAUNCHER = Path(sys.executable).name
# section 5 FAIL rows: the attestor refused for a reason that means "not the execution"
FAIL_REASONS = frozenset({attest.UNKNOWN_PID, attest.OUTSIDE_CORE_JOB})
NO_WINDOW = 0x08000000


def plan(helper):
    return [
        'profile: %s<random>, zero capability SIDs' % PROFILE_PREFIX,
        'job: unnamed, kill-on-close',
        'pipe: %s<random> under %s, DACL admits only the helper AppContainer SID'
        % (PIPE_PREFIX, PIPE_ROOT),
        'helper: %s (named by the owner, sha256 checked), argv = helper, pipe path' % (
            helper or '<--helper, not given>'),
        'launch: create suspended, read creation time from the held handle, assign to job, resume',
        'connect: ConnectNamedPipe bounded to %ss; client PID from GetNamedPipeClientProcessId'
        % TIMEOUT_S,
        'attest: attest_pipe_client(launched={pid: creation time}, launcher=%s)' % LAUNCHER,
        'after attest: identity from the helper token, exit code (259 = alive)',
        'snapshot before and after: loopback exemptions, profile list',
        'cleanup in finally: close job (kills helper), close pipe, delete profile',
        'native path only with --run, %s set to the probe-rules doc commit (%s), --helper and '
        '--helper-sha256, and --nb-record reading PASS' % (OWNER_ENV, DOC),
    ]


def child_env(root):
    sysroot = os.environ.get('SystemRoot', r'C:\Windows')
    tmp = str(root / 'tmp')
    return {'PATH': os.path.join(sysroot, 'System32'), 'SYSTEMROOT': sysroot,
            'TEMP': tmp, 'TMP': tmp}


def same_identity(observed, sid):
    is_app, sid_str = observed
    return is_app == 1 and sid_str == sid


def verdict(obs):
    """Section 5 over the attestor's refusals, plus identity and API errors the attestor cannot see.

    FAIL is checked first. Any refusal the rules do not name (PID reuse, unproven launcher,
    unreadable process) is INCONCLUSIVE, never PASS. An unread identity (None) is not a FAIL.
    """
    failures = set(obs.get('attest_failures') or ())
    if obs.get('identity_ok') is False or failures & FAIL_REASONS:
        return FAIL
    if (obs.get('error') or failures or obs.get('attest_ok') is not True
            or obs.get('helper_alive') is not True or obs.get('identity_ok') is not True
            or obs.get('nb_verdict') != PASS):
        return INCONCLUSIVE
    return PASS


def start_helper(b, job, sid, root, helper, pipe_path):
    spec = launch_spec([helper, pipe_path], root / 'tmp', child_env(root))
    proc = b.create_suspended(spec['argv'], spec['env'], spec['cwd'], sid, root / 'helper.out')
    try:
        proc['created_at'] = b.creation_time(proc)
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


def run_nc(b, helper, record, nb_verdict):
    name = PROFILE_PREFIX + secrets.token_hex(6)
    pipe = PIPE_PREFIX + secrets.token_hex(6)
    record.update(probe='N-c', profile=name, sid=SID_REDACTED)
    obs = {'attest_ok': None, 'attest_failures': [], 'identity_ok': None, 'helper_alive': None,
           'helper_exit_code': None, 'error': None, 'nb_verdict': nb_verdict}
    record['checks'] = obs
    before = b.snapshot()
    sid = root = job = server = child = None
    try:
        sid, root = b.create_profile(name)
        job = b.create_job()
        server = b.create_pipe(pipe, sid)
        child = start_helper(b, job, sid, root, helper, PIPE_ROOT + pipe)
        b.connect(server, TIMEOUT_S)
        cpid = b.client_pid(server)
        result = attest.attest_pipe_client(
            client_pid=lambda: cpid, read_process=b.read_process, clock=time.time,
            launched={child['pid']: child['created_at']}, launcher=LAUNCHER)
        obs['attest_ok'] = result.ok
        obs['attest_failures'] = list(result.failures)
        obs['identity_ok'] = same_identity(b.identity_of(child), sid)
        obs['helper_exit_code'] = b.exit_code(child)
        obs['helper_alive'] = obs['helper_exit_code'] == ALIVE
    except ProbeStepError as err:
        obs['error'] = {'step': err.step, 'code': err.code}
    finally:
        if child is not None:
            b.close_process(child)
        if job is not None:
            b.close_job(job)
        if server is not None:
            b.close_pipe(server)
        record['deleted'] = b.delete_profile(name)
        record['snapshot_same'] = before == b.snapshot()
    record['verdict'] = verdict(obs)
    record['root_kept'] = True
    if record['verdict'] == PASS and root is not None:
        b.remove_root(root)
        record['root_kept'] = False
    return record


def nb_verdict_of(path):
    if not path or not Path(path).is_file():
        return 'MISSING'
    try:
        return json.loads(Path(path).read_text(encoding='utf-8')).get('verdict', 'MISSING')
    except (ValueError, AttributeError):
        return 'MISSING'


def native_bindings():
    """ctypes bindings, built only on the --run path. Never reached by default mode or tests."""
    import msvcrt

    from archeus.node import win32_appcontainer as W32
    from archeus.node.win32_mxc import ProcessInformation, StartupInfoEx

    api = W32.api()
    k32 = C.WinDLL('kernel32', use_last_error=True)
    adv = C.WinDLL('advapi32', use_last_error=True)

    def bind(lib, name, argtypes, restype):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = argtypes, restype
        return fn

    class FILETIME(C.Structure):
        _fields_ = [('lo', W.DWORD), ('hi', W.DWORD)]

    class OVERLAPPED(C.Structure):
        _fields_ = [('Internal', C.c_void_p), ('InternalHigh', C.c_void_p), ('Offset', W.DWORD),
                    ('OffsetHigh', W.DWORD), ('hEvent', W.HANDLE)]

    class SECURITY_ATTRIBUTES(C.Structure):
        _fields_ = [('nLength', W.DWORD), ('lpSecurityDescriptor', C.c_void_p),
                    ('bInheritHandle', W.BOOL)]

    class PROCESSENTRY32W(C.Structure):
        _fields_ = [('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ProcessID', W.DWORD),
                    ('th32DefaultHeapID', C.c_size_t), ('th32ModuleID', W.DWORD),
                    ('cntThreads', W.DWORD), ('th32ParentProcessID', W.DWORD),
                    ('pcPriClassBase', C.c_long), ('dwFlags', W.DWORD),
                    ('szExeFile', W.WCHAR * 260)]

    CreateNamedPipeW = bind(k32, 'CreateNamedPipeW', [W.LPCWSTR, W.DWORD, W.DWORD, W.DWORD,
                                                      W.DWORD, W.DWORD, W.DWORD, C.c_void_p],
                            W.HANDLE)
    ConnectNamedPipe = bind(k32, 'ConnectNamedPipe', [W.HANDLE, C.c_void_p], W.BOOL)
    GetNamedPipeClientProcessId = bind(k32, 'GetNamedPipeClientProcessId',
                                       [W.HANDLE, C.POINTER(W.ULONG)], W.BOOL)
    CreateEventW = bind(k32, 'CreateEventW', [C.c_void_p, W.BOOL, W.BOOL, W.LPCWSTR], W.HANDLE)
    WaitForSingleObject = bind(k32, 'WaitForSingleObject', [W.HANDLE, W.DWORD], W.DWORD)
    CancelIoEx = bind(k32, 'CancelIoEx', [W.HANDLE, C.c_void_p], W.BOOL)
    GetOverlappedResult = bind(k32, 'GetOverlappedResult',
                               [W.HANDLE, C.c_void_p, C.POINTER(W.DWORD), W.BOOL], W.BOOL)
    GetProcessTimes = bind(k32, 'GetProcessTimes', [W.HANDLE, C.POINTER(FILETIME),
                                                    C.POINTER(FILETIME), C.POINTER(FILETIME),
                                                    C.POINTER(FILETIME)], W.BOOL)
    GetExitCodeProcess = bind(k32, 'GetExitCodeProcess', [W.HANDLE, C.POINTER(W.DWORD)], W.BOOL)
    IsProcessInJob = bind(k32, 'IsProcessInJob', [W.HANDLE, W.HANDLE, C.POINTER(W.BOOL)], W.BOOL)
    ProcessIdToSessionId = bind(k32, 'ProcessIdToSessionId', [W.DWORD, C.POINTER(W.DWORD)], W.BOOL)
    CreateToolhelp32Snapshot = bind(k32, 'CreateToolhelp32Snapshot', [W.DWORD, W.DWORD], W.HANDLE)
    Process32FirstW = bind(k32, 'Process32FirstW', [W.HANDLE, C.POINTER(PROCESSENTRY32W)], W.BOOL)
    Process32NextW = bind(k32, 'Process32NextW', [W.HANDLE, C.POINTER(PROCESSENTRY32W)], W.BOOL)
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
    ConvertStringSecurityDescriptorToSecurityDescriptorW = bind(
        adv, 'ConvertStringSecurityDescriptorToSecurityDescriptorW',
        [C.c_wchar_p, W.DWORD, C.POINTER(C.c_void_p), C.c_void_p], W.BOOL)
    FreeSid = bind(adv, 'FreeSid', [C.c_void_p], C.c_void_p)
    CoTaskMemFree = bind(C.WinDLL('ole32'), 'CoTaskMemFree', [C.c_void_p], None)
    INVALID = C.c_void_p(-1).value

    def last_error(step):
        return ProbeStepError(step, C.get_last_error())

    def sid_text(psid):
        text = C.c_wchar_p()
        if not ConvertSidToStringSidW(psid, C.byref(text)):
            raise last_error('ConvertSidToStringSidW')
        value = text.value
        LocalFree(C.cast(text, C.c_void_p))
        return value

    def image_names():
        snap = CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if snap == INVALID:
            raise last_error('CreateToolhelp32Snapshot')
        table, entry = {}, PROCESSENTRY32W()
        entry.dwSize = C.sizeof(entry)
        try:
            ok = Process32FirstW(snap, C.byref(entry))
            while ok:
                table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
                ok = Process32NextW(snap, C.byref(entry))
        finally:
            CloseHandle(snap)
        return table

    class NativeBindings:
        def __init__(self):
            self.job = None
            self.procs = {}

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
            self.job = h
            return h

        def create_pipe(self, name, sid):
            psd = C.c_void_p()
            if not ConvertStringSecurityDescriptorToSecurityDescriptorW(
                    'D:(A;;GRGW;;;%s)' % sid, 1, C.byref(psd), None):
                raise last_error('ConvertStringSecurityDescriptorToSecurityDescriptorW')
            sa = SECURITY_ATTRIBUTES(C.sizeof(SECURITY_ATTRIBUTES), psd, False)
            # PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED, byte, one instance
            h = CreateNamedPipeW(PIPE_ROOT + name, 0x40000003, 0, 1, 4096, 4096, 0,
                                 C.addressof(sa))
            LocalFree(psd)
            if h in (None, INVALID):
                raise last_error('CreateNamedPipeW')
            return h

        def connect(self, server, timeout_s):
            ev = CreateEventW(None, True, False, None)
            ov = OVERLAPPED(hEvent=ev)
            try:
                if ConnectNamedPipe(server, C.addressof(ov)):
                    return
                code = C.get_last_error()
                if code == 535:  # ERROR_PIPE_CONNECTED: the client got there first
                    return
                if code != 997:  # ERROR_IO_PENDING
                    raise ProbeStepError('ConnectNamedPipe', code)
                if WaitForSingleObject(ev, int(timeout_s * 1000)) != 0:
                    CancelIoEx(server, None)
                    raise ProbeStepError('ConnectNamedPipe', 258)  # WAIT_TIMEOUT
                done = W.DWORD()
                if not GetOverlappedResult(server, C.addressof(ov), C.byref(done), False):
                    raise last_error('GetOverlappedResult')
            finally:
                CloseHandle(ev)

        def client_pid(self, server):
            pid = W.ULONG()
            if not GetNamedPipeClientProcessId(server, C.byref(pid)):
                raise last_error('GetNamedPipeClientProcessId')
            return pid.value

        def create_suspended(self, argv, env, cwd, sid, stdout_path):
            psid = C.c_void_p()
            if not ConvertStringSidToSidW(sid, C.byref(psid)):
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
                if not api.UpdateProcThreadAttribute(attrs, 0, W32.ATTR_SECURITY_CAPABILITIES,
                                                     C.byref(caps), C.sizeof(caps), None, None):
                    raise last_error('UpdateProcThreadAttribute(capabilities)')
                handles = (W.HANDLE * 1)(hout)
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
                proc = {'process': pi.process, 'thread': pi.thread, 'pid': pi.pid}
                self.procs[pi.pid] = proc
                return proc
            finally:
                if attrs is not None:
                    api.DeleteProcThreadAttributeList(attrs)
                fh.close()
                LocalFree(psid)

        def creation_time(self, proc):
            c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
            if not GetProcessTimes(proc['process'], C.byref(c), C.byref(e), C.byref(k), C.byref(u)):
                raise last_error('GetProcessTimes')
            return (c.hi << 32) | c.lo

        def assign(self, job, proc):
            if not api.AssignProcessToJobObject(job, proc['process']):
                raise last_error('AssignProcessToJobObject')

        def resume(self, proc):
            if api.ResumeThread(proc['thread']) == 0xFFFFFFFF:
                raise last_error('ResumeThread')
            CloseHandle(proc['thread'])
            proc['thread'] = None

        def terminate(self, proc):
            TerminateProcess(proc['process'], 1)
            if proc.get('thread'):
                CloseHandle(proc['thread'])
            CloseHandle(proc['process'])

        def exit_code(self, proc):
            code = W.DWORD()
            if not GetExitCodeProcess(proc['process'], C.byref(code)):
                raise last_error('GetExitCodeProcess')
            return code.value

        def read_process(self, pid):
            proc = self.procs[pid]  # only launched PIDs reach here; the held handle is the identity
            alive = self.exit_code(proc) == ALIVE
            creation = self.creation_time(proc) if alive else None
            table = image_names()
            ancestors, seen, cur = [], {pid}, table.get(pid, (0, ''))[0]
            while cur and cur in table and cur not in seen:
                seen.add(cur)
                ancestors.append(table[cur][1])
                cur = table[cur][0]
            in_job = W.BOOL()
            if not IsProcessInJob(proc['process'], self.job, C.byref(in_job)):
                raise last_error('IsProcessInJob')
            here, there = W.DWORD(), W.DWORD()
            ProcessIdToSessionId(os.getpid(), C.byref(here))
            ProcessIdToSessionId(pid, C.byref(there))
            return attest.ProcessInfo(alive=alive, creation_time=creation,
                                      ancestors=tuple(ancestors), in_core_job=bool(in_job.value),
                                      same_session=here.value == there.value)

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
                return 1, sid_text(C.cast(buf, C.POINTER(C.c_void_p))[0])
            finally:
                CloseHandle(tok)

        def close_process(self, proc):
            CloseHandle(proc['process'])

        def close_job(self, job):
            CloseHandle(job)

        def close_pipe(self, server):
            CloseHandle(server)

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

    return NativeBindings()


def main(argv=None, *, bindings_factory=None, owner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--helper', default=None, help='helper program named by the owner (section 2.1)')
    ap.add_argument('--helper-sha256', default=None, help='sha256 hex of --helper')
    ap.add_argument('--nb-record', default=None, help='N-b JSON record, must read PASS')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe root')
    args = ap.parse_args(argv)

    if not args.run:
        for step in plan(args.helper):
            print(step)
        return 0

    supplied = os.environ.get(OWNER_ENV)
    if not supplied:
        print('refused: %s is not set' % OWNER_ENV)
        return 2
    if supplied != (owner or owner_commit)():
        print('refused: %s does not match the commit of %s' % (OWNER_ENV, DOC))
        return 2
    if not args.helper or not args.helper_sha256:
        print('refused: --helper and --helper-sha256 are required (section 2.1, named by the owner)')
        return 2
    helper = Path(args.helper)
    if not helper.is_file() or sha256_of(helper) != args.helper_sha256.lower():
        print('refused: --helper is missing or its sha256 differs')
        return 2

    record = {'commit': supplied, 'helper_sha256': args.helper_sha256.lower()}
    nb = nb_verdict_of(args.nb_record)
    if nb != PASS:
        record.update(probe='N-c', verdict=INCONCLUSIVE, reason='nb_not_pass', nb_verdict=nb)
    else:
        b = (bindings_factory or native_bindings)()
        try:
            run_nc(b, str(helper), record, nb)
        except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
            record['verdict'] = INCONCLUSIVE
            record['exception'] = type(exc).__name__
    out = Path(args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-nc-record.json'))
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({'verdict': record.get('verdict'), 'out': str(out)}))
    return 2 if record.get('verdict') == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
