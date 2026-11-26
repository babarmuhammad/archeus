from archeus.cli.tui import app as A


class FakeApp:
    conn = {'conn': 'resynced'}

    def can(self, scope):
        return True


def test_resynced_why_not_does_not_say_not_connected():
    why = A.App.why_not(FakeApp(), {'scope': 'control', 'disabled': ''})
    assert why
    assert 'Not connected' not in why
