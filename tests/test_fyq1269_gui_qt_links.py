import pytest

from claude_sessions import gui_qt


class Url:
    def __init__(self, text):
        self.text = text

    def toString(self):
        return self.text


ORIGIN = gui_qt._origin('http://127.0.0.1:5555/?k=t')


def test_a_file_link_is_not_handed_to_the_system_browser():
    opened = []
    gui_qt._open_external(Url('file:///C:/x'), opened.append)
    assert opened == []


@pytest.mark.parametrize('text', ['https://example.invalid/', 'http://example.invalid/'])
def test_a_web_link_is_handed_to_the_system_browser(text):
    opened = []
    gui_qt._open_external(Url(text), opened.append)
    assert [u.text for u in opened] == [text]


def test_a_main_frame_navigation_off_the_window_origin_is_refused():
    assert not gui_qt._navigation_allowed('https://example.invalid/', True, ORIGIN)
    assert not gui_qt._navigation_allowed('file:///C:/x', True, ORIGIN)
    assert not gui_qt._navigation_allowed('http://127.0.0.1:6666/x', True, ORIGIN)


def test_the_window_origin_and_sub_frames_are_not_refused():
    assert gui_qt._navigation_allowed('http://127.0.0.1:5555/x', True, ORIGIN)
    assert gui_qt._navigation_allowed('https://example.invalid/', False, ORIGIN)
