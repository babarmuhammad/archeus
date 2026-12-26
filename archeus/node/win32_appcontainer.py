"""Win32 AppContainer, Job Object and thread-attribute definitions (ADR-0054 slice 4).

Signatures only: nothing here creates a profile, a Job, a process or a pipe. The DLLs load on the
first call to api(), so importing this module is safe on any host.
"""
import ctypes as c
import types
from functools import lru_cache

from archeus.node.win32_mxc import (BOOL, DWORD, HANDLE, PTR, SIZE, FileTime,
                                    ProcessInformation, StartupInfoEx)

ATTR_HANDLE_LIST = 0x00020002
ATTR_SECURITY_CAPABILITIES = 0x00020009
ATTR_JOB_LIST = 0x0002000D
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9


class SECURITY_CAPABILITIES(c.Structure):
    _fields_ = [('AppContainerSid', PTR), ('Capabilities', PTR),
                ('CapabilityCount', DWORD), ('Reserved', DWORD)]


class JOBOBJECT_BASIC_LIMIT_INFORMATION(c.Structure):
    _fields_ = [('PerProcessUserTimeLimit', c.c_int64), ('PerJobUserTimeLimit', c.c_int64),
                ('LimitFlags', DWORD), ('MinimumWorkingSetSize', SIZE),
                ('MaximumWorkingSetSize', SIZE), ('ActiveProcessLimit', DWORD),
                ('Affinity', SIZE), ('PriorityClass', DWORD), ('SchedulingClass', DWORD)]


class IO_COUNTERS(c.Structure):
    _fields_ = [('ReadOperationCount', c.c_uint64), ('WriteOperationCount', c.c_uint64),
                ('OtherOperationCount', c.c_uint64), ('ReadTransferCount', c.c_uint64),
                ('WriteTransferCount', c.c_uint64), ('OtherTransferCount', c.c_uint64)]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(c.Structure):
    _fields_ = [('BasicLimitInformation', JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ('IoInfo', IO_COUNTERS), ('ProcessMemoryLimit', SIZE),
                ('JobMemoryLimit', SIZE), ('PeakProcessMemoryUsed', SIZE),
                ('PeakJobMemoryUsed', SIZE)]


class OVERLAPPED(c.Structure):
    _fields_ = [('internal', SIZE), ('internal_high', SIZE), ('offset', DWORD),
                ('offset_high', DWORD), ('event', HANDLE)]


class ACL_SIZE_INFORMATION(c.Structure):
    _fields_ = [('count', DWORD), ('in_use', DWORD), ('free', DWORD)]


# UpdateProcThreadAttribute: Attribute is DWORD_PTR in the Microsoft signature, as win32_mxc
# binds it (not DWORD). ResumeThread returns DWORD: its caller compares against 0xFFFFFFFF.
SIGNATURES = {
    'userenv': {
        'CreateAppContainerProfile': (
            [c.c_wchar_p, c.c_wchar_p, c.c_wchar_p, PTR, DWORD, c.POINTER(PTR)], c.c_long),
        'DeriveAppContainerSidFromAppContainerName': ([c.c_wchar_p, c.POINTER(PTR)], c.c_long),
        'DeleteAppContainerProfile': ([c.c_wchar_p], c.c_long),
        'GetAppContainerFolderPath': ([c.c_wchar_p, c.POINTER(c.c_wchar_p)], c.c_long),
    },
    'advapi32': {
        'ConvertSidToStringSidW': ([PTR, c.POINTER(PTR)], BOOL),
        'ConvertStringSidToSidW': ([c.c_wchar_p, c.POINTER(PTR)], BOOL),
        'FreeSid': ([PTR], PTR),
        'OpenProcessToken': ([HANDLE, DWORD, c.POINTER(HANDLE)], BOOL),
        'GetTokenInformation': ([HANDLE, c.c_int, PTR, DWORD, c.POINTER(DWORD)], BOOL),
        'ConvertStringSecurityDescriptorToSecurityDescriptorW': (
            [c.c_wchar_p, DWORD, c.POINTER(PTR), c.POINTER(DWORD)], BOOL),
        'GetSecurityInfo': (
            [HANDLE, c.c_int, DWORD, PTR, PTR, c.POINTER(PTR), PTR, c.POINTER(PTR)], DWORD),
        'GetAclInformation': ([PTR, PTR, DWORD, c.c_int], BOOL),
        'GetAce': ([PTR, DWORD, c.POINTER(PTR)], BOOL),
    },
    'ole32': {
        'CoTaskMemFree': ([PTR], None),
    },
    'kernel32': {
        'CreateJobObjectW': ([PTR, c.c_wchar_p], HANDLE),
        'SetInformationJobObject': ([HANDLE, c.c_int, PTR, DWORD], BOOL),
        'AssignProcessToJobObject': ([HANDLE, HANDLE], BOOL),
        'CreateProcessW': ([c.c_wchar_p, c.c_wchar_p, PTR, PTR, BOOL, DWORD, PTR,
                            c.c_wchar_p, c.POINTER(StartupInfoEx),
                            c.POINTER(ProcessInformation)], BOOL),
        'ResumeThread': ([HANDLE], DWORD),
        'InitializeProcThreadAttributeList': ([PTR, DWORD, DWORD, c.POINTER(SIZE)], BOOL),
        'UpdateProcThreadAttribute': ([PTR, DWORD, SIZE, PTR, SIZE, PTR, PTR], BOOL),
        'DeleteProcThreadAttributeList': ([PTR], None),
        'CreatePipe': ([c.POINTER(HANDLE), c.POINTER(HANDLE), PTR, DWORD], BOOL),
        'SetHandleInformation': ([HANDLE, DWORD, DWORD], BOOL),
        'CloseHandle': ([HANDLE], BOOL),
        'LocalFree': ([PTR], PTR),
        'GetProcessTimes': ([HANDLE] + [c.POINTER(FileTime)] * 4, BOOL),
        'IsProcessInJob': ([HANDLE, HANDLE, c.POINTER(BOOL)], BOOL),
        'WaitForSingleObject': ([HANDLE, DWORD], DWORD),
        'GetExitCodeProcess': ([HANDLE, c.POINTER(DWORD)], BOOL),
        'TerminateProcess': ([HANDLE, DWORD], BOOL),
        'CreateNamedPipeW': ([c.c_wchar_p] + [DWORD] * 6 + [PTR], HANDLE),
        'CreateFileW': ([c.c_wchar_p, DWORD, DWORD, PTR, DWORD, DWORD, HANDLE], HANDLE),
        'ConnectNamedPipe': ([HANDLE, PTR], BOOL),
        'GetNamedPipeClientProcessId': ([HANDLE, c.POINTER(DWORD)], BOOL),
        'GetCurrentProcess': ([], HANDLE),
        'CreateEventW': ([PTR, BOOL, BOOL, c.c_wchar_p], HANDLE),
        'ReadFile': ([HANDLE, PTR, DWORD, c.POINTER(DWORD), PTR], BOOL),
        'WriteFile': ([HANDLE, PTR, DWORD, c.POINTER(DWORD), PTR], BOOL),
        'GetOverlappedResult': ([HANDLE, PTR, c.POINTER(DWORD), BOOL], BOOL),
        'CancelIoEx': ([HANDLE, PTR], BOOL),
    },
}


@lru_cache(maxsize=1)
def api():
    bound = {}
    for dll, signatures in SIGNATURES.items():
        lib = c.WinDLL(dll, use_last_error=True)
        for name, (argtypes, restype) in signatures.items():
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = argtypes, restype
            bound[name] = fn
    return types.SimpleNamespace(**bound)
