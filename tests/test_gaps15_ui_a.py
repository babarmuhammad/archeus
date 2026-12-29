"""Gap tests for the per-project path list editor (ui.paths_menu).

It backs extra-paths.txt and add-dirs.txt. The write paths come first, since
they rewrite the user's file, then the add and delete guards, then the cursor.
Keys are scripted and the render calls are stubbed; the files live in tmp_path.
"""
import pytest

from claude_sessions import render, ui

DOWN = ('down', None)
UP = ('up', None)
ENTER = ('enter', None)
DEL = ('del', None)
ESC = ('esc', None)


class Screen:
    def __init__(self, monkeypatch, keys, answers=()):
        self.keys = list(keys)
        self.answers = list(answers)
        self.frames = []
        self.row_labels = []
        self.selected = []
        self.headers = []
        monkeypatch.setattr(ui, 'wait_event', self._wait)
        monkeypatch.setattr(ui, 'text_input', self._text)
        monkeypatch.setattr(render, 'render_frame', self.frames.append)
        monkeypatch.setattr(render, 'header', self._header)
        monkeypatch.setattr(render, 'row', self._row)
        monkeypatch.setattr(render, 'hint_keys', lambda pairs, prefix='', suffix='': '')
        monkeypatch.setattr(render, 'trunc', lambda s, width: s)
        monkeypatch.setattr(render, 'content_width', lambda: 80)

    def _wait(self):
        if not self.keys:
            raise AssertionError('key script exhausted')
        return self.keys.pop(0)

    def _text(self, prompt, default=''):
        return self.answers.pop(0)

    def _header(self, *crumbs):
        self.headers.append(crumbs)
        return ''

    def _row(self, label, selected=False):
        self.row_labels.append(label)
        if selected:
            self.selected.append(label)
        return label

    def run(self, folder, **kw):
        ui.paths_menu(str(folder), 'proj', **kw)


def test_paths_menu_save_format_and_utf8(monkeypatch, tmp_path):
    """Saved as lines joined by newlines with no trailing newline, UTF-8 for
    non-ASCII paths."""
    scr = Screen(monkeypatch, [ENTER, DOWN, ENTER, ESC],
                 answers=['C:\\tools\\bin', 'C:\\café\\bin'])
    scr.run(tmp_path)

    text = (tmp_path / 'extra-paths.txt').read_text(encoding='utf-8')
    assert text == 'C:\\tools\\bin\nC:\\café\\bin'


def test_paths_menu_delete_one_path(monkeypatch, tmp_path):
    """DEL on a path row rewrites the file without that path. DEL on the add
    row is a no-op; see the next test."""
    f = tmp_path / 'extra-paths.txt'
    f.write_text('C:\\a\nC:\\b\nC:\\c\n', encoding='utf-8')
    Screen(monkeypatch, [DEL, DOWN, DEL, ESC]).run(tmp_path)

    assert f.read_text(encoding='utf-8') == 'C:\\b'


def test_paths_menu_del_on_add_or_back_writes_nothing(monkeypatch, tmp_path):
    """DEL on the add and back rows does not rewrite the file. The trailing
    newline in the seed would be lost by any save, so it marks a write."""
    f = tmp_path / 'extra-paths.txt'
    f.write_text('C:\\a\n', encoding='utf-8')
    Screen(monkeypatch, [DOWN, DEL, DOWN, DEL, ESC]).run(tmp_path)

    assert f.read_text(encoding='utf-8') == 'C:\\a\n'


def test_paths_menu_add_guards(monkeypatch, tmp_path):
    """An already-listed path is not added twice, and an empty answer is
    ignored. Both leave the file as it was; a real path is appended."""
    f = tmp_path / 'extra-paths.txt'
    f.write_text('C:\\a\n', encoding='utf-8')
    Screen(monkeypatch, [DOWN, ENTER, DOWN, ENTER, DOWN, ENTER, ESC],
           answers=['C:\\a', '', 'D:\\b']).run(tmp_path)

    assert f.read_text(encoding='utf-8') == 'C:\\a\nD:\\b'


def test_paths_menu_esc_and_back_no_write(monkeypatch, tmp_path):
    """Leaving through the Back row or with ESC returns without writing."""
    f = tmp_path / 'extra-paths.txt'
    f.write_text('C:\\a\n', encoding='utf-8')
    Screen(monkeypatch, [DOWN, DOWN, ENTER]).run(tmp_path)
    assert f.read_text(encoding='utf-8') == 'C:\\a\n'

    Screen(monkeypatch, [ESC]).run(tmp_path)
    assert f.read_text(encoding='utf-8') == 'C:\\a\n'


def test_paths_menu_load_missing_and_blank_lines(monkeypatch, tmp_path):
    """A missing file loads as an empty list and is not created. Blank lines
    are dropped and surrounding whitespace is stripped."""
    scr = Screen(monkeypatch, [ESC])
    scr.run(tmp_path)
    assert not (tmp_path / 'extra-paths.txt').exists()

    f = tmp_path / 'extra-paths.txt'
    f.write_text('\n  C:\\a  \n\n\tD:\\b\n\n', encoding='utf-8')
    original = f.read_bytes()
    scr = Screen(monkeypatch, [ESC])
    scr.run(tmp_path)

    assert scr.row_labels == ['C:\\a', 'D:\\b', '+ Add new path', 'Back']
    assert f.read_bytes() == original


def test_paths_menu_nav_wraps(monkeypatch, tmp_path):
    """Up from the first row wraps to Back, and down from Back wraps to the
    first row."""
    (tmp_path / 'extra-paths.txt').write_text('C:\\a\nC:\\b\n', encoding='utf-8')
    scr = Screen(monkeypatch, [UP, DOWN, ESC])
    scr.run(tmp_path)

    assert scr.selected == ['C:\\a', 'Back', 'C:\\a']


def test_paths_menu_none_configured_row_not_navigable(monkeypatch, tmp_path):
    """An empty list shows the '(none configured)' line, which is dim and is
    skipped by the cursor: the first selection is the add row, then Back."""
    scr = Screen(monkeypatch, [DOWN, ESC])
    scr.run(tmp_path)

    assert scr.selected == ['+ Add new path', 'Back']
    assert any('(none configured)' in str(line) for line in scr.frames[0])


def test_paths_menu_add_dirs_filename(monkeypatch, tmp_path):
    """The filename and title select the add-dirs file and its header, and
    extra-paths.txt is left alone."""
    scr = Screen(monkeypatch, [ENTER, ESC], answers=['C:\\x'])
    scr.run(tmp_path, filename='add-dirs.txt', title='ADD DIRS (--add-dir)')

    assert (tmp_path / 'add-dirs.txt').read_text(encoding='utf-8') == 'C:\\x'
    assert not (tmp_path / 'extra-paths.txt').exists()
    assert scr.headers[0][-1] == 'ADD DIRS (--add-dir)'


def test_paths_menu_creates_a_missing_project_folder(monkeypatch, tmp_path):
    folder = tmp_path / 'projects' / 'Enc-never-used'
    scr = Screen(monkeypatch, [ENTER, ESC], answers=['C:\\x'])
    errors = []
    try:
        scr.run(folder)
    except OSError as e:
        errors.append(e)

    assert errors == []
    assert (folder / 'extra-paths.txt').read_text(encoding='utf-8') == 'C:\\x'
