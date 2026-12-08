"""N-d0: does the Claude CLI start inside a new zero-capability AppContainer.

Launch only. No pipe, no broker, no network: the CLI gets a base URL on a closed
loopback port and a synthetic token. Default mode prints the plan and calls no
Win32 function. `--run` is the native path and needs the owner's word, given as
the commit hash of the probe rules doc in ARCHEUS_ND0_OWNER_OK.
"""
import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
from pathlib import Path

PROFILE_PREFIX = 'archeus.probe.nd0.'
DOC = 'docs/research/2026-12-adr0054-native-probe-rules.md'
OWNER_ENV = 'ARCHEUS_ND0_OWNER_OK'
TIMEOUT_S = 60
SYNTHETIC_TOKEN = 'nd0-synthetic-token'
# access violation, DLL not found, access denied: the CLI could not start at all
NTSTATUS_FAIL = {0xC0000005, 0xC0000135, 0xC0000022}
PASS, FAIL, INCONCLUSIVE = 'PASS', 'FAIL', 'INCONCLUSIVE'


REDIRECT_DIRS = ('tmp', 'config', 'home', 'appdata', 'localappdata')


class ProbeStepError(Exception):
    """A Win32 call failed: `code` is the GetLastError or HRESULT value."""

    def __init__(self, step, code):
        super().__init__('%s code=%s' % (step, code))
        self.step = step
        self.code = code


def repo_root():
    return Path(__file__).resolve().parents[2]


def owner_commit(root=None):
    out = subprocess.run(['git', 'log', '-1', '--format=%H', '--', DOC],
                         cwd=str(root or repo_root()), capture_output=True, text=True, check=True)
    return out.stdout.strip()


def new_profile_name():
    return PROFILE_PREFIX + secrets.token_hex(6)


def free_closed_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def child_env(probe_root, port):
    tmp = str(probe_root / 'tmp')
    sysroot = os.environ.get('SystemRoot', r'C:\Windows')
    return {
        'SystemRoot': sysroot,
        'PATH': str(probe_root / 'bin') + os.pathsep + os.path.join(sysroot, 'System32'),
        'USERPROFILE': str(probe_root / 'home'),
        'HOME': str(probe_root / 'home'),
        'APPDATA': str(probe_root / 'appdata'),
        'LOCALAPPDATA': str(probe_root / 'localappdata'),
        'TEMP': tmp,
        'TMP': tmp,
        'CLAUDE_CONFIG_DIR': str(probe_root / 'config'),
        'ANTHROPIC_BASE_URL': 'http://127.0.0.1:%d' % port,
        'ANTHROPIC_AUTH_TOKEN': SYNTHETIC_TOKEN,
        'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
        'DISABLE_AUTOUPDATER': '1',
    }


def plan(cli):
    return [
        'profile: %s<random>, zero capability SIDs' % PROFILE_PREFIX,
        'job: unnamed, kill-on-close',
        'child 1: %s --version (create suspended, assign to job, resume, wait %ss)'
        % (cli, TIMEOUT_S),
        'child 2: %s -p hi (same; base URL closed 127.0.0.1 port, synthetic token)' % cli,
        'stage: copy --cli into <probe root>\\bin, record source path, size, SHA-256; source untouched',
        'probe root = the profile folder; TEMP, TMP, HOME, APPDATA and CLAUDE_CONFIG_DIR inside it',
        'cleanup in finally: close job, delete profile',
        'native path only with --run and %s set to the probe-rules doc commit' % OWNER_ENV,
    ]


def classify_version(exit_code, out_text):
    if exit_code is None:
        return INCONCLUSIVE
    if exit_code >= 0xC0000000 or exit_code in NTSTATUS_FAIL:
        return FAIL
    return PASS if exit_code == 0 and re.search(r'\d+\.\d+\.\d+', out_text or '') else FAIL


def classify_print(exit_code, config_files_written):
    if exit_code is not None and (exit_code >= 0xC0000000 or exit_code in NTSTATUS_FAIL):
        return FAIL
    # a timeout after a config-dir write means the CLI ran and was waiting on the network: started
    # no write may also mean the probe root itself is not writable by the container,
    # which this probe cannot show: INCONCLUSIVE, not FAIL
    return PASS if config_files_written else INCONCLUSIVE


def verdict_so_far(record):
    # a child that already FAILed keeps the probe at FAIL when a later step raises
    done = [record[k]['verdict'] for k in ('version', 'print') if k in record]
    return FAIL if FAIL in done else INCONCLUSIVE


def overall(version_verdict, print_verdict):
    verdicts = (version_verdict, print_verdict)
    if FAIL in verdicts:
        return FAIL
    if INCONCLUSIVE in verdicts:
        return INCONCLUSIVE
    return PASS


def write_record(out, record, probe_roots=()):
    """Write the JSON record, creating its folder. A path inside a probe root is refused:
    the root is deleted on PASS, and writing there would recreate it."""
    out = Path(out).resolve()
    for root in probe_roots:
        if Path(root).resolve() in out.parents:
            raise ValueError('--out is inside a probe root')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    return out


def sha256_of(path):
    h = hashlib.sha256()
    with open(str(path), 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def redirect_names(root):
    try:
        return {sub: set(os.listdir(str(root / sub))) for sub in REDIRECT_DIRS}
    except OSError as err:
        raise ProbeStepError('listdir', err.errno)


def stage_cli(cli, bin_dir):
    """Copy the CLI into the probe root; the source is only read, never moved or changed."""
    try:
        src_sha = sha256_of(cli)
        bin_dir.mkdir(parents=True, exist_ok=True)
        dst = bin_dir / Path(cli).name
        shutil.copy2(str(cli), str(dst))
        return {'source': str(cli), 'source_sha256': src_sha, 'path': str(dst),
                'size': dst.stat().st_size, 'sha256': sha256_of(dst)}
    except OSError as err:
        raise ProbeStepError('stage copy', err.errno)


def source_intact(stage):
    try:
        return sha256_of(stage['source']) == stage['source_sha256']
    except OSError:
        return False


def start(b, job, proc):
    try:
        b.assign(job, proc)
        b.resume(proc)
    except BaseException:  # any failure, KeyboardInterrupt too, leaves the child outside the Job
        try:
            b.abandon(proc)
        except BaseException:  # the first error is the one to report, not a failed abandon
            pass
        raise


def run_probe(b, cli, record):
    """`b` is a binding table (see native_bindings). Every launch: create suspended,
    assign to the Job, resume. Cleanup runs in finally, even after an exception."""
    name = new_profile_name()
    record['profile'] = name
    job = None
    try:
        sid, root = b.create_profile(name)
        for sub in REDIRECT_DIRS:
            os.makedirs(str(root / sub), exist_ok=True)
        record['stage'] = stage_cli(cli, root / 'bin')
        staged = record['stage']['path']
        job = b.create_job()
        env = child_env(root, free_closed_port())

        out_v = root / 'version.out'
        proc = b.create_suspended([staged, '--version'], env, root / 'tmp', sid, out_v)
        start(b, job, proc)
        code_v = b.wait(proc, TIMEOUT_S)
        out_text = out_v.read_text(errors='replace') if out_v.exists() else ''
        record['version'] = {'exit': code_v, 'timeout': code_v is None,
                             'verdict': classify_version(code_v, out_text)}

        before = redirect_names(root)     # after the version child: only the print child's writes count
        proc = b.create_suspended([staged, '-p', 'hi'], env, root / 'tmp', sid,
                                  root / 'print.out')
        start(b, job, proc)
        code_p = b.wait(proc, TIMEOUT_S)
        written = redirect_names(root) != before
        record['print'] = {'exit': code_p, 'timeout': code_p is None,
                           'config_dir_written': written,
                           'verdict': classify_print(code_p, written)}
        record['verdict'] = overall(record['version']['verdict'], record['print']['verdict'])
    except ProbeStepError as err:
        record['error'] = {'step': err.step, 'code': err.code}
        record['verdict'] = FAIL if err.step.startswith(('profile create', 'CreateProcessW')) \
            else verdict_so_far(record)
    finally:
        if job is not None:
            b.close_job(job)
        if 'stage' in record:
            record['stage']['source_unchanged'] = source_intact(record['stage'])
        record['deleted'] = b.delete_profile(name)
    return record


def native_bindings():
    """ctypes table, built only on the --run path. Never reached by default mode or tests."""
    import ctypes as C
    import msvcrt
    from ctypes import wintypes as W

    kernel32 = C.WinDLL('kernel32', use_last_error=True)
    userenv = C.WinDLL('userenv', use_last_error=True)
    advapi32 = C.WinDLL('advapi32', use_last_error=True)
    ole32 = C.WinDLL('ole32', use_last_error=True)

    class SECURITY_CAPABILITIES(C.Structure):
        _fields_ = [('AppContainerSid', C.c_void_p), ('Capabilities', C.c_void_p),
                    ('CapabilityCount', W.DWORD), ('Reserved', W.DWORD)]

    class STARTUPINFOW(C.Structure):
        _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR),
                    ('lpTitle', W.LPWSTR), ('dwX', W.DWORD), ('dwY', W.DWORD),
                    ('dwXSize', W.DWORD), ('dwYSize', W.DWORD), ('dwXCountChars', W.DWORD),
                    ('dwYCountChars', W.DWORD), ('dwFillAttribute', W.DWORD),
                    ('dwFlags', W.DWORD), ('wShowWindow', W.WORD), ('cbReserved2', W.WORD),
                    ('lpReserved2', C.c_void_p), ('hStdInput', W.HANDLE),
                    ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE)]

    class STARTUPINFOEXW(C.Structure):
        _fields_ = [('StartupInfo', STARTUPINFOW), ('lpAttributeList', C.c_void_p)]

    class PROCESS_INFORMATION(C.Structure):
        _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE),
                    ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(C.Structure):
        _fields_ = [('PerProcessUserTimeLimit', W.LARGE_INTEGER),
                    ('PerJobUserTimeLimit', W.LARGE_INTEGER), ('LimitFlags', W.DWORD),
                    ('MinimumWorkingSetSize', C.c_size_t), ('MaximumWorkingSetSize', C.c_size_t),
                    ('ActiveProcessLimit', W.DWORD), ('Affinity', C.c_size_t),
                    ('PriorityClass', W.DWORD), ('SchedulingClass', W.DWORD)]

    class IO_COUNTERS(C.Structure):
        _fields_ = [(n, C.c_ulonglong) for n in 'abcdef']

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(C.Structure):
        _fields_ = [('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
                    ('IoInfo', IO_COUNTERS), ('ProcessMemoryLimit', C.c_size_t),
                    ('JobMemoryLimit', C.c_size_t), ('PeakProcessMemoryUsed', C.c_size_t),
                    ('PeakJobMemoryUsed', C.c_size_t)]

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    EXTENDED_STARTUPINFO_PRESENT = 0x80000
    CREATE_SUSPENDED = 0x4
    DETACHED_PROCESS = 0x8
    CREATE_UNICODE_ENVIRONMENT = 0x400
    STARTF_USESTDHANDLES = 0x100
    ATTR_SECURITY_CAPABILITIES = 0x00020009
    ATTR_HANDLE_LIST = 0x00020002
    HANDLE_FLAG_INHERIT = 0x1
    WAIT_OBJECT_0 = 0x0
    WAIT_TIMEOUT = 0x102
    E_PROFILE_EXISTS = 0x80070000 | 183      # HRESULT_FROM_WIN32(ERROR_ALREADY_EXISTS)
    E_NOT_FOUND = 0x80070490

    CreateAppContainerProfile = userenv.CreateAppContainerProfile
    CreateAppContainerProfile.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_void_p,
                                          W.DWORD, C.POINTER(C.c_void_p)]
    CreateAppContainerProfile.restype = C.c_long
    DeleteAppContainerProfile = userenv.DeleteAppContainerProfile
    DeleteAppContainerProfile.argtypes = [W.LPCWSTR]
    DeleteAppContainerProfile.restype = C.c_long
    GetAppContainerFolderPath = userenv.GetAppContainerFolderPath
    GetAppContainerFolderPath.argtypes = [W.LPCWSTR, C.POINTER(W.LPWSTR)]
    GetAppContainerFolderPath.restype = C.c_long
    ConvertSidToStringSidW = advapi32.ConvertSidToStringSidW
    ConvertSidToStringSidW.argtypes = [C.c_void_p, C.POINTER(W.LPWSTR)]
    ConvertStringSidToSidW = advapi32.ConvertStringSidToSidW
    ConvertStringSidToSidW.argtypes = [W.LPCWSTR, C.POINTER(C.c_void_p)]
    CreateJobObjectW = kernel32.CreateJobObjectW
    CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]
    CreateJobObjectW.restype = W.HANDLE
    SetInformationJobObject = kernel32.SetInformationJobObject
    SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]
    AssignProcessToJobObject = kernel32.AssignProcessToJobObject
    AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
    CreateProcessW = kernel32.CreateProcessW
    CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD,
                               C.c_void_p, W.LPCWSTR, C.POINTER(STARTUPINFOEXW),
                               C.POINTER(PROCESS_INFORMATION)]
    InitializeProcThreadAttributeList = kernel32.InitializeProcThreadAttributeList
    InitializeProcThreadAttributeList.argtypes = [C.c_void_p, W.DWORD, W.DWORD,
                                                  C.POINTER(C.c_size_t)]
    UpdateProcThreadAttribute = kernel32.UpdateProcThreadAttribute
    UpdateProcThreadAttribute.argtypes = [C.c_void_p, W.DWORD, C.c_size_t, C.c_void_p,
                                          C.c_size_t, C.c_void_p, C.c_void_p]
    DeleteProcThreadAttributeList = kernel32.DeleteProcThreadAttributeList
    DeleteProcThreadAttributeList.argtypes = [C.c_void_p]
    ResumeThread = kernel32.ResumeThread
    ResumeThread.argtypes = [W.HANDLE]
    WaitForSingleObject = kernel32.WaitForSingleObject
    WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    GetExitCodeProcess = kernel32.GetExitCodeProcess
    GetExitCodeProcess.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
    CloseHandle = kernel32.CloseHandle
    CloseHandle.argtypes = [W.HANDLE]
    SetHandleInformation = kernel32.SetHandleInformation
    SetHandleInformation.argtypes = [W.HANDLE, W.DWORD, W.DWORD]
    LocalFree = kernel32.LocalFree
    LocalFree.argtypes = [C.c_void_p]
    LocalFree.restype = C.c_void_p
    FreeSid = advapi32.FreeSid
    FreeSid.argtypes = [C.c_void_p]
    FreeSid.restype = C.c_void_p
    CoTaskMemFree = ole32.CoTaskMemFree
    CoTaskMemFree.argtypes = [C.c_void_p]
    CoTaskMemFree.restype = None
    TerminateProcess = kernel32.TerminateProcess
    TerminateProcess.argtypes = [W.HANDLE, W.UINT]
    TerminateProcess.restype = W.BOOL
    ConvertSidToStringSidW.restype = W.BOOL
    ConvertStringSidToSidW.restype = W.BOOL
    SetInformationJobObject.restype = W.BOOL
    AssignProcessToJobObject.restype = W.BOOL
    CreateProcessW.restype = W.BOOL
    InitializeProcThreadAttributeList.restype = W.BOOL
    UpdateProcThreadAttribute.restype = W.BOOL
    DeleteProcThreadAttributeList.restype = None
    ResumeThread.restype = W.DWORD
    WaitForSingleObject.restype = W.DWORD
    GetExitCodeProcess.restype = W.BOOL
    CloseHandle.restype = W.BOOL
    SetHandleInformation.restype = W.BOOL

    def last_error(step):
        return ProbeStepError(step, C.get_last_error())

    def take_string(ptr, free):
        text = C.wstring_at(ptr)
        free(ptr)
        return text

    class NativeBindings:
        def create_profile(self, name):
            psid = C.c_void_p()
            hr = CreateAppContainerProfile(name, name, name, None, 0, C.byref(psid)) & 0xFFFFFFFF
            if hr not in (0, E_PROFILE_EXISTS):
                raise ProbeStepError('profile create', hex(hr))
            out = W.LPWSTR()
            try:
                if not ConvertSidToStringSidW(psid, C.byref(out)):
                    raise last_error('ConvertSidToStringSidW')
                sid_str = take_string(out, LocalFree)
            finally:
                FreeSid(psid)
            # UNVERIFIED on this host: the profile folder the child sees as its AppContainer
            # folder is taken as the probe root (TEMP, TMP and CLAUDE_CONFIG_DIR go under it)
            folder = W.LPWSTR()
            hr = GetAppContainerFolderPath(sid_str, C.byref(folder)) & 0xFFFFFFFF
            if hr != 0:
                raise ProbeStepError('profile folder', hex(hr))
            return sid_str, Path(take_string(folder, CoTaskMemFree))

        def create_job(self):
            h = CreateJobObjectW(None, None)
            if not h:
                raise last_error('CreateJobObjectW')
            info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not SetInformationJobObject(h, JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                           C.byref(info), C.sizeof(info)):
                raise last_error('SetInformationJobObject')
            return h

        def create_suspended(self, argv, env, cwd, sid_str, stdout_path):
            sid = C.c_void_p()
            if not ConvertStringSidToSidW(sid_str, C.byref(sid)):
                raise last_error('ConvertStringSidToSidW')
            # stdout and stderr go to their own files under the probe root (the version
            # check reads stdout only); the handle list limits inheritance
            fh = open(str(stdout_path), 'wb')
            fe = open(str(stdout_path) + '.err', 'wb')
            attrs = None
            try:
                hout = W.HANDLE(msvcrt.get_osfhandle(fh.fileno()))
                herr = W.HANDLE(msvcrt.get_osfhandle(fe.fileno()))
                for h in (hout, herr):
                    if not SetHandleInformation(h, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT):
                        raise last_error('SetHandleInformation')
                caps = SECURITY_CAPABILITIES(sid, None, 0, 0)         # zero capability SIDs
                size = C.c_size_t(0)
                InitializeProcThreadAttributeList(None, 2, 0, C.byref(size))
                attrs = (C.c_byte * size.value)()
                if not InitializeProcThreadAttributeList(attrs, 2, 0, C.byref(size)):
                    raise last_error('InitializeProcThreadAttributeList')
                handles = (W.HANDLE * 2)(hout, herr)
                if not UpdateProcThreadAttribute(attrs, 0, ATTR_SECURITY_CAPABILITIES,
                                                 C.byref(caps), C.sizeof(caps), None, None):
                    raise last_error('UpdateProcThreadAttribute(capabilities)')
                if not UpdateProcThreadAttribute(attrs, 0, ATTR_HANDLE_LIST, handles,
                                                 C.sizeof(handles), None, None):
                    raise last_error('UpdateProcThreadAttribute(handles)')
                si = STARTUPINFOEXW()
                si.StartupInfo.cb = C.sizeof(STARTUPINFOEXW)
                si.StartupInfo.dwFlags = STARTF_USESTDHANDLES
                si.StartupInfo.hStdOutput = hout
                si.StartupInfo.hStdError = herr
                si.lpAttributeList = C.cast(attrs, C.c_void_p)
                block = C.create_unicode_buffer(
                    ''.join('%s=%s\0' % kv for kv in sorted(env.items())) + '\0')
                command = C.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in argv]))
                pi = PROCESS_INFORMATION()
                flags = (EXTENDED_STARTUPINFO_PRESENT | CREATE_SUSPENDED | DETACHED_PROCESS
                         | CREATE_UNICODE_ENVIRONMENT)
                ok = CreateProcessW(None, command, None, None, True, flags, block, str(cwd),
                                    C.byref(si), C.byref(pi))
                if not ok:
                    raise last_error('CreateProcessW')
                return {'process': pi.hProcess, 'thread': pi.hThread, 'pid': pi.dwProcessId}
            finally:
                if attrs is not None:
                    DeleteProcThreadAttributeList(attrs)
                fh.close()
                fe.close()
                LocalFree(sid)

        def assign(self, job, proc):
            if not AssignProcessToJobObject(job, proc['process']):
                raise last_error('AssignProcessToJobObject')

        def resume(self, proc):
            if ResumeThread(proc['thread']) == 0xFFFFFFFF:
                raise last_error('ResumeThread')
            CloseHandle(proc['thread'])

        def abandon(self, proc):
            # a child that could not join the Job must not live on; closes both handles
            TerminateProcess(proc['process'], 1)
            CloseHandle(proc['thread'])
            CloseHandle(proc['process'])

        def wait(self, proc, seconds):
            try:
                rc = WaitForSingleObject(proc['process'], seconds * 1000)
                if rc == WAIT_TIMEOUT:
                    return None
                if rc != WAIT_OBJECT_0:
                    raise last_error('WaitForSingleObject')
                code = W.DWORD()
                if not GetExitCodeProcess(proc['process'], C.byref(code)):
                    raise last_error('GetExitCodeProcess')
                return code.value
            finally:
                CloseHandle(proc['process'])

        def close_job(self, job):
            CloseHandle(job)

        def delete_profile(self, name):
            hr = DeleteAppContainerProfile(name) & 0xFFFFFFFF
            return hr in (0, E_NOT_FOUND)

    return NativeBindings()


def main(argv=None, *, bindings_factory=None, owner=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--cli', default=None, help='path to the Claude CLI (default: PATH lookup)')
    ap.add_argument('--out', default=None, help='JSON record path, outside the probe root')
    args = ap.parse_args(argv)

    cli = args.cli or shutil.which('claude') or 'claude'
    if not args.run:
        for step in plan(cli):
            print(step)
        return 0

    if cli.lower().endswith(('.cmd', '.bat', '.ps1')):
        print('refused: pass the native claude.exe with --cli, not a shim')
        return 2
    supplied = os.environ.get(OWNER_ENV)
    if not supplied:
        print('refused: %s is not set' % OWNER_ENV)
        return 2
    if supplied != (owner or owner_commit)():
        print('refused: %s does not match the commit of %s' % (OWNER_ENV, DOC))
        return 2

    b = (bindings_factory or native_bindings)()
    record = {'probe': 'N-d0', 'cli': cli}
    try:
        run_probe(b, cli, record)
    except Exception as exc:  # recorded as INCONCLUSIVE, never hidden
        record.setdefault('verdict', verdict_so_far(record))
        record['exception'] = type(exc).__name__
    out = Path(args.out or os.path.join(os.environ.get('TEMP', '.'), 'archeus-nd0-record.json'))
    out.write_text(json.dumps(record, indent=2), encoding='utf-8')
    print(json.dumps({'verdict': record.get('verdict'), 'out': str(out)}))
    return 2 if record.get('verdict') == FAIL else 0


if __name__ == '__main__':
    sys.exit(main())
