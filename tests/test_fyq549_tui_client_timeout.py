from archeus.cli.tui import app as A
from archeus.cli.tui import client as C


class _StalledCore:
    def get(self, path):
        raise TimeoutError('request deadline')


def test_a_get_that_runs_past_its_deadline_reads_as_unreadable_core_not_a_crash():
    app = A.App(_StalledCore(), None, size=lambda: (100, 30), stream=False)
    got = app.read('/x')
    assert isinstance(got['error'], C.CoreError)
    assert (got['error'].status, got['error'].code) == (0, 'network')
    assert got['data'] is None
