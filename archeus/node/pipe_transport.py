"""The broker's transport for an isolated execution (ADR-0054 slice 5b): one pipe per grant,
both ends opened by Core, in place of a loopback listener.

`Broker.issue` opens the pair and answers its name as the grant's address. Whoever starts
the process then joins the two:

    launch = AppContainerLaunch(..., broker=broker, pipe=transport.pair(address), relay=program)
    transport.serve(address, launch.requester)      # before the start: the child may ask at once
    launch.start(job=job)

Until `serve` nothing is read from the pipe. The grant's end (revoke, sweep, close) ends the
pipe and cuts every request on it. No composition root builds one: the broker stays behind
`BROKER_DISPATCH_ENABLED` and the origin switch.
"""

import logging
import threading

from . import broker as B
from . import broker_bridge as wire
from .appcontainer_pipe import open_pair
from .broker_listener import _Gate
from .pipe_channel import Channel

log = logging.getLogger(__name__)

#: requests one pipe holds at once, as a listener's connections; the broker's share is lower
MAX_STREAMS = 8
#: how long the relay may take to accept one frame; every request shares the pipe
WRITE_S = wire.DEADLINE_S


class PipeTaken(B.BrokerUnavailable):
    """Another start holds this grant's pipe: it is not the caller's to use or to revoke."""


class _Endpoint:
    def __init__(self, name, pair):
        self.name, self.pair = name, pair
        self.limits = self.channel = None
        self.lent, self.over = False, threading.Event()


class PipeTransport:
    def __init__(self, *, open_pair=open_pair, broker_options=None):
        self._open_pair = open_pair
        self.broker = None if broker_options is None else B.Broker(transport=self, **broker_options)
        # lock order: the broker's lock, then this one; nothing here waits or calls out under it
        self._lock = threading.Lock()
        self._live, self._cancelled = {}, False         # name -> endpoint

    # ── what the broker calls ──

    def create(self, name, principal):
        try:
            pair = self._open_pair(name)
        except Exception as err:
            raise B.BrokerUnavailable('no pipe for the grant: %s' % type(err).__name__) from err
        endpoint = _Endpoint(name, pair)
        with self._lock:
            cancelled = self._cancelled
            if not cancelled:
                self._live[name] = endpoint
        if cancelled:
            self._end(endpoint)
            raise B.BrokerClosed('the broker is closed')
        return endpoint

    def launch_bridge(self, endpoint, binding):
        if self.broker is None:
            raise B.BrokerUnavailable('the pipe has no broker to serve')
        endpoint.limits = binding.limits
        return endpoint.name

    def close(self, endpoint):
        with self._lock:
            if self._live.get(endpoint.name) is endpoint:
                del self._live[endpoint.name]
        self._end(endpoint)

    def cancel(self):
        """End every pipe and refuse any `create` still running."""
        with self._lock:
            self._cancelled = True
            endpoints, self._live = list(self._live.values()), {}
        for endpoint in endpoints:
            self._end(endpoint)

    def _end(self, endpoint):
        """Never raises: one pipe that Windows will not close must not keep the next grant
        open. The pair raises the refusal again when the launch closes it, and there it counts;
        only the log has it when the last read was still to return then, or no launch came."""
        with self._lock:
            channel = endpoint.channel
        if channel is not None:
            channel.close()
        try:
            endpoint.pair.close()
        except Exception as err:
            log.warning('the pipe %s could not be closed: %s', endpoint.name, type(err).__name__)

    # ── what the start of the process calls ──

    def _granted(self, address):
        """The endpoint of a live grant; the caller holds the lock."""
        endpoint = self._live.get(address)
        if endpoint is None or endpoint.limits is None:
            raise B.BrokerUnavailable('no live grant at this pipe')
        return endpoint

    def pair(self, address):
        """The grant's pipe, to one start alone."""
        with self._lock:
            endpoint = self._granted(address)
            if endpoint.lent:
                raise PipeTaken('the pipe is already taken')
            endpoint.lent = True
            return endpoint.pair

    def serve(self, address, requester):
        """Answer what arrives on the pipe, once per grant. *requester()* is asked for every
        request, twice: the principal of whoever holds the client end, or it raises.
        Returns an event set once the pipe has ended, however it ended."""
        with self._lock:
            endpoint = self._granted(address)
            if endpoint.channel is not None:
                raise B.BrokerUnavailable('the pipe is already served')
            limits = endpoint.limits
            channel = endpoint.channel = Channel(
                endpoint.pair.server, self._answer(endpoint, requester), streams=MAX_STREAMS,
                request_bytes=limits.max_header_bytes + limits.max_body, write_s=WRITE_S)
        def read():
            try:
                channel.run()
            finally:
                endpoint.over.set()
        try:
            threading.Thread(target=read, daemon=True).start()
        except RuntimeError as err:
            self.close(endpoint)
            raise B.BrokerUnavailable('no thread to serve the pipe') from err
        return endpoint.over

    def _answer(self, endpoint, requester):
        def who():
            try:
                return requester()
            except Exception as err:
                log.info('nobody to answer on %s: %s', endpoint.name, err)
                return None             # the broker refuses and records it

        def answer(rfile, write, abort):
            principal = who()

            def still():
                if who() != principal:
                    raise B.Refused(403, 'the holder of the pipe changed')
            self.broker.serve(_Gate(rfile, still), write, principal, endpoint, abort)
        return answer


def pipe_broker(*, open_pair=open_pair, **kw):
    """(broker, transport): a `Broker` whose grants are served on the executions' pipes."""
    transport = PipeTransport(open_pair=open_pair, broker_options=kw)
    return transport.broker, transport
