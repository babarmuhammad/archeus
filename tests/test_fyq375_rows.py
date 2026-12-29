import os
import socket
from types import SimpleNamespace

import pytest

from archeus.api import auth, server
from archeus.cli.tui import present
from archeus.core.domain import instants


def test_an_expired_launch_code_is_swept_by_the_next_pop():
    now = [0.0]
    codes = auth.LaunchCodes(clock=lambda: now[0], ttl=10)
    codes._mint('minter')
    now[0] = 20.0
    assert codes._pop('not-a-code') is None
    assert codes._codes == {}


class _StalledClient:
    def write(self, data):
        raise socket.timeout('the client stopped reading')

    def flush(self):
        pass


def test_a_stalled_stream_write_is_a_closed_client_not_a_500():
    with pytest.raises(ConnectionError):
        server.Handler.write(SimpleNamespace(wfile=_StalledClient()), b'data: x\n\n')


def test_an_asset_requested_in_another_case_is_served_from_its_stored_name(tmp_path, monkeypatch):
    assets = tmp_path / 'assets'
    assets.mkdir()
    (assets / 'Index.js').write_bytes(b'stored')
    monkeypatch.setattr(os.path, 'normcase', str.lower)
    status, raw = server.Static(str(tmp_path)).asset('index.js')
    assert status == 200 and raw.body == b'stored'


def test_a_tui_timestamp_is_read_by_the_same_grammar_as_core():
    for text in ('2025-11-14T10:00:00.5Z', '2025-11-14T10:00:00.1234567Z', '2025-11-14T10:00:00+0000', 'garbage'):
        at = instants.instant(text)
        assert present._ms(text) == (None if at is None else at.timestamp() * 1000)
