"""ADR-0054 slice 2: the named-pipe transport behind `broker.Broker`'s transport seam.

The OS calls (create and close the pipe, launch the bridge, accept, read the client PID)
are injected, so this module opens nothing by itself. It hands the broker the pipe name as
the grant's address and refuses any TCP-shaped name, so no port can come back through it.
"""

import re
import threading

from . import broker as _broker

_IPV4 = re.compile(r'\d{1,3}(?:\.\d{1,3}){3}')


def _refuse_tcp(name):
    if (not isinstance(name, str) or not name or ':' in name or name.isdigit()
            or _IPV4.fullmatch(name) or name.split('.')[0].lower() == 'localhost'):
        raise _broker.BrokerUnavailable('the pipe transport refuses a TCP-shaped address')


class _Endpoint:
    def __init__(self, name, principal, handle):
        self.name, self.principal, self.handle = name, principal, handle


class PipeTransport:
    def __init__(self, *, create_pipe, close_pipe, launch, accept, client_pid):
        self._create_pipe, self._close_pipe = create_pipe, close_pipe
        self._launch, self._accept, self._client_pid = launch, accept, client_pid
        self._open = {}                 # id(endpoint) -> endpoint, the live ones
        self._cancelled = False
        self._lock = threading.Lock()

    def create(self, name, principal):
        _refuse_tcp(name)
        handle = self._create_pipe(name)
        endpoint = _Endpoint(name, principal, handle)
        with self._lock:
            cancelled = self._cancelled
            if not cancelled:
                self._open[id(endpoint)] = endpoint
        if cancelled:
            self._close_pipe(handle)
            raise _broker.BrokerClosed('the pipe transport is cancelled')
        return endpoint

    def _live(self, endpoint):
        with self._lock:
            if self._open.get(id(endpoint)) is not endpoint:
                raise _broker.BrokerUnavailable('the pipe endpoint is closed')
        return endpoint

    def launch_bridge(self, endpoint, binding):
        self._launch(self._live(endpoint).name, binding)
        return endpoint.name

    def accept(self, endpoint):
        return self._accept(self._live(endpoint).handle)

    def client_pid(self, conn):
        return self._client_pid(conn)

    def cancel(self):
        with self._lock:
            self._cancelled = True
            ends, self._open = list(self._open.values()), {}
        for e in ends:
            self._close_pipe(e.handle)

    def close(self, endpoint):
        with self._lock:
            if self._open.pop(id(endpoint), None) is not endpoint:
                return
        self._close_pipe(endpoint.handle)
