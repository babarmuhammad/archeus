"""Core's half of the wire on an execution's one pipe (ADR-0054 slice 5b).

An execution has one pipe and its CLI makes several requests, side by side; the broker
answers one request per connection and tells a cut answer from a whole one by how that
connection ends. So the bytes of each request and of its answer travel as frames of one
stream, and a stream ends as either whole or cut:

    kind (1 byte) | stream id (4 bytes) | length (4 bytes), big-endian | payload

    OPEN   relay to Core   a new request; ids only grow; empty
    DATA   both            1 to MAX_FRAME bytes of raw HTTP
    END    both            this side has sent all of it; empty
    RESET  both            this side is cut short or takes no more; empty

The relay runs beside the CLI and is not trusted. What one stream does wrong cuts that stream;
bytes that are no frame, or a stream that was never opened, end the pipe. A frame for a
stream that is over is dropped: it crossed with the answer's end. The pipe ending cuts every
open stream. No version: Core and its relay ship together.
"""
import io
import logging
import struct
import threading
import time

from . import broker

log = logging.getLogger(__name__)

HEADER = struct.Struct('>BII')
OPEN, DATA, END, RESET = 1, 2, 3, 4
MAX_FRAME = 64 * 1024


class ChannelError(RuntimeError):
    pass


class _Request(io.RawIOBase):
    """The bytes of one request as they arrive, all of them due by one deadline."""

    def __init__(self, limit, end, clock):
        self._limit, self._end, self._clock = limit, end, clock
        self._data, self._got = bytearray(), 0
        self._ended = self.cut = False
        self._change = threading.Condition()

    def readable(self):
        return True

    def feed(self, data):
        """False once more has arrived than any request may hold."""
        with self._change:
            if self._ended:                 # the relay said that was all of it
                return True
            self._got += len(data)
            if self._got > self._limit:
                return False
            self._data += data
            self._change.notify_all()
            return True

    def finish(self, cut=False):
        with self._change:
            self._ended, self.cut = True, self.cut or cut
            self._change.notify_all()

    def readinto(self, buffer):
        with self._change:
            while not self._data or self.cut:
                if self.cut:
                    raise ConnectionResetError('the request was cut')
                if self._ended:
                    return 0
                left = self._end - self._clock()
                if left <= 0:
                    raise broker.Refused(408, 'the request took too long to arrive')
                self._change.wait(left)
            n = min(len(buffer), len(self._data))
            buffer[:n] = self._data[:n]
            del self._data[:n]
            return n


class Channel:
    """*stream* is the pipe's server end (appcontainer_pipe.PipeStream). *serve(rfile, write,
    abort)* answers one request in its own thread; when it raises, or calls *abort*, the
    answer is cut. At most *streams* requests are open at once and each is at most
    *request_bytes* long. A frame the relay does not take within *write_s* ends the pipe: a
    relay that stopped reading would otherwise keep the broker's shared places."""

    def __init__(self, stream, serve, *, streams, request_bytes, write_s,
                 read_s=broker.READ_DEADLINE_S, clock=time.monotonic, timer=threading.Timer):
        self._stream, self._serve = stream, serve
        self._streams, self._request_bytes = streams, request_bytes
        self._write_s, self._read_s, self._clock, self._timer = write_s, read_s, clock, timer
        self._open, self._last, self._answering = {}, 0, 0
        self._lock, self._writing = threading.Lock(), threading.Lock()
        self._closed = False

    def run(self):
        """Read frames until the pipe ends. The caller's thread; every way out closes."""
        try:
            while True:
                head = self._read(HEADER.size)
                if head is None:
                    return
                kind, sid, size = HEADER.unpack(head)
                if not (0 < size <= MAX_FRAME if kind == DATA else size == 0):
                    raise ChannelError('a frame of kind %d with %d bytes' % (kind, size))
                self._take(kind, sid, self._read(size, inside=True) if size else b'')
        except ChannelError as err:
            log.warning('execution pipe closed: %s', err)
        except Exception as err:        # Win32Error is no OSError
            log.warning('execution pipe ended: %s', type(err).__name__)
        finally:
            self.close()

    def close(self):
        """Cuts every open request and ends the pipe. From any thread, more than once."""
        with self._lock:
            self._closed = True
            requests = list(self._open.values())
        for request in requests:
            request.finish(cut=True)
        try:
            self._stream.close()
        except Exception as err:        # also from the timer's thread, where nobody would see it
            log.warning('the execution pipe could not be closed: %s', type(err).__name__)

    def _read(self, size, inside=False):
        """Exactly *size* bytes; None when the pipe ended between two frames."""
        data = bytearray()
        while len(data) < size:
            got = self._stream.read(size - len(data))
            if not got:
                if data or inside:
                    raise ChannelError('the pipe ended inside a frame')
                return None
            data += got
        return bytes(data)

    def _take(self, kind, sid, payload):
        if kind == OPEN:
            return self._begin(sid)
        if kind not in (DATA, END, RESET):
            raise ChannelError('a frame of kind %d' % kind)
        with self._lock:
            if not 0 < sid <= self._last:
                raise ChannelError('a frame for a stream that was never opened')
            request = self._open.get(sid)
        if request is None:
            return
        if kind == DATA:
            if not request.feed(payload):
                request.finish(cut=True)
        else:
            request.finish(cut=kind == RESET)

    def _begin(self, sid):
        with self._lock:
            if sid <= self._last:
                raise ChannelError('a stream id that does not grow')
            self._last = sid
            if self._closed:
                return
            request = None
            # a place is free again before the answer's last frame is out, so the relay can
            # ask as soon as it has read it; the threads still sending one are bounded too
            if len(self._open) < self._streams and self._answering < 2 * self._streams:
                self._answering += 1
                request = self._open[sid] = _Request(self._request_bytes,
                                                     self._clock() + self._read_s, self._clock)
        if request is None:
            self._send(RESET, sid)
        else:
            threading.Thread(target=self._answer, args=(sid, request), daemon=True).start()

    def _answer(self, sid, request):
        aborted = threading.Event()

        def write(data):
            for at in range(0, len(data), MAX_FRAME):
                if request.cut:
                    raise BrokenPipeError('the request was cut')
                self._send(DATA, sid, data[at:at + MAX_FRAME])

        whole = False
        try:
            self._serve(io.BufferedReader(request), write, aborted.set)
            whole = not aborted.is_set() and not request.cut
        except Exception as err:
            log.info('request on the execution pipe cut: %s', type(err).__name__)
        finally:
            with self._lock:
                self._open.pop(sid, None)
            try:
                self._send(END if whole else RESET, sid)
            except OSError:
                pass                    # the pipe is over, and with it the stream
            finally:
                with self._lock:
                    self._answering -= 1

    def _send(self, kind, sid, payload=b''):
        with self._writing:             # a frame is written whole: two answers share the pipe
            if self._closed:
                raise BrokenPipeError('the pipe is closed')
            late = self._timer(self._write_s, self.close)
            late.daemon = True
            late.start()
            try:
                self._stream.write(HEADER.pack(kind, sid, len(payload)) + payload)
            except Exception as err:    # part of the frame may be out: nothing may follow it
                self.close()
                raise BrokenPipeError('the pipe is broken') from err
            finally:
                late.cancel()
