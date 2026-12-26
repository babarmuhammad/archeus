from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style


class _Core:
    def get(self, path):
        if path == '/v1/sync':
            return {'client': {'scopes': ['observe', 'control']}}, 1
        return None, None

    def post(self, path, body):
        raise AssertionError('nothing is sent below the minimum width')


def test_an_upper_case_command_below_the_minimum_width_is_ignored_not_a_crash():
    app = A.App(_Core(), Style(False, 'dark', False), size=lambda: (50, 30), stream=False)
    app.signal('stream_open')
    assert app.frame() == ['terminal is 50 columns; Archeus needs 60']
    app.handle(('char', 'M'))
    assert app.mode is None and app.route == {'view': 'now'}
