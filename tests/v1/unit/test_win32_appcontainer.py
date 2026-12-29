import ctypes as c
import importlib
import sys

import pytest

MODULE = 'archeus.node.win32_appcontainer'
DWORD = c.c_uint32
BOOL = c.c_int
HANDLE = c.c_void_p
PTR = c.c_void_p
SIZE = c.c_size_t

def expected(mod):
    return {
        'userenv': {
            'CreateAppContainerProfile': (
                [c.c_wchar_p, c.c_wchar_p, c.c_wchar_p, PTR, DWORD, c.POINTER(PTR)], c.c_long),
            'DeriveAppContainerSidFromAppContainerName': (
                [c.c_wchar_p, c.POINTER(PTR)], c.c_long),
            'DeleteAppContainerProfile': ([c.c_wchar_p], c.c_long),
            'GetAppContainerFolderPath': ([c.c_wchar_p, c.POINTER(c.c_wchar_p)], c.c_long),
        },
        'kernel32': {
            'CreateJobObjectW': ([PTR, c.c_wchar_p], HANDLE),
            'SetInformationJobObject': ([HANDLE, c.c_int, PTR, DWORD], BOOL),
            'AssignProcessToJobObject': ([HANDLE, HANDLE], BOOL),
            'CreateProcessW': ([c.c_wchar_p, c.c_wchar_p, PTR, PTR, BOOL, DWORD, PTR,
                                c.c_wchar_p, c.POINTER(mod.StartupInfoEx),
                                c.POINTER(mod.ProcessInformation)], BOOL),
            'ResumeThread': ([HANDLE], DWORD),
            'InitializeProcThreadAttributeList': ([PTR, DWORD, DWORD, c.POINTER(SIZE)], BOOL),
            'UpdateProcThreadAttribute': ([PTR, DWORD, SIZE, PTR, SIZE, PTR, PTR], BOOL),
            'DeleteProcThreadAttributeList': ([PTR], None),
            'CreatePipe': ([c.POINTER(HANDLE), c.POINTER(HANDLE), PTR, DWORD], BOOL),
            'SetHandleInformation': ([HANDLE, DWORD, DWORD], BOOL),
            'CloseHandle': ([HANDLE], BOOL),
            'LocalFree': ([PTR], PTR),
            'GetProcessTimes': ([HANDLE] + [c.POINTER(mod.FileTime)] * 4, BOOL),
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
    }


class FakeFunction:
    def __init__(self, name):
        self.name = name
        self.argtypes = None
        self.restype = 'unset'

    def __call__(self, *args):
        raise AssertionError(f'{self.name} was called')


class FakeLibrary:
    def __init__(self):
        self.functions = {}

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return self.functions.setdefault(name, FakeFunction(name))


@pytest.fixture
def fake_dlls(monkeypatch):
    libraries = {}

    def windll(name, **_):
        return libraries.setdefault(name, FakeLibrary())

    monkeypatch.setattr(c, 'WinDLL', windll, raising=False)
    return libraries


@pytest.fixture
def module(monkeypatch, fake_dlls):
    monkeypatch.delitem(sys.modules, MODULE, raising=False)
    mod = importlib.import_module(MODULE)
    yield mod
    mod.api.cache_clear()


def test_import_loads_no_dll(monkeypatch):
    def refuse(name, **_):
        raise AssertionError(f'import loaded {name}')

    monkeypatch.setattr(c, 'WinDLL', refuse, raising=False)
    monkeypatch.delitem(sys.modules, MODULE, raising=False)
    mod = importlib.import_module(MODULE)
    mod.api.cache_clear()


def test_every_function_bound_with_argtypes_and_restype(module, fake_dlls):
    bound = module.api()
    for dll, signatures in expected(module).items():
        for name, (argtypes, restype) in signatures.items():
            fn = getattr(bound, name)
            assert fn.argtypes == argtypes, name
            assert fn.restype == restype, name
            assert fake_dlls[dll].functions[name] is fn


def test_security_capabilities_attribute_constant(module):
    assert module.ATTR_SECURITY_CAPABILITIES == 0x00020009


@pytest.mark.skipif(c.sizeof(c.c_void_p) != 8, reason='64-bit layouts')
@pytest.mark.parametrize('struct_name, size', [
    ('SECURITY_CAPABILITIES', 24),
    ('FileTime', 8),
    ('StartupInfoEx', 112),
    ('ProcessInformation', 24),
    ('OVERLAPPED', 32),
    ('ACL_SIZE_INFORMATION', 12),
    ('JOBOBJECT_BASIC_LIMIT_INFORMATION', 64),
    ('IO_COUNTERS', 48),
    ('JOBOBJECT_EXTENDED_LIMIT_INFORMATION', 144),
])
def test_struct_sizes_64bit(module, struct_name, size):
    assert c.sizeof(getattr(module, struct_name)) == size
