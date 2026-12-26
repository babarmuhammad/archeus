import pytest

from claude_sessions import gui_qt


class Url:
    def __init__(self, text):
        self.text = text

    def toString(self):
        return self.text


ORIGIN = gui_qt._origin('http://127.0.0.1:5555/?k=t')


@pytest.mark.parametrize('text', ['file:///C:/x', 'smb://h/s'])
def test_a_sub_frame_cannot_load_a_local_or_share_scheme(text):
    assert not gui_qt._navigation_allowed(text, False, ORIGIN)


@pytest.mark.parametrize('text', ['https://example.org/', 'about:blank', 'data:text/html,x'])
def test_a_sub_frame_may_load_web_about_blank_and_data(text):
    assert gui_qt._navigation_allowed(text, False, ORIGIN)


def test_the_loopback_origin_ignores_a_default_port():
    assert gui_qt._origin('http://127.0.0.1:80/') == gui_qt._origin('http://127.0.0.1/')
    assert gui_qt._navigation_allowed('http://127.0.0.1/x', True, gui_qt._origin('http://127.0.0.1:80/'))


@pytest.mark.parametrize('text', ['http://[::1', 'http://127.0.0.1:99999999/'])
def test_a_malformed_url_is_refused_without_raising(text):
    assert not gui_qt._navigation_allowed(text, True, ORIGIN)
    assert not gui_qt._navigation_allowed(text, False, ORIGIN)
    assert gui_qt._origin(text) is None


@pytest.mark.parametrize('text', ['http://[::1', 'http://127.0.0.1:99999999/'])
def test_a_malformed_url_is_not_handed_to_the_system_browser(text):
    opened = []
    gui_qt._open_external(Url(text), opened.append)
    assert opened == []
