from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style


class _NoCore:
    def get(self, path):
        return None, None

    def post(self, path, body):
        raise AssertionError('no command before a document exists')


def test_an_uppercase_key_before_the_first_document_does_not_raise():
    app = A.App(_NoCore(), Style(False, 'dark', False), size=lambda: (120, 40), stream=False)
    app.char('A', [])
