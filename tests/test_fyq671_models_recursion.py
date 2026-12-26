import urllib.request

from claude_sessions import models


class _Body:
    def __init__(self, raw):
        self.raw = raw

    def read(self, n=-1):
        return self.raw if n < 0 else self.raw[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_a_catalogue_nested_too_deep_to_parse_is_a_failed_fetch(tmp_path, monkeypatch):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'home'))
    monkeypatch.setattr(models, '_cache_path', lambda: str(tmp_path / 'models.json'))
    monkeypatch.setattr(models, '_token', lambda: 'token')
    monkeypatch.setattr(urllib.request, 'urlopen', lambda req, timeout=None: _Body(b'[' * 200000))
    out = models.fetch(refresh=True)
    assert out.get('error')
