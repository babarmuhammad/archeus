"""fyq587 T-3131: models.fetch reads at most a fixed number of bytes of the catalogue,
so an oversized answer is refused before json.loads sees it."""

import pytest

from claude_sessions import models as m


class _Resp:
    def __init__(self, body):
        self._body = body

    def read(self, n=-1):
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def net(monkeypatch, tmp_path):
    monkeypatch.setattr(m, '_cache_path', lambda: str(tmp_path / 'models.json'))
    monkeypatch.setattr(m, '_token', lambda: 'token')
    monkeypatch.setattr(m._c, 'load_settings', lambda: {})

    def serve(body):
        monkeypatch.setattr(m.urllib.request, 'urlopen', lambda req, timeout=None: _Resp(body))
    return serve


def test_an_oversized_catalogue_is_refused_even_though_it_is_valid_json(net):
    net(b'{"data": []}' + b' ' * (8 * 1024 * 1024))
    out = m.fetch(refresh=True)
    assert out['models'] == []
    assert 'too large' in out['error']


def test_a_small_catalogue_is_still_read(net):
    net(b'{"data": []}')
    assert m.fetch(refresh=True)['error'] == 'the catalogue came back empty'
