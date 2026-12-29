"""archeus/cli/gui.py: the tray's Pause all turns a Core refusal into words. Core's refusal
detail can carry a secret, so the words must go through the same redaction and cleaning the
CLI applies (main.py: clean(redact(sync.explain(...)))). The secret here is built from
fragments, and the Core answer is a fake that raises the client's CoreError."""

import pytest

from archeus.cli import gui
from archeus.cli.tui import client

SECRET = 'sk-' + 'live-' + 'AAAA1111BBBB2222CCCC3333'
ESC = chr(27)


class Own:
    def __init__(self, error):
        self.error = error

    def post(self, path, body):
        raise self.error


INFO = {'port': 9001, 'pid': 7}


def test_a_pause_all_refusal_carrying_a_secret_does_not_show_it_in_the_tray():
    err = client.CoreError(403, 'refused', {'why': 'api_key=' + SECRET})
    text = gui.Shell(INFO, Own(err)).pause_all()
    assert SECRET not in text
    assert text.startswith('Refused')


def test_a_pause_all_refusal_with_terminal_escapes_is_cleaned_before_the_tray_shows_it():
    err = client.CoreError(403, 'refused', {'why': ESC + ']52;c;aGk=' + chr(7) + 'stop'})
    text = gui.Shell(INFO, Own(err)).pause_all()
    assert ESC not in text and chr(7) not in text
