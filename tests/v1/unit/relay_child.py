"""The stand-in for the CLI in test_relay: it connects to the relay's socket file as many times
as its mode needs and reports on stdout, one JSON line each. Windows only; Python has no AF_UNIX
there, so the address goes to Winsock directly."""
import ctypes as c
import hashlib
import json
import os
import random
import select
import socket
import sys
import threading
import time


def connect():
    ws = c.WinDLL('ws2_32', use_last_error=True)
    ws.connect.argtypes = [c.c_size_t, c.c_char_p, c.c_int]
    path = os.environ['ANTHROPIC_UNIX_SOCKET'].encode()
    s = socket.socket(1, socket.SOCK_STREAM)
    s.settimeout(None)
    address = (1).to_bytes(2, 'little') + path.ljust(108, b'\0')
    for _ in range(200):
        if not ws.connect(s.fileno(), address, len(address)):
            break
        time.sleep(0.01)
    else:
        raise OSError(c.get_last_error(), 'connect')
    return s


def recv(s):
    """Waits until the socket is readable first, as a program with an event loop does: on
    Windows a read that simply blocks on a socket file now and then misses that the other end
    closed, also after a plain close."""
    while not select.select([s], [], [], 1)[0]:
        pass
    return s.recv(65536)


def say(**what):
    print(json.dumps(what), flush=True)


def ask(word, size):
    s = connect()
    s.sendall(b'%s %d\n' % (word.encode(), size) + word[:1].encode() * size)
    return s


def answer(name, s):
    """How the connection ended: 'eof' reads as complete, anything else is a broken one."""
    got, seen = hashlib.sha256(), 0
    try:
        while True:
            data = recv(s)
            if not data:
                how = 'eof'
                break
            got.update(data)
            seen += len(data)
    except OSError:
        how = 'broken'
    say(name=name, how=how, bytes=seen, sha=got.hexdigest())
    s.close()


def together(*asks):
    threads = [threading.Thread(target=lambda n=n, a=a: answer(n, ask(*a))) for n, a in asks]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def main(mode, *rest):
    if mode == 'two':
        together(('a', ('aaaa', 100000)), ('b', ('bbbb', 100000)))
    elif mode == 'one':
        answer('one', ask(rest[0], int(rest[1])))
    elif mode == 'many':
        together(*(('m%d' % i, ('many', 10)) for i in range(int(rest[0]))))
    elif mode == 'midway':          # the first part is read before the test lets the rest happen
        s = ask('midway', 1)
        if rest:
            s.shutdown(socket.SHUT_WR)
        head = b''
        while b'first' not in head:
            data = recv(s)
            if not data:
                break
            head += data
        say(name='head', seen=b'first' in head)
        answer('rest', s)
    elif mode == 'slow':
        slow = ask('flood', 1)
        answer('quick', ask('quick', 1))
        answer('after', ask('after', 1))
        answer('slow', slow)
    elif mode == 'crowd':           # idle connections up to the relay's bound, then one that asks
        idle = [connect() for _ in range(32)]
        time.sleep(0.5)
        late = ask('late', 1)
        late.settimeout(1)
        try:
            answered = bool(late.recv(1, socket.MSG_PEEK))
        except OSError:
            answered = False
        say(name='early', answered=answered)
        late.settimeout(None)
        idle.pop().close()
        answer('late', late)
    elif mode == 'quick-closes':    # then every place but one is taken, and one request more
        end = time.monotonic() + float(rest[0])
        while time.monotonic() < end:
            s = connect()
            until = time.perf_counter() + random.random() * 0.0004
            while time.perf_counter() < until:
                pass
            s.close()
        time.sleep(2)
        idle = [connect() for _ in range(31)]
        late = ask('late', 1)
        if select.select([late], [], [], 8)[0]:
            answer('late', late)
        else:
            say(name='late', how='not answered', bytes=0, sha='')
    elif mode == 'sent-all':
        s = ask('word', 3)
        s.shutdown(socket.SHUT_WR)
        answer('one', s)
    elif mode == 'stays':
        together(('a', ('aaaa', 100)), ('b', ('bbbb', 100)))
        time.sleep(8)
    elif mode == 'gives-up':
        s = ask('forever', 1)
        recv(s)
        s.close()
        answer('after', ask('quick', 1))
    elif mode == 'leaves':          # exits with a request still on its way to Core
        s = ask('unread', 1 << 20)
        time.sleep(0.5)
        say(name='leaving')
        os._exit(5)
    elif mode == 'exit':
        say(name='args', args=list(rest[1:]))
        sys.exit(int(rest[0]))
    elif mode == 'handles':
        k = c.WinDLL('kernel32', use_last_error=True)
        k.PeekNamedPipe.argtypes = [c.c_void_p, c.c_void_p, c.c_uint32, c.c_void_p,
                                    c.c_void_p, c.c_void_p]
        k.WriteFile.argtypes = [c.c_void_p, c.c_char_p, c.c_uint32, c.c_void_p, c.c_void_p]
        done = c.c_uint32()
        k.WriteFile(int(os.environ['HARNESS_OUT']), b'MARK', 4, c.byref(done), None)
        say(name='handles', reads=bool(k.PeekNamedPipe(int(os.environ['HARNESS_IN']), None, 0,
                                                       None, c.byref(done), None)))


if __name__ == '__main__':
    main(*sys.argv[1:])
