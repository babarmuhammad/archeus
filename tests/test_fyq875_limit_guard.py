from archeus.core.application import executions


class _Unmakeable:
    """An instant whose local conversion raises OSError on every platform."""

    def replace(self, **kw):
        return self

    def astimezone(self, *a):
        raise OSError('no local time for this instant')


def test_fyq875_a_naive_limit_the_platform_cannot_localise_releases(monkeypatch):
    monkeypatch.setattr(executions.instants, 'instant', lambda iso: _Unmakeable())
    assert executions.limit_passed('2026-01-01T00:00:00', 0.0) is True
