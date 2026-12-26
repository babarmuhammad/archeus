"""The one writer of access lists (card fyq1821). No test here reaches Windows: the writer is
handed a made-up file system that answers its calls, and `WinDLL` refuses."""
import ast
import ctypes as c
import os
import struct

import pytest

from archeus.node import appcontainer_acl as A
from archeus.node import isolation as iso
from archeus.node import mxc

PACKAGE = 'S-1-15-2-1-2-3-4-5-6-7'
OTHER = 'S-1-15-2-9-9-9-9-9-9-9'
USERS = 'S-1-5-32-545'
FOLDER = 'C:\\home\\exec\\req'
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))


@pytest.fixture(autouse=True)
def no_dll(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError('a real DLL was asked for: %r' % (a,))
    monkeypatch.setattr(c, 'WinDLL', refuse, raising=False)


# ── access lists ──

def sid(text):
    parts = [int(p) for p in text.split('-')[2:]]
    return (bytes([1, len(parts) - 1]) + parts[0].to_bytes(6, 'big')
            + b''.join(p.to_bytes(4, 'little') for p in parts[1:]))


def ace(who, mask=0x1200A9, kind=0, flags=3):
    body = struct.pack('<I', mask) + sid(who)
    return struct.pack('<BBH', kind, flags, 4 + len(body)) + body


def raw(kind, flags=0, body=b'\1\0\0\0' * 5):
    """An entry of a kind the writer does not know."""
    return struct.pack('<BBH', kind, flags, 4 + len(body)) + body


def acl(*entries, revision=2, slack=b'', count=None, size=None):
    body = b''.join(entries) + slack
    return struct.pack('<BBHHH', revision, 0, 8 + len(body) if size is None else size,
                       len(entries) if count is None else count, 0) + body


# ── the made-up Windows ──

class Node:
    def __init__(self, ident, dacl, *, folder=True, link=None):
        self.id, self.dacl, self.folder, self.link = ident, dacl, folder, link
        self.control = 0x8004       # self-relative, a list present, not protected


class Windows:
    """`broken[i]` breaks the i-th call: 'refuse' answers as a failing call, 'raise' raises."""
    VOLUME = 0x1122334455667788

    def __init__(self):
        self.nodes, self.next = {}, 1
        self.calls, self.broken, self.open, self.memory = [], {}, {}, {}
        self.wrote, self.wrong, self.keep = [], [], []
        for path in ('C:', 'C:\\home', 'C:\\home\\exec', FOLDER):
            self.make(path)

    def make(self, path, dacl=None, **kw):
        self.next += 1
        node = Node(self.next, acl(ace(USERS)) if dacl is None else dacl, **kw)
        self.nodes[path] = node
        return node

    def move(self, old, new):
        for path in [p for p in self.nodes if p == old or p.startswith(old + '\\')]:
            self.nodes[new + path[len(old):]] = self.nodes.pop(path)

    def resolve(self, path, follow=True):
        """The path a name really reaches: the exact one, else one differing in case."""
        done = ''
        parts = path.split('\\')
        for i, part in enumerate(parts):
            want = part if not done else done + '\\' + part
            found = want if want in self.nodes else next(
                (p for p in self.nodes if p.casefold() == want.casefold()), None)
            if found is None:
                return None
            link = self.nodes[found].link
            if link is not None and (follow or i + 1 < len(parts)):
                found = self.resolve(link)
            done = found
        return done

    def _give(self, path):
        self.next += 1
        self.open[self.next] = (path, self.nodes[path]) if path else (None, None)
        return self.next

    def _call(self, name, release=False):
        how = None if release else self.broken.get(len(self.calls))
        self.calls.append(name)
        if how == 'raise':
            raise OSError('broken %s' % name)
        return how == 'refuse'

    def last_error(self):
        return 5

    def CreateFileW(self, path, access, share, security, disposition, flags, template):
        self.flags = (access, share, disposition, flags)
        if self._call('CreateFileW'):
            return c.c_void_p(-1).value
        found = self.resolve(path, follow=not flags & 0x00200000)
        return c.c_void_p(-1).value if found is None else self._give(found)

    def OpenFileById(self, hint, descriptor, access, share, security, flags):
        self.flags = (access, share, 3, flags)
        d = descriptor._obj
        assert d.size == c.sizeof(d) and d.type == 2 and hint in self.open
        if self._call('OpenFileById'):
            return c.c_void_p(-1).value
        wanted = int.from_bytes(bytes(d.id), 'little')
        for path, node in self.nodes.items():
            if node.id == wanted:
                return self._give(path)
        return c.c_void_p(-1).value

    def GetFileInformationByHandleEx(self, handle, kind, out, size):
        if self._call('GetFileInformationByHandleEx'):
            return 0
        path, node = self.open[handle]
        info = out._obj
        assert size == c.sizeof(info)
        if kind == 9:
            info.attributes = (0x10 if node.folder else 0x80) | (0x400 if node.link else 0)
        else:
            assert kind == 18
            info.volume = self.VOLUME
            info.id[:] = node.id.to_bytes(16, 'little')
        return 1

    def GetFinalPathNameByHandleW(self, handle, buffer, length, flags):
        if self._call('GetFinalPathNameByHandleW'):
            return 0
        path = next(p for p, n in self.nodes.items() if n is self.open[handle][1])
        buffer.value = '\\\\?\\' + path
        return len(buffer.value)

    def GetSecurityInfo(self, handle, kind, info, owner, group, dacl, sacl, descriptor):
        assert (kind, info) == (1, 4)
        if self._call('GetSecurityInfo'):
            return 5
        node = self.open[handle][1]
        token = self._give(None)
        self.open.pop(token)
        self.memory[token] = node
        descriptor._obj.value = token
        if node.dacl is not None:
            buffer = c.create_string_buffer(node.dacl, len(node.dacl))
            self.keep.append(buffer)
            dacl._obj.value = c.addressof(buffer)
        return 0

    def GetSecurityDescriptorControl(self, descriptor, control, revision):
        if self._call('GetSecurityDescriptorControl'):
            return 0
        control._obj.value = self.memory[descriptor.value].control
        revision._obj.value = 1
        return 1

    def SetSecurityInfo(self, handle, kind, info, owner, group, dacl, sacl):
        assert (kind, owner, group, sacl) == (1, None, None, None)
        if self._call('SetSecurityInfo'):
            return 5
        node = self.open[handle][1]
        size = struct.unpack_from('<H', c.string_at(c.addressof(dacl), 8), 2)[0]
        node.dacl = c.string_at(c.addressof(dacl), size)
        self.wrote.append((node, info, node.dacl))
        return 0

    def LocalFree(self, address):
        self._call('LocalFree', release=True)
        if self.memory.pop(address.value, None) is None:
            self.wrong.append('freed what was not given')

    def CloseHandle(self, handle):
        self._call('CloseHandle', release=True)
        if self.open.pop(handle, None) is None:
            self.wrong.append('closed twice or never opened')
        return 1


@pytest.fixture
def windows():
    w = Windows()
    yield w
    assert (w.open, w.memory, w.wrong) == ({}, {}, [])


def grant(windows, path=FOLDER, access='rw', who=PACKAGE):
    with A.AclWriter(windows).open(path) as folder:
        folder.grant(who, access)
    return folder


def refused(windows, call):
    before = [(n, n.dacl) for n in windows.nodes.values()]
    with pytest.raises(A.AclError) as err:
        call()
    assert windows.wrote == [] and [(n, n.dacl) for n in windows.nodes.values()] == before
    return str(err.value)


# ── 1. the folder that is checked is the folder that is written ──

def test_the_folder_is_opened_without_following_links(windows):
    grant(windows)
    access, share, disposition, flags = windows.flags
    assert access == 0x20000 | 0x40000 | 0x80 and share == 7 and disposition == 3
    assert flags == 0x02000000 | 0x00200000


@pytest.mark.parametrize('swapped', ['the folder', 'a folder above it'])
def test_a_folder_swapped_for_a_link_is_refused(windows, swapped):
    moved = FOLDER if swapped == 'the folder' else 'C:\\home\\exec'
    windows.make('C:\\outside')
    windows.make('C:\\outside\\req')
    windows.move(moved, moved + '.aside')
    windows.make(moved, link='C:\\outside')
    refused(windows, lambda: grant(windows))


def test_the_write_goes_to_the_checked_folder_whatever_the_path_names_by_then(windows):
    checked = windows.nodes[FOLDER]
    with A.AclWriter(windows).open(FOLDER) as folder:
        windows.move(FOLDER, FOLDER + '.aside')
        other = windows.make(FOLDER)
        folder.grant(PACKAGE, 'rw')
    assert [n for n, _, _ in windows.wrote] == [checked] and other.dacl == acl(ace(USERS))


def test_a_file_is_refused(windows):
    windows.make('C:\\home\\exec\\note', folder=False)
    refused(windows, lambda: grant(windows, 'C:\\home\\exec\\note'))


def test_a_name_that_reaches_a_folder_spelled_otherwise_is_refused(windows):
    refused(windows, lambda: grant(windows, 'C:\\home\\exec\\REQ'))


def test_of_two_folders_differing_in_case_only_the_named_one_is_written(windows):
    other = windows.make('C:\\home\\exec\\Req')
    grant(windows, 'C:\\home\\exec\\Req')
    assert [n for n, _, _ in windows.wrote] == [other]


# ── 2. a renamed folder is found by its identity ──

def test_a_renamed_folder_is_found_and_cleared(windows):
    ident = grant(windows).id
    node = windows.nodes[FOLDER]
    windows.move(FOLDER, 'C:\\home\\exec\\elsewhere')
    windows.make(FOLDER)
    with A.AclWriter(windows).find(ident, 'C:\\home') as folder:
        assert folder.path == 'C:\\home\\exec\\elsewhere' and folder.id == ident
        folder.revoke(PACKAGE)
    assert node.dacl == acl(ace(USERS)) and windows.nodes[FOLDER].dacl == acl(ace(USERS))


@pytest.mark.parametrize('how', ['gone', 'another volume', 'not a folder'])
def test_a_folder_that_cannot_be_found_is_an_error(windows, how):
    ident = grant(windows).id
    windows.wrote.clear()
    if how == 'gone':
        del windows.nodes[FOLDER]
    elif how == 'another volume':
        windows.VOLUME = 5
    else:
        windows.nodes[FOLDER].folder = False
    refused(windows, lambda: A.AclWriter(windows).find(ident, 'C:\\home'))


def test_a_folder_found_elsewhere_without_an_entry_is_not_written(windows):
    """Unless it is where it was logged: a write that was cut short is made again there."""
    with A.AclWriter(windows).open(FOLDER) as folder:
        folder.revoke(PACKAGE)
    assert windows.wrote == []
    with A.AclWriter(windows).open(FOLDER) as folder:
        folder.revoke(PACKAGE, again=True)
    assert [d for _, _, d in windows.wrote] == [acl(ace(USERS))]


# ── 6. only this identity's own entries ──

DENY, MINE_INHERITED = ace(USERS, kind=1), ace(PACKAGE, 0x1F01FF, flags=0x13)
KEPT = (DENY, raw(5), ace(OTHER, 0x1301BF), raw(0x11), ace(PACKAGE, kind=1), ace(PACKAGE, kind=9),
        ace(USERS, 0x1F01FF))
INHERITED = (MINE_INHERITED, ace(USERS, flags=0x13), raw(7, flags=0x10))


@pytest.mark.parametrize('access,mask', [('rw', 0x1301BF), ('rx', 0x1200A9)])
def test_one_entry_with_exactly_the_rules_mask_is_added_before_the_inherited(windows, access,
                                                                             mask):
    node = windows.nodes[FOLDER]
    node.dacl = acl(*KEPT, *INHERITED, revision=4)
    grant(windows, access=access)
    new = ace(PACKAGE, mask)
    assert node.dacl == acl(*KEPT, new, *INHERITED, revision=4)
    grant(windows, access=access)                       # again: the same list
    assert node.dacl == acl(*KEPT, new, *INHERITED, revision=4)
    with A.AclWriter(windows).open(FOLDER) as folder:
        folder.revoke(PACKAGE)
    assert node.dacl == acl(*KEPT, *INHERITED, revision=4)


def test_an_older_entry_of_this_identity_is_replaced(windows):
    node = windows.nodes[FOLDER]
    node.dacl = acl(ace(PACKAGE, 0x1F01FF), ace(OTHER), ace(PACKAGE, 0x1200A9, flags=0))
    grant(windows)
    assert node.dacl == acl(ace(OTHER), ace(PACKAGE, 0x1301BF))


@pytest.mark.parametrize('access', ['rw', 'rx'])
def test_the_boundary_reads_the_entry_as_the_grant_it_asked_for(windows, access):
    grant(windows, access=access)
    data = windows.nodes[FOLDER].dacl
    reader = iso.DaclReaders()
    entries, at = [], 8
    while at < len(data):
        size = struct.unpack_from('<H', data, at + 2)[0]
        entries.append(iso.parse_ace(data[at:at + size]))
        at += size
    reader.dacl = lambda path: entries
    assert reader.grant_established(FOLDER, PACKAGE, access)


@pytest.mark.parametrize('control,info', [(0x8004, 0x20000004), (0x9004, 0x80000004)])
def test_the_protected_flag_is_handed_back_as_it_was(windows, control, info):
    windows.nodes[FOLDER].control = control
    grant(windows)
    assert [i for _, i, _ in windows.wrote] == [info]


UNREADABLE = {
    'no list': None, 'short header': b'\2\0\7\0\0\0\0\0', 'another revision': acl(revision=9),
    'count past the end': acl(ace(USERS), count=2),
    'entry past the end': acl(struct.pack('<BBH', 0, 0, 400) + b'\0' * 12),
    'an entry of no size': acl(struct.pack('<BBH', 0, 0, 0)),
    'an unaligned entry': acl(struct.pack('<BBH', 0, 0, 6) + b'\0\0'),
    'bytes no entry covers': acl(ace(USERS), slack=b'\1\0\0\0'),
    'too long once added to': acl(raw(5, body=b'\0' * 65508)),
}


@pytest.mark.parametrize('how', UNREADABLE)
def test_a_list_that_cannot_be_read_in_full_is_never_rewritten(windows, how):
    windows.nodes[FOLDER].dacl = UNREADABLE[how]
    refused(windows, lambda: grant(windows))


def test_a_list_marked_absent_is_never_rewritten(windows):
    windows.nodes[FOLDER].control = 0x8000
    refused(windows, lambda: grant(windows))


def test_unused_room_at_the_end_of_a_list_is_no_entry(windows):
    windows.nodes[FOLDER].dacl = acl(ace(USERS), slack=b'\0' * 8)
    grant(windows)
    assert windows.nodes[FOLDER].dacl == acl(ace(USERS), ace(PACKAGE, 0x1301BF))


@pytest.mark.parametrize('who', ['S-1-1-0', 'S-1-5-18', 'S-1-15-2-1', 'S-1-15-2-2',
                                 'S-1-15-3-1-2-3-4-5-6-7', PACKAGE + '-8', 'garbage', '', None])
def test_only_a_package_sid_is_written(windows, who):
    refused(windows, lambda: grant(windows, who=who))


def test_only_the_two_accesses_are_written(windows):
    refused(windows, lambda: grant(windows, access='full'))


# ── 9. nothing is left open ──

def _everything(windows):
    ident = grant(windows).id
    with A.AclWriter(windows).find(ident, 'C:\\home') as folder:
        folder.revoke(PACKAGE)


def test_every_broken_call_is_an_error_and_leaves_nothing_open():
    whole = Windows()
    _everything(whole)
    calls = [i for i, name in enumerate(whole.calls) if name not in ('CloseHandle', 'LocalFree')]
    assert len(calls) == 15         # 4 to open, 3 to grant, 5 to find, 3 to revoke
    for at in calls:
        for how in ('refuse', 'raise'):
            w = Windows()
            w.broken = {at: how}
            with pytest.raises((A.AclError, OSError)):
                _everything(w)
            assert (w.open, w.memory, w.wrong) == ({}, {}, []), (at, how, w.calls)


# ── the calls as they would be bound ──

def test_the_argument_types_and_structure_sizes_are_pinned():
    wide, p, d, h = c.c_wchar_p, c.c_void_p, A.DWORD, A.HANDLE
    ptr = c.POINTER
    assert A.SIGNATURES == {
        'kernel32': {
            'CreateFileW': ([wide, d, d, p, d, d, h], h),
            'OpenFileById': ([h, ptr(A.FILE_ID_DESCRIPTOR), d, d, p, d], h),
            'GetFileInformationByHandleEx': ([h, c.c_int, p, d], A.BOOL),
            'GetFinalPathNameByHandleW': ([h, wide, d, d], d),
            'CloseHandle': ([h], A.BOOL), 'LocalFree': ([p], p)},
        'advapi32': {
            'GetSecurityInfo': ([h, c.c_int, d, p, p, ptr(p), p, ptr(p)], d),
            'GetSecurityDescriptorControl': ([p, ptr(c.c_uint16), ptr(d)], A.BOOL),
            'SetSecurityInfo': ([h, c.c_int, d, p, p, p, p], d)}}
    assert (c.sizeof(d), c.sizeof(h)) == (4, c.sizeof(p))
    assert [c.sizeof(s) for s in (A.FILE_ATTRIBUTE_TAG_INFO, A.FILE_ID_INFO,
                                  A.FILE_ID_DESCRIPTOR)] == [8, 24, 24]
    assert A.FILE_ID_DESCRIPTOR.id.offset == 8 and A.FILE_ID_INFO.id.offset == 8


def test_without_bindings_there_is_no_writer():
    with pytest.raises(A.AclError):
        A.AclWriter(None)
    with pytest.raises(TypeError):
        A.AclWriter()


def test_the_real_calls_are_closed():
    assert mxc.NATIVE_RUN_ENABLED is False
    with pytest.raises(A.AclError):
        A.real_api()                        # before any DLL: `no_dll` would say otherwise


def _imported(path):
    with open(path, encoding='utf-8') as f:
        nodes = [n for n in ast.walk(ast.parse(f.read()))
                 if isinstance(n, (ast.Import, ast.ImportFrom))]
    return ({a.name.rpartition('.')[2] for n in nodes for a in n.names}
            | {n.module.rpartition('.')[2] for n in nodes
               if isinstance(n, ast.ImportFrom) and n.module})


def test_nothing_in_the_product_builds_the_writer():
    used = [name for dirpath, _, files in os.walk(os.path.join(ROOT, 'archeus'))
            for name in files if name.endswith('.py')
            and 'appcontainer_acl' in _imported(os.path.join(dirpath, name))]
    assert used == []


def test_the_writer_calls_back_into_neither_the_log_nor_isolation():
    named = _imported(A.__file__)
    assert not named & {'appcontainer_grants', 'isolation', 'appcontainer_boundary'}, named


# ── 7. what is inside ──

def test_only_the_folder_itself_is_written_and_windows_hands_it_on(windows):
    """Copies inside are Windows' to make and to take back, through the one call that does so:
    the writer opens, lists and writes nothing below the folder."""
    inside = windows.make(FOLDER + '\\file', acl(ace(PACKAGE, 0x1301BF, flags=0x10)), folder=False)
    ident = grant(windows).id
    with A.AclWriter(windows).find(ident, 'C:\\home') as folder:
        folder.revoke(PACKAGE)
    assert [n for n, _, _ in windows.wrote] == [windows.nodes[FOLDER]] * 2
    assert inside.dacl == acl(ace(PACKAGE, 0x1301BF, flags=0x10))
    assert windows.calls.count('CreateFileW') == 2          # the folder, and where to look from
