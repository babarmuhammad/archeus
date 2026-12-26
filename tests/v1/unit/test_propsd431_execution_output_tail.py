"""T-3319: pins the execution-output tail a V2 client reads (V2-A2/PV-4 seam).

What a client that tails an execution's output is allowed to rely on, pinned as
V1 ships it — no source file is edited here:
  * `archeus/core/execution/output.py:16-56` — `MAX_EVENTS`/`MAX_BYTES`, the
    `_window` tail (`start = max(offset, size - MAX_BYTES)`, the whole-line
    trim, the `FileNotFoundError` arm) and `read` (the `pid`/`adapter`
    `available: false` arms, the `adapter.inspect(handle, start)` call, the
    `[redact_json(e) for e in snap.events[-MAX_EVENTS:]]` redaction and the
    `truncated`/`next_offset` answers);
  * `archeus/core/application/public.py:94-97` — `public_output`'s
    `system_value(out['events'], homes, path_keys=PATH_KEYS)`, the only layer
    that turns a home path into a ref;
  * composed the way `archeus/api/routes.py:677-680` composes them:
    `return 200, public_output(output.read(e, adapter, offset), homes)`.

Pure unit tests: no harness adapter class is imported or instantiated (a
`StubAdapter` answers `inspect`), no process, no DB, no thread, no network.
The execution is a `SimpleNamespace` supplying only the three attributes `read`
touches (`id`, `pid`, `create_time`). The only file written is the execution's
own `stream` under the per-test `ARCHEUS_HOME` that `tests/v1/conftest.py`
sets; the "home" of probe 4 is a synthetic `tmp_path` path, never a real one.
"""

import json
import os
from types import SimpleNamespace

from archeus.core.application.public import public_output
from archeus.core.domain import ids
from archeus.core.execution import output
from archeus.core.homes import Homes
from archeus.infra.paths import ExecPaths

# The secret shape the shipped redactor recognises (core/redact.py:36-40,
# `sk-[A-Za-z0-9_\-]{8,}`); the SYNTH marker style is the one already used in
# tests/v1/integration/test_stream_redaction_red_team.py. Synthetic, of course.
SECRET_BODY = 'SYNTHBODYabcdef0123456789'
SECRET = 'sk-' + SECRET_BODY


def _execution(pid=4242):
    """The stand-in `read` accepts: it touches only id/pid/create_time (output.py:46-53)
    and `base.ProcessHandle` (harnesses/base.py:229-235) just stores them."""
    return SimpleNamespace(id=ids.new_id('execution'), pid=pid, create_time=1.0)


def _lines(n, width=None):
    """n whole JSONL lines; with *width* each line (the `\n` included) is exactly that many bytes."""
    out = []
    for i in range(n):
        body = 'l%03d' % i
        if width is not None:
            body += 'p' * (width - 10 - len(body))      # `{"t": "<body>"}` + `\n` = len(body) + 10
        out.append({'t': body})
    return out


def _write_stream(execution, lines):
    """The execution's own stream file under the per-test ARCHEUS_HOME (tests/v1/conftest.py);
    nothing is written anywhere else. Returns the byte size."""
    paths = ExecPaths(execution.id)
    os.makedirs(paths.dir, exist_ok=True)
    data = b''.join(json.dumps(ln).encode('utf-8') + b'\n' for ln in lines)
    with open(paths.stream, 'wb') as f:
        f.write(data)
    return len(data)


class StubAdapter:
    """Stand-in for a harness adapter — no adapter class is imported. `inspect(handle, start)`
    records `(handle, start)` and answers the whole JSON lines after byte *start*, in order,
    plus the byte offset just after them (the rest of a line the read starts inside is skipped,
    a trailing partial line stays unread — the discipline `base.read_stream` documents). The
    stub's own arithmetic is never what a probe asserts: only what `read` asked for, and what
    `read` returned, are pinned."""

    def __init__(self, path):
        self.path = path
        self.calls = []

    def inspect(self, handle, start):
        self.calls.append((handle, start))
        try:
            with open(self.path, 'rb') as f:
                data = f.read()
        except FileNotFoundError:
            return SimpleNamespace(events=[], offset=start)
        if start >= len(data):
            return SimpleNamespace(events=[], offset=start)          # nothing new: an idle tail
        pos = start
        if pos > 0 and data[pos - 1:pos] != b'\n':                   # inside a line: skip its rest
            nl = data.find(b'\n', pos)
            if nl < 0:
                return SimpleNamespace(events=[], offset=start)      # partial line: left for later
            pos += nl + 1
        end = max(pos, data.rfind(b'\n', pos) + 1)                   # whole lines only
        lines = [ln for ln in data[pos:end].split(b'\n') if ln]
        return SimpleNamespace(events=[json.loads(ln) for ln in lines], offset=end)


def _stub(execution):
    return StubAdapter(ExecPaths(execution.id).stream)


# ── probe 1: the offset contract (the half-duplex rule) ──

def test_the_adapter_is_asked_at_a_byte_boundary_and_the_offset_comes_back():
    """output.py:50-53 asks the adapter at `start`, :56 answers `next_offset=snap.offset`;
    a reconnect from that offset must not speak the same turns twice."""
    execution = _execution()
    size = _write_stream(execution, _lines(3))
    adapter = _stub(execution)

    out = output.read(execution, adapter, 0)
    handle, start = adapter.calls[0]
    assert start == 0                                            # asked at a byte boundary
    assert (handle.execution_id, handle.pid, handle.create_time) == (execution.id, 4242, 1.0)
    assert [e['t'] for e in out['events']] == ['l000', 'l001', 'l002']   # all three, in order
    assert out['offset'] == 0                                    # the request is echoed
    assert out['next_offset'] == size                            # the stub's consumed bytes
    assert out['available'] is True
    assert out['truncated'] is False

    # the same client reconnecting from next_offset: asked at that same offset, answered empty
    out2 = output.read(execution, adapter, out['next_offset'])
    assert adapter.calls[1][1] == size                           # not re-read from 0, not rewound
    assert out2['events'] == []                                  # no turn spoken twice
    assert out2['offset'] == size and out2['next_offset'] == size
    assert out2['available'] is True and out2['truncated'] is False


# ── probe 2: the window is a tail's memory, and the answer says so ──

def test_the_window_is_a_tails_not_the_file(monkeypatch):
    """output.py:31 (`start = max(offset, size - MAX_BYTES)`) and the `cut` from :39:
    a spoken tail may run against a long stream without its own memory going long."""
    execution = _execution()
    size = _write_stream(execution, _lines(8, width=25))         # eight whole lines, 200 bytes
    assert size == 200
    monkeypatch.setattr(output, 'MAX_BYTES', 8)                  # patched through the module, restored by monkeypatch
    adapter = _stub(execution)

    out = output.read(execution, adapter, 0)
    assert adapter.calls[0][1] >= size - 8                       # the window starts at the tail
    assert out['truncated'] is True                              # `cut` from :39, answered at :55
    assert out['available'] is True                              # the :46-56 document, well-formed
    assert out['offset'] == 0                                    # the request echoed
    assert isinstance(out['next_offset'], int) and out['next_offset'] >= size - 8
    assert isinstance(out['events'], list)


# ── probe 3: the one redactor is inside the reader ──

def test_a_key_in_the_stream_never_leaves_the_reader():
    """output.py:54, `[redact_json(e) for e in snap.events[-MAX_EVENTS:]]`: the raw stream
    keeps the key, the reader never hands it out. The body being gone is the whole contract;
    no masked spelling is asserted."""
    execution = _execution()
    _write_stream(execution, [{'type': 'stderr', 'text': 'login with key %s now' % SECRET}])
    with open(ExecPaths(execution.id).stream, 'rb') as f:
        assert SECRET_BODY.encode() in f.read()                  # the file still holds it

    out = output.read(execution, _stub(execution), 0)
    assert out['available'] is True
    assert SECRET_BODY not in json.dumps(out['events'])          # :54 — the reader does not


# ── probe 4: the home scrub is the route's layer, not the read's ──

def test_the_home_scrub_is_the_routes_layer_not_the_reads(tmp_path):
    """routes.py:680 composes `public_output(output.read(...), homes)`; public.py:94-97's
    `system_value(out['events'], homes, path_keys=PATH_KEYS)` is the ONLY layer that turns a
    home path into a ref. A V2 client that skipped it would speak homes aloud. The home here
    is a synthetic tmp_path path, never a real one, and it is never created on disk."""
    execution = _execution()
    home = str(tmp_path / 'synthetic-home')
    _write_stream(execution, [{'type': 'stderr', 'text': 'reading %s/settings' % home}])

    out = output.read(execution, _stub(execution), 0)
    assert home in out['events'][0]['text']                      # the read itself does NOT scrub homes

    homes = Homes([home], [], shorts=lambda _: None)             # the injected-probe Homes the red-team rig uses
    scrubbed = public_output(out, homes)
    assert home not in scrubbed['events'][0]['text']             # public.py:94-97 is what removes it
    assert scrubbed['available'] is out['available']             # the scrub layer only touches events


# ── probe 5: the two `available: false` arms and the missing-file arm ──

def test_no_process_and_no_adapter_are_an_empty_unavailable_answer():
    """output.py:48-49 (`pid is None or adapter is None`) answers the :46-47 document exactly,
    without reaching the adapter; the :27-28 `FileNotFoundError` arm answers the same shape
    with `available: True`. A tail loop tells 'no process yet' from 'the file is not there
    yet', and never sees an exception for either."""
    execution = _execution()
    adapter = _stub(execution)                                   # its stream is never written

    for pid, adm in ((None, adapter), (4242, None)):             # no process; no adapter
        out = output.read(SimpleNamespace(id=execution.id, pid=pid, create_time=1.0), adm, 7)
        assert out == {'execution_id': execution.id, 'offset': 7, 'next_offset': 7,
                       'events': [], 'truncated': False, 'available': False}
    assert adapter.calls == []                                   # adapter.inspect never reached

    # live pid, live adapter, stream file that does not exist yet (_window's :27-28 arm)
    out = output.read(execution, adapter, 0)
    assert out == {'execution_id': execution.id, 'offset': 0, 'next_offset': 0,
                   'events': [], 'truncated': False, 'available': True}
    assert adapter.calls and adapter.calls[0][1] == 0


# ── probe 6: the tail is bounded and says so ──

def test_the_tail_is_bounded_and_says_so(monkeypatch):
    """The caps :16-19 are the numbers the caps :39/:54-55 use; with the cap patched through
    `output.MAX_EVENTS` (restored by monkeypatch), five answered events arrive as at most two
    and `truncated is True` — a spoken tail can never claim to be the whole output."""
    assert output.MAX_EVENTS == 1000
    assert output.MAX_BYTES == 4 << 20

    execution = _execution()
    _write_stream(execution, _lines(5))
    monkeypatch.setattr(output, 'MAX_EVENTS', 2)
    adapter = _stub(execution)

    out = output.read(execution, adapter, 0)
    assert len(out['events']) <= 2                               # :54's `[-MAX_EVENTS:]` slice
    assert out['truncated'] is True                              # :55, `len(snap.events) > MAX_EVENTS`
    assert out['available'] is True
