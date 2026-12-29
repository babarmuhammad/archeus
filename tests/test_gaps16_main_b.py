"""T-1523 · Close the test gaps in claude_sessions/main.py hidden-projects screen
and harness detail screen (_hidden_projects_menu, _harnesses_screen).

Source range: ``claude_sessions/main.py`` lines 113-252 at worktree tip
9df6af9c (card line numbers were at 96c7af15). Highest-risk branches first: the
hide toggle (it writes the project defaults in settings), then the harness detail.

Candidate probes, not measured coverage. The real toggle path is already covered
by tests/test_hidden_projects.py, so the toggle test here fakes the config calls
and checks the arguments and the escape paths only:
 1. main.py:121-129  Enter toggles through set_project_hidden; empty selection returns
                     -> test_hidden_menu_toggle_and_escape
 2. main.py:117-124  row label box and basename, full path for a drive root
                     -> test_hidden_menu_labels_and_root_fallback
 3. main.py:146-156  harness rows: installed mark and surface count, or not installed
                     -> test_harness_list_rows
 4. main.py:160-163  detail without exe: (not found), descriptor fields, 'default' effort
                     -> test_harness_detail_lines_without_exe
 5. main.py:165-170  doctor error gives no version or sign-in line
                     -> test_harness_doctor_error_is_silent
 6. main.py:170-177  version suffix only when latest differs; sign-in yes/no/absent
                     -> test_harness_version_and_signin_lines
 7. main.py:178-182  WHAT WORKS HERE sorted, + with what, - with why
                     -> test_harness_caps_sorted_plus_minus
 8. main.py:183      pager gets [label] crumbs and 'Esc back'
                     -> test_harness_pager_call_and_escape
 9. main.py:167      doctor returning None is treated as {}
                     -> test_harness_doctor_none_result
10. main.py:130-133, 155-156  finite menu queue: the screen must return, not spin
                     -> test_harness_screen_finite_queue_guard
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, harnesses as h, main as main_mod, ui  # noqa: E402


class Menu:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, items, title, *args, **kwargs):
        self.calls.append((list(items), title))
        if not self.answers:
            raise AssertionError('menu called more times than scripted')
        return self.answers.pop(0)


DESC = {
    'claude': {'label': 'Claude Code', 'instructions_file': 'CLAUDE.md',
               'efforts': ['', 'high'], 'doctor': True},
    'codex': {'label': 'Codex', 'instructions_file': 'AGENTS.md',
              'efforts': ['low'], 'doctor': False},
}


def patch_harnesses(monkeypatch, exes, impl=None):
    monkeypatch.setattr(h, 'ids', lambda: list(DESC))
    monkeypatch.setattr(h, 'descriptor', lambda hid=None: DESC[hid])
    monkeypatch.setattr(h, 'exe', lambda hid=None: exes.get(hid))
    monkeypatch.setattr(h, 'home_dir', lambda hid=None: 'HOME-' + hid)
    monkeypatch.setattr(h, 'CAPS', {'alpha': 'does alpha', 'zeta': 'does zeta'})
    monkeypatch.setattr(h, 'cap', lambda hid, key: (key == 'alpha', 'why ' + key))
    monkeypatch.setattr(h, 'impl', impl or (lambda key, hid=None: lambda home: None))


def run_screen(monkeypatch, answers, exes, impl=None):
    patch_harnesses(monkeypatch, exes, impl)
    menu = Menu(answers)
    pages = []
    monkeypatch.setattr(main_mod, 'menu', menu)
    monkeypatch.setattr(ui, 'pager', lambda crumbs, lines, hint='', **kw: pages.append((crumbs, lines, hint)))
    main_mod._harnesses_screen()
    return menu, pages


def detail_lines(monkeypatch, exes, impl=None):
    _menu, pages = run_screen(monkeypatch, ['claude', None], exes, impl)
    assert len(pages) == 1
    return pages[0][1]


def doc_impl(doc):
    return lambda key, hid=None: (lambda home: doc)


def test_hidden_menu_toggle_and_escape(monkeypatch, tmp_path):
    hidden = {'enc-b'}
    calls = []
    monkeypatch.setattr(config, 'hidden_projects', lambda s=None: set(hidden))
    monkeypatch.setattr(config, 'set_project_hidden', lambda enc, flag=True: calls.append((enc, flag)))
    grouped = [(0, str(tmp_path / 'a'), 'enc-a', '', ''),
               (0, str(tmp_path / 'b'), 'enc-b', '', '')]
    menu = Menu(['enc-a', 'enc-b', None])
    monkeypatch.setattr(main_mod, 'menu', menu)
    main_mod._hidden_projects_menu(grouped)
    assert calls == [('enc-a', True), ('enc-b', False)]
    assert len(menu.calls) == 3

    calls.clear()
    monkeypatch.setattr(main_mod, 'menu', Menu(['']))
    main_mod._hidden_projects_menu(grouped)
    assert calls == []


def test_hidden_menu_labels_and_root_fallback(monkeypatch, tmp_path):
    root = os.path.abspath(os.sep)
    assert os.path.basename(root) == ''
    grouped = [(0, str(tmp_path / 'alpha'), 'enc-a', '', ''),
               (0, root, 'enc-root', '', '')]
    monkeypatch.setattr(config, 'hidden_projects', lambda s=None: {'enc-root'})
    menu = Menu([None])
    monkeypatch.setattr(main_mod, 'menu', menu)
    main_mod._hidden_projects_menu(grouped)
    items, _title = menu.calls[0]
    labels = [label for label, _value in items]
    assert [value for _label, value in items] == ['enc-a', 'enc-root']
    assert '☑' in labels[0] and 'alpha' in labels[0]
    assert '☐' in labels[1] and root in labels[1]


def test_harness_list_rows(monkeypatch):
    menu, _pages = run_screen(monkeypatch, [None], {'claude': '/bin/claude'})
    items, title = menu.calls[0]
    assert 'Enter for detail' in title
    claude, codex = items
    assert claude[1] == 'claude' and codex[1] == 'codex'
    assert claude[0].startswith('●') and 'Claude Code' in claude[0]
    assert '1 of 2 surfaces unavailable' in claude[0]
    assert codex[0].startswith('○') and 'not installed' in codex[0]


def test_harness_detail_lines_without_exe(monkeypatch):
    lines = detail_lines(monkeypatch, {})
    assert lines[0].startswith('binary') and '(not found)' in lines[0]
    assert lines[1].startswith('home') and lines[1].endswith('HOME-claude')
    assert lines[2].startswith('instructions file') and lines[2].endswith('CLAUDE.md')
    assert lines[3].startswith('effort scale') and lines[3].endswith('default, high')
    assert lines[4] == ''
    assert lines[5] == 'WHAT WORKS HERE'


def test_harness_doctor_error_is_silent(monkeypatch):
    def boom(home):
        raise RuntimeError('doctor exploded')

    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'},
                         impl=lambda key, hid=None: boom)
    assert not any(ln.startswith('version') or ln.startswith('signed in') for ln in lines)
    assert lines[0].startswith('binary')
    assert 'WHAT WORKS HERE' in lines


def test_harness_version_and_signin_lines(monkeypatch):
    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'},
                         impl=doc_impl({'version': '1.0', 'latest': '1.2', 'auth': 'ok'}))
    assert lines[0].startswith('version') and '1.0   (1.2 available)' in lines[0]
    assert lines[1].startswith('signed in') and lines[1].endswith('yes')

    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'},
                         impl=doc_impl({'version': '1.0', 'latest': '1.0', 'auth': 'expired'}))
    assert lines[0].startswith('version') and '(' not in lines[0]
    assert lines[1].startswith('signed in') and lines[1].endswith('no')

    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'},
                         impl=doc_impl({'version': '1.0'}))
    assert not any(ln.startswith('signed in') for ln in lines)


def test_harness_caps_sorted_plus_minus(monkeypatch):
    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'})
    tail = lines[lines.index('WHAT WORKS HERE') + 1:]
    assert len(tail) == 2
    assert '+ alpha' in tail[0] and 'does alpha' in tail[0]
    assert '- zeta' in tail[1] and 'why zeta' in tail[1]


def test_harness_pager_call_and_escape(monkeypatch):
    menu, pages = run_screen(monkeypatch, ['claude', None], {'claude': '/bin/claude'})
    assert len(pages) == 1
    crumbs, _lines, hint = pages[0]
    assert crumbs == ['Claude Code']
    assert hint == 'Esc back'
    assert len(menu.calls) == 2


def test_harness_doctor_none_result(monkeypatch):
    lines = detail_lines(monkeypatch, {'claude': '/bin/claude'}, impl=doc_impl(None))
    assert not any(ln.startswith('version') or ln.startswith('signed in') for ln in lines)
    assert 'WHAT WORKS HERE' in lines


def test_harness_screen_finite_queue_guard(monkeypatch):
    menu, pages = run_screen(monkeypatch, ['codex', 'claude', None],
                             {'codex': '/bin/codex', 'claude': '/bin/claude'})
    assert len(pages) == 2
    assert len(menu.calls) == 3
