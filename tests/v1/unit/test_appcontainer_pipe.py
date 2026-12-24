"""Core's pipe to one isolated execution (fyq1792). No test here reaches Windows: api() is a
recorder that raises on a function it was not told about, and WinDLL refuses."""
import ctypes as c
import gc
import importlib
import io
import os
import struct
import threading

import pytest

from archeus.node import isolation  # noqa: F401  (binds its DLLs at import: before WinDLL refuses)
from archeus.node import win32_appcontainer as w32
from archeus.node.win32_mxc import INVALID_HANDLE

NAME = 'archeus.pv20.broker.core1.exe_1.3.0123456789abcdef'
PATH = '\\\\.\\pipe\\' + NAME
USER = 'S-1-5-21-1-2-3-1001'
RW = 0x12019F
RELEASES = ('CloseHandle', 'LocalFree')


def sid_bytes(text):
    _, _, authority, *subs = text.split('-')
    return (bytes([1, len(subs)]) + int(authority).to_bytes(6, 'big')
            + b''.join(struct.pack('<I', int(s)) for s in subs))


def ace(sid=USER, mask=RW, kind=0, flags=0):
    body = sid_bytes(sid)
    return struct.pack('<BBHI', kind, flags, 8 + len(body), mask) + body


class Boom(Exception):
    pass


class Windows:
    """What the calls would have made. `broken[i]` breaks the i-th call: 'refuse' makes it
    answer as a failing Windows call, 'raise' raises (a release still happens first)."""

    def __init__(self):
        self.calls, self.broken, self.answers, self.seen = [], {}, {}, {}
        self.open, self.memory, self.wrong, self.keep = set(), {}, [], []
        self.aces = [ace()]
        self.next = 100
        self.thread = threading.local()
        self.pending, self.inbox, self.outbox = {}, [], bytearray()
        self.block, self.blocked, self.released = False, threading.Event(), threading.Event()
        self.hold = {}          # 'read'/'write' -> (arrived, let go)
        self.cancelled = set()

    def last_error(self):
        return getattr(self.thread, 'error', 0)

    def fail(self, code, result=0):
        self.thread.error = code
        return result

    def handle(self):
        self.next += 1
        self.open.add(self.next)
        return self.next

    def alloc(self, text='x'):
        buffer = c.create_unicode_buffer(text)
        self.keep.append(buffer)
        self.memory[c.addressof(buffer)] = True
        return c.addressof(buffer)

    def used(self, handle):
        if handle not in self.open:
            self.wrong.append('used after its close: %r' % handle)

    def __getattr__(self, name):
        do = getattr(type(self), 'do_' + name, None)
        if do is None:
            raise AssertionError('not told about %s' % name)

        def call(*args):
            how = self.broken.get(len(self.calls))
            self.calls.append((name, args))
            if how == 'raise' and name not in RELEASES:
                raise Boom(name)
            result = do(self, how == 'refuse', *args)
            if how == 'raise':
                raise Boom(name)
            return result
        return call

    @property
    def names(self):
        return [name for name, _ in self.calls]

    def closes(self, handle):
        return sum(1 for name, args in self.calls if name == 'CloseHandle' and args[0] == handle)

    def do_GetCurrentProcess(self, refuse):
        return -1

    def do_OpenProcessToken(self, refuse, process, access, out):
        if refuse:
            return self.fail(5)
        self.seen['token_asked'] = (process, access)
        out._obj.value = self.seen['token'] = self.handle()
        return 1

    def do_GetTokenInformation(self, refuse, token, kind, buffer, size, needed):
        self.used(token)
        if refuse:
            return self.fail(122)
        assert kind == 1 and size == len(buffer)        # TokenUser
        c.cast(buffer, c.POINTER(c.c_void_p))[0] = 0x5151
        return 1

    def do_ConvertSidToStringSidW(self, refuse, sid, out):
        assert sid == 0x5151
        if refuse:
            return self.fail(5)
        out._obj.value = self.alloc(USER)
        return 1

    def do_LocalFree(self, refuse, pointer):
        if not self.memory.pop(getattr(pointer, 'value', pointer), False):
            self.wrong.append('LocalFree of what it did not give')

    def do_CloseHandle(self, refuse, handle):
        if handle not in self.open:
            self.wrong.append('closed twice or never opened: %r' % handle)
        self.open.discard(handle)
        return self.fail(6) if refuse else 1

    def do_ConvertStringSecurityDescriptorToSecurityDescriptorW(self, refuse, text, revision,
                                                                out, size):
        if refuse:
            return self.fail(87)
        self.seen['sddl'] = (text, revision, size)
        out._obj.value = self.seen['descriptor'] = self.alloc()
        return 1

    def do_CreateNamedPipeW(self, refuse, path, open_mode, mode, instances, out, in_, timeout,
                            security):
        if refuse:
            return self.fail(231, INVALID_HANDLE)
        sa = security._obj
        self.seen['server_args'] = (path, open_mode, mode, instances, out, in_, timeout)
        self.seen['security'] = (sa.length, sa.descriptor, sa.inherit)
        self.seen['server'] = self.handle()
        return self.seen['server']

    def do_CreateFileW(self, refuse, path, access, share, security, creation, flags, template):
        if refuse:
            return self.fail(231, INVALID_HANDLE)
        self.seen['client_args'] = (path, access, share, security, creation, flags, template)
        self.seen['client'] = self.handle()
        return self.seen['client']

    def do_CreateEventW(self, refuse, security, manual, initial, name):
        if refuse:
            return self.fail(8, None)
        assert (security, manual, initial, name) == (None, True, False, None)
        return self.handle()

    def do_ConnectNamedPipe(self, refuse, server, overlapped):
        assert server == self.seen['server'] and overlapped._obj.event in self.open
        if refuse:
            return self.fail(5)
        code = self.answers.get('connect', 535)
        if code == 997:
            self.pending[c.addressof(overlapped._obj)] = ('connect', None, 0)
        if code is None:
            return 1
        return self.fail(code)

    def do_CancelIoEx(self, refuse, handle, overlapped):
        self.used(handle)
        if refuse:
            return self.fail(5)
        if overlapped is not None:          # one operation: found only while it is in flight
            address = c.addressof(overlapped._obj)
            if address not in self.pending:
                return self.fail(1168)
            self.cancelled.add(address)
            return 1
        self.released.set()
        if 'cancel' in self.answers:
            return self.fail(self.answers['cancel'])
        return 1

    def do_GetNamedPipeClientProcessId(self, refuse, server, out):
        assert server == self.seen['server']
        if refuse:
            return self.fail(5)
        out._obj.value = self.answers.get('pid', os.getpid())
        return 1

    def do_GetSecurityInfo(self, refuse, handle, kind, wanted, owner, group, dacl, sacl, out):
        assert handle == self.seen['server'] and (owner, group, sacl) == (None, None, None)
        if refuse:
            return 5
        self.seen['read_back'] = (kind, wanted)
        out._obj.value = self.alloc()
        if not self.answers.get('null_dacl'):
            raw = b''.join(self.aces)
            acl = c.create_string_buffer(struct.pack('<BBHHH', 2, 0, 8 + len(raw),
                                                     len(self.aces), 0) + raw)
            self.keep.append(acl)
            self.seen['acl'] = dacl._obj.value = c.addressof(acl)
        return 0

    def do_GetAclInformation(self, refuse, acl, info, size, kind):
        assert acl == self.seen['acl'] and kind == 2 and size == 12
        if refuse:
            return self.fail(87)
        info._obj.count = len(self.aces)
        info._obj.in_use = 8 + sum(map(len, self.aces)) - self.answers.get('short', 0)
        return 1

    def do_GetAce(self, refuse, acl, index, out):
        assert acl == self.seen['acl']
        if refuse:
            return self.fail(87)
        out._obj.value = acl + 8 + sum(map(len, self.aces[:index]))
        return 1

    # ── the stream ──
    def do_ReadFile(self, refuse, handle, buffer, size, done, overlapped):
        self.used(handle)
        assert done is None
        if refuse:
            return self.fail(5)
        if 'read_error' in self.answers:
            return self.fail(self.answers['read_error'])
        self.pending[c.addressof(overlapped._obj)] = ('read', buffer, size)
        if self.answers.get('raise_issued'):
            raise Boom('issued')
        return self.fail(997)

    def do_WriteFile(self, refuse, handle, buffer, size, done, overlapped):
        self.used(handle)
        assert done is None
        if refuse:
            return self.fail(232)
        self.pending[c.addressof(overlapped._obj)] = ('write', buffer, size)
        return self.fail(997)

    def do_GetOverlappedResult(self, refuse, handle, overlapped, done, wait):
        assert wait is True
        address = c.addressof(overlapped._obj)
        assert address in self.pending, 'waited for an operation that is not in flight'
        kind, buffer, size = self.pending.pop(address)
        if refuse:
            return self.fail(5)
        if address in self.cancelled:
            self.cancelled.discard(address)
            return self.fail(995)
        if kind in self.hold:
            arrived, let_go = self.hold[kind]
            arrived.set()
            assert let_go.wait(10), 'nothing ended the %s' % kind
            self.used(handle)
            return self.fail(995)
        if kind == 'write':
            count = min(size, self.answers.get('chunk', size))
            self.outbox += buffer[:count]
            done._obj.value = count
        elif kind == 'read' and self.block:
            self.blocked.set()
            assert self.released.wait(10), 'nothing ended the read'
            self.used(handle)                       # still open under the reader
            self.seen['read_ended'] = len(self.calls)
            return self.fail(995)
        elif kind == 'read':
            if not self.inbox:
                return self.fail(109)
            data = self.inbox.pop(0)[:size]
            c.memmove(buffer, data, len(data))
            done._obj.value = len(data)
        return 1

    def assert_nothing_left(self):
        assert (self.open, self.memory, self.wrong, self.pending) == (set(), {}, [], {})


def refuse_dll(name, **_):
    raise AssertionError('a DLL was loaded: %s' % name)


@pytest.fixture
def world(monkeypatch):
    fake = Windows()
    monkeypatch.setattr(c, 'WinDLL', refuse_dll, raising=False)
    monkeypatch.setattr(c, 'get_last_error', fake.last_error, raising=False)
    monkeypatch.setattr(w32, 'api', lambda: fake)
    module = importlib.import_module('archeus.node.appcontainer_pipe')
    monkeypatch.setattr(module, '_UNSETTLED', {}, raising=False)
    return fake


@pytest.fixture
def P(world):
    return importlib.import_module('archeus.node.appcontainer_pipe')


GOOD = ['GetCurrentProcess', 'OpenProcessToken', 'GetTokenInformation', 'ConvertSidToStringSidW',
        'LocalFree', 'CloseHandle', 'ConvertStringSecurityDescriptorToSecurityDescriptorW',
        'CreateNamedPipeW', 'CreateFileW', 'CreateEventW', 'ConnectNamedPipe', 'CloseHandle',
        'GetNamedPipeClientProcessId', 'GetSecurityInfo', 'GetAclInformation', 'GetAce',
        'LocalFree', 'LocalFree']


def test_a_good_pair_makes_these_calls_with_these_arguments(world, P):
    pair = P.open_pair(NAME)
    assert world.names == GOOD
    assert world.seen['token_asked'] == (-1, 0x8)
    assert world.seen['sddl'] == ('D:P(A;;GRGW;;;%s)' % USER, 1, None)
    # duplex, first instance only, overlapped; bytes, no remote client; one instance
    assert world.seen['server_args'] == (PATH, 0x3 | 0x80000 | 0x40000000, 0x8, 1,
                                         65536, 65536, 0)
    assert world.seen['security'] == (c.sizeof(P.SecurityAttributes),
                                      world.seen['descriptor'], 0)
    assert world.seen['client_args'] == (PATH, 0xC0000000, 0, None, 3, 0, None)
    assert world.seen['read_back'] == (6, 4)        # kernel object, DACL only
    assert world.open == {world.seen['server'], world.seen['client']}
    assert (world.memory, world.wrong) == ({}, [])
    pair.close()
    world.assert_nothing_left()


@pytest.mark.parametrize('name', [
    '', 'other.pipe', 'archeus.pv20.broker.', 'archeus.pv20.broker.a\\b',
    'archeus.pv20.broker.a/b', NAME + '\n', NAME + '\0', '\\\\.\\pipe\\' + NAME,
    'archeus.pv20.broker.' + 'é'])
def test_only_a_broker_pipe_name_is_opened(world, P, name):
    with pytest.raises(ValueError):
        P.open_pair(name)
    assert world.calls == []


def test_the_brokers_own_name_is_accepted(world, P):
    import types

    from archeus.core.domain import ids
    from archeus.node import broker
    binding = types.SimpleNamespace(core_instance='core_1',
                                    execution_id=ids.new_id('execution'), process_seq=3)
    P.open_pair(broker.pipe_name(binding, 'ab' * 8)).close()


def refused(world, P, error):
    with pytest.raises(error):
        P.open_pair(NAME)
    gc.collect()
    world.assert_nothing_left()


def test_a_second_instance_of_the_name_is_refused(world, P):
    world.broken[GOOD.index('CreateNamedPipeW')] = 'refuse'
    refused(world, P, P.Win32Error)
    assert 'CreateFileW' not in world.names


def test_a_stranger_who_took_the_instance_first_leaves_no_pair(world, P):
    world.broken[GOOD.index('CreateFileW')] = 'refuse'              # 231, pipe busy
    refused(world, P, P.Win32Error)


def test_a_client_that_is_not_core_is_refused(world, P):
    world.answers['pid'] = os.getpid() + 1
    refused(world, P, P.PipeRefused)
    assert 'GetSecurityInfo' not in world.names


@pytest.mark.parametrize('answer', [None, 0, 232, 997])
def test_a_server_that_does_not_say_connected_is_refused(world, P, answer):
    world.answers['connect'] = answer
    refused(world, P, P.PipeRefused)
    # a pending connect is cancelled and waited for: the kernel holds our OVERLAPPED
    assert (world.names.count('CancelIoEx'), world.names.count('GetOverlappedResult')) == (
        (1, 1) if answer == 997 else (0, 0))


@pytest.mark.parametrize('aces', [
    [], [ace(), ace('S-1-1-0')], [ace(), ace()], [ace(mask=RW | 0x40000)],
    [ace(mask=0x1F01FF)], [ace(mask=0x120089)], [ace('S-1-15-2-1')], [ace(kind=1)],
    [ace(flags=0x3)], [ace(kind=9)]],
    ids=['none', 'everyone-too', 'twice', 'write-dac', 'all-access', 'read-only',
         'another-sid', 'deny', 'inherited', 'callback'])
def test_an_access_list_other_than_the_one_entry_is_refused(world, P, aces):
    world.aces = aces
    refused(world, P, (P.PipeRefused, P.isolation.IsolationUnavailable))


@pytest.mark.parametrize('answer', ['null_dacl', 'short'])
def test_no_access_list_or_an_entry_past_it_is_refused(world, P, answer):
    world.answers[answer] = 1
    refused(world, P, P.PipeRefused)


def test_a_failed_read_back_is_refused(world, P):
    world.broken[GOOD.index('GetSecurityInfo')] = 'refuse'
    refused(world, P, P.Win32Error)


BREAKS = ([(i, 'raise') for i in range(len(GOOD))]
          + [(i, 'refuse') for i, name in enumerate(GOOD)
             if name not in RELEASES + ('GetCurrentProcess',)])


@pytest.mark.parametrize('at, how', BREAKS, ids=['%d-%s-%s' % (i, GOOD[i], h) for i, h in BREAKS])
def test_a_failure_at_any_call_releases_everything_once(world, P, at, how):
    world.broken[at] = how
    raised = None
    try:
        P.open_pair(NAME)
    except (Boom, P.Win32Error, P.PipeRefused) as err:
        raised = type(err)
    assert raised
    gc.collect()                    # a stream nobody was given must not close anything
    world.assert_nothing_left()


# ── the client end ──

def test_the_client_handle_is_given_once_and_closed_afterwards(world, P):
    pair = P.open_pair(NAME)
    with pair.client() as handle:
        assert handle == world.seen['client'] and handle in world.open
        with pytest.raises(RuntimeError, match='once'):
            with pair.client():
                pass
        assert handle in world.open             # the refused request closes nothing
    assert handle not in world.open
    with pytest.raises(RuntimeError, match='once'):
        with pair.client():
            pass
    pair.close()
    pair.close()
    assert (world.closes(handle), world.closes(world.seen['server'])) == (1, 1)
    world.assert_nothing_left()


def test_the_client_handle_is_closed_when_the_creation_fails(world, P):
    pair = P.open_pair(NAME)
    with pytest.raises(Boom):
        with pair.client():
            raise Boom('create')
    assert world.open == {world.seen['server']}


def test_a_pair_closed_unused_closes_each_end_once(world, P):
    pair = P.open_pair(NAME)
    pair.close()
    pair.close()
    assert (world.closes(world.seen['client']), world.closes(world.seen['server'])) == (1, 1)
    with pytest.raises(RuntimeError, match='once'):
        with pair.client():
            pass
    world.assert_nothing_left()


@pytest.mark.parametrize('end', ['client', 'server'])
def test_a_refused_close_is_told_to_everyone_who_closes_after(world, P, end):
    pair = P.open_pair(NAME)
    world.broken[len(world.calls) + (end == 'server')] = 'refuse'
    for _ in range(3):              # the first may be the broker's, which only logs it
        with pytest.raises((P.Win32Error, P.PipeRefused)):
            pair.close()
    assert not world.open and not world.wrong
    assert pair.server.closed       # or its finalizer would raise once more


def test_a_close_while_the_handle_is_lent_leaves_it_to_the_borrower(world, P):
    pair = P.open_pair(NAME)
    with pair.client() as handle:
        pair.close()
        assert handle in world.open                 # a creation may be naming it
    assert world.closes(handle) == 1
    world.assert_nothing_left()


# ── the server stream ──

@pytest.fixture
def pair(world, P):
    made = P.open_pair(NAME)
    del world.calls[:]
    return made


def test_the_server_reads_what_arrives_and_ends_with_a_broken_pipe(world, pair):
    world.inbox = [b'POST /v1', b' HTTP/1.1\r\nrest']
    reader = io.BufferedReader(pair.server)
    assert reader.readline() == b'POST /v1 HTTP/1.1\r\n'
    assert reader.read() == b'rest'
    pair.close()
    world.assert_nothing_left()


@pytest.mark.parametrize('code, ends', [(109, True), (233, True), (5, False)])
def test_a_read_error_is_the_end_only_when_the_pipe_says_so(world, pair, code, ends):
    world.answers['read_error'] = code
    if ends:
        assert pair.server.read(10) == b''
    else:
        with pytest.raises(OSError):
            pair.server.read(10)
    pair.close()
    world.assert_nothing_left()


def test_a_write_sends_every_byte(world, pair):
    world.answers['chunk'] = 3
    assert pair.server.write(b'0123456789') == 10
    assert bytes(world.outbox) == b'0123456789' and world.names.count('WriteFile') == 4
    pair.close()
    world.assert_nothing_left()


@pytest.mark.parametrize('broken', [{1: 'refuse'}, {2: 'refuse'}])
def test_a_write_the_pipe_refuses_is_an_os_error(world, pair, broken):
    world.broken = broken                           # WriteFile, GetOverlappedResult
    with pytest.raises(BrokenPipeError):
        pair.server.write(b'x')
    pair.close()
    world.assert_nothing_left()


@pytest.mark.parametrize('operation', ['read', 'write'])
@pytest.mark.parametrize('at', range(4))
def test_a_failure_at_any_stream_call_leaks_nothing(world, pair, operation, at):
    world.broken[at] = 'raise'                      # event, transfer, result, event close
    world.inbox = [b'x']
    with pytest.raises(Boom):
        pair.server.read(1) if operation == 'read' else pair.server.write(b'x')
    pair.close()
    world.assert_nothing_left()


def test_a_closed_stream_reads_nothing_and_writes_nothing(world, pair):
    server = pair.server
    server.close()
    server.close()
    assert server.readinto(bytearray(4)) == 0
    with pytest.raises(BrokenPipeError):
        server.write(b'x')
    assert world.names.count('ReadFile') + world.names.count('WriteFile') == 0
    assert world.closes(world.seen['server']) == 1
    pair.close()
    world.assert_nothing_left()


def read_in_a_thread(world, read):
    world.block = True
    got = []

    def run():
        try:
            got.append(read())
        except BaseException as err:
            got.append(err)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert world.blocked.wait(10)
    return thread, got


@pytest.mark.parametrize('buffered', [False, True])
def test_a_close_ends_a_blocked_read_and_closes_the_handle_after_it(world, pair, buffered):
    reader = io.BufferedReader(pair.server) if buffered else pair.server
    thread, got = read_in_a_thread(world, reader.readline)
    server = world.seen['server']
    pair.server.close()                             # the raw stream, never the wrapper
    thread.join(10)
    assert not thread.is_alive() and got == [b'']
    assert world.closes(server) == 1 and world.wrong == []
    closed_at = next(i for i, (name, args) in enumerate(world.calls)
                     if name == 'CloseHandle' and args[0] == server)
    assert world.names.index('CancelIoEx') < closed_at
    assert world.seen['read_ended'] <= closed_at
    pair.close()
    world.assert_nothing_left()


def test_a_cancel_that_finds_nothing_pending_is_not_a_failure(world, pair):
    thread, got = read_in_a_thread(world, lambda: pair.server.read(4))
    world.answers['cancel'] = 1168                  # the read finished between the two
    pair.close()
    thread.join(10)
    assert got == [b'']
    world.assert_nothing_left()


def test_a_refused_cancel_raises_keeps_the_handle_and_can_be_tried_again(world, P, pair):
    thread, got = read_in_a_thread(world, lambda: pair.server.read(4))
    world.broken[len(world.calls)] = 'refuse'
    with pytest.raises(P.Win32Error):
        pair.server.close()
    assert world.seen['server'] in world.open and thread.is_alive()
    pair.close()
    thread.join(10)
    assert got == [b'']
    world.assert_nothing_left()


# ── an operation whose result was not collected ──

def transfer(pair, operation):
    return pair.server.read(1) if operation == 'read' else pair.server.write(b'x')


def test_an_operation_that_raises_after_it_was_issued_is_cancelled_and_waited_for(world, pair):
    world.answers['raise_issued'] = True
    with pytest.raises(Boom):
        pair.server.read(4)
    cancel = world.names.index('CancelIoEx')
    assert world.calls[cancel][1][1] is not None            # this operation, not all
    assert cancel < world.names.index('GetOverlappedResult') < world.names.index('CloseHandle')
    pair.close()
    world.assert_nothing_left()


@pytest.mark.parametrize('operation', ['read', 'write'])
@pytest.mark.parametrize('broken', [{2: 'raise', 3: 'refuse'}, {2: 'raise', 3: 'raise'},
                                    {2: 'raise', 4: 'raise'}],
                         ids=['cancel-refused', 'cancel-interrupted', 'wait-interrupted'])
def test_memory_the_kernel_may_still_hold_is_kept_and_so_is_the_handle(world, P, pair,
                                                                      operation, broken):
    world.broken = broken           # the result, then the cancel or the wait of the clean-up
    with pytest.raises(Boom):
        transfer(pair, operation)
    (buffer, overlapped), = P._UNSETTLED.values()
    assert c.addressof(overlapped) in world.pending
    assert overlapped.event in world.open                   # the event is not closed
    world.broken = {}
    pair.close()
    assert world.seen['server'] in world.open and world.wrong == []


def test_an_operation_issued_then_interrupted_is_already_counted_and_kept(world, P, pair):
    world.answers['raise_issued'] = True
    world.broken = {2: 'refuse'}                            # the cancel of the clean-up
    with pytest.raises(Boom):
        pair.server.read(4)
    assert len(P._UNSETTLED) == 1
    world.broken = {}
    pair.close()
    assert world.seen['server'] in world.open and world.wrong == []


def test_an_interrupt_once_the_pair_exists_never_closes_a_handle_twice(world, P, monkeypatch):
    real = P.PipePair

    def interrupted(*args):
        real(*args)
        raise KeyboardInterrupt

    monkeypatch.setattr(P, 'PipePair', interrupted)
    with pytest.raises(KeyboardInterrupt):
        P.open_pair(NAME)
    gc.collect()
    assert world.wrong == []        # a handle may be left open; none is closed again


@pytest.mark.parametrize('broken', [{}, {1: 'refuse'}, {2: 'raise'}],
                         ids=['settled', 'cancel-refused', 'wait-interrupted'])
def test_a_pending_connect_keeps_its_memory_until_it_is_over(world, P, broken):
    world.answers['connect'] = 997
    at = GOOD.index('ConnectNamedPipe')
    world.broken = {at + k: v for k, v in broken.items()}
    with pytest.raises((Boom, P.PipeRefused)):
        P.open_pair(NAME)
    if broken:
        (overlapped,), = P._UNSETTLED.values()
        assert c.addressof(overlapped) in world.pending and overlapped.event in world.open
    else:
        assert P._UNSETTLED == {}
        world.assert_nothing_left()


def test_a_zero_byte_write_is_not_the_end_of_the_stream(world, pair):
    world.inbox = [b'', b'', b'x']
    assert pair.server.read(4) == b'x'
    assert pair.server.read(4) == b''                       # the pipe broke: the end
    pair.close()
    world.assert_nothing_left()


def test_an_interrupt_while_the_handle_is_lent_out_still_closes_it(world, P):
    pair = P.open_pair(NAME)
    real = pair._lock

    class Interrupted:
        def __enter__(self):
            return real.__enter__()

        def __exit__(self, *a):
            real.__exit__(*a)
            pair._lock = real
            raise KeyboardInterrupt

    pair._lock = Interrupted()
    with pytest.raises(KeyboardInterrupt):
        with pair.client():
            raise AssertionError('not reached')
    pair.close()
    world.assert_nothing_left()


def test_the_first_operation_out_does_not_close_the_handle_under_the_other(world, pair):
    world.hold = {kind: (threading.Event(), threading.Event()) for kind in ('read', 'write')}
    server = world.seen['server']
    got = {}

    def run(kind):
        try:
            got[kind] = transfer(pair, kind)
        except BaseException as err:
            got[kind] = type(err)

    threads = {kind: threading.Thread(target=run, args=(kind,), daemon=True)
               for kind in world.hold}
    for kind, thread in threads.items():
        thread.start()
        assert world.hold[kind][0].wait(10)
    pair.close()
    assert server in world.open
    for kind in ('write', 'read'):
        assert server in world.open
        world.hold[kind][1].set()
        threads[kind].join(10)
    assert got == {'read': b'', 'write': BrokenPipeError}
    assert world.closes(server) == 1
    world.assert_nothing_left()


def test_importing_the_module_loads_nothing(world, monkeypatch, P):
    import sys
    monkeypatch.setattr(w32, 'api', lambda: pytest.fail('api() at import'))
    monkeypatch.delitem(sys.modules, P.__name__)
    monkeypatch.setattr(sys.modules['archeus.node'], 'appcontainer_pipe', P)
    assert importlib.import_module(P.__name__) is not P
    assert world.calls == []
