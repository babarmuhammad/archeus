"""T-1733 — gap probes for `claude_sessions/session_menu.py` at worktree branch pv20-fxh1.

Read first: test_gaps16_session_menu_a.py, test_gaps21_session_menu_a.py,
test_tui_sessions.py, test_regressions.py, test_parity_gate.py, test_features.py.

Probes (branches none of those files pins):
 1. :607-616  live 'd' -> Delete permanently, confirm answers No: transcript and name survive
 2. :586-593  archived 'd' -> Delete permanently, confirm answers No: archived files survive
 3. :551-560  rename prompt cancelled (None): save_name never called, no .name written
 4. :654-661  tag prompt cancelled (None): existing tags kept
 5. :654-661  tag prompt answered blank: the row's tags are removed
 6. :551      'r' in the archived view is guarded off: no prompt, no .name written
 7. :119-122  key_rows() omits the '/' key (blank blurb) and lists no key twice
 8. :157-170  _delete_session('abc') leaves a prefix sibling 'abcd' untouched
 9. xfail :508-509, :557  rename on the other account's row of a shared sid writes the
                          primary account's name file
10. xfail :508-509, :609  delete on the other account's row of a shared sid removes the
                          primary account's transcript
Control (passes): a rename and a delete on the primary account's own row in that same
shared-sid setup hit the primary folder, which proves the fixture orders the rows as
the xfails assume.

Every path is under tmp_path (harness Sandbox repoints config, home and temp roots);
keys come from the scripted TuiScript, never a real terminal. Menu and prompt answers
are faked at session_menu's own names so the branch under test is the one that runs.
"""
import os
import shutil
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from harness import Sandbox, run_flow, make_jsonl, typed, DOWN, ESC  # noqa: E402

from claude_sessions import session_menu                                        # noqa: E402
from claude_sessions import store                                               # noqa: E402
from claude_sessions.session_menu import sessions_menu, _delete_session         # noqa: E402
from claude_sessions.sessions import scan_sessions, save_tags, load_tags, save_name  # noqa: E402


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


def jsonl_names(folder):
    return sorted(f for f in os.listdir(folder) if f.endswith('.jsonl'))


def drive(monkeypatch, keys, folder, actual, extra=()):
    sess = scan_sessions(folder)
    return run_flow(monkeypatch, keys, sessions_menu,
                    sess, folder, 'alpha', actual, list(extra))


def archive_first(folder, sid):
    arch = os.path.join(folder, 'archived')
    os.makedirs(arch, exist_ok=True)
    shutil.move(store.transcript_path(folder, sid), store.transcript_path(arch, sid))
    return arch


def shared_sid_setup(monkeypatch, tmp_path):
    """Primary account and a second account hold the same sid for one project.
    The primary copy is newer, so it sorts above the other account's row."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, folder, sids = sb.add_project(n_sessions=1)
    sid = sids[0]
    other = tmp_path / 'other-cfg' / 'projects' / enc
    other.mkdir(parents=True)
    make_jsonl(str(other / f'{sid}.jsonl'), title='Other account copy')
    os.utime(other / f'{sid}.jsonl', (1_700_000_000, 1_700_000_000))
    os.utime(os.path.join(folder, f'{sid}.jsonl'), (1_800_000_000, 1_800_000_000))
    return sb, actual, folder, str(other), sid


def test_live_delete_cancelled_keeps_the_session(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    sid = sids[0]
    save_name(folder, sid, 'Keep me')
    asked = []
    monkeypatch.setattr(session_menu, 'menu', lambda items, title: 'delete')
    monkeypatch.setattr(session_menu, 'confirm',
                        lambda q, **k: asked.append(q) or False)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, typed('d'), ESC), folder, actual)

    assert len(asked) == 1
    assert jsonl_names(folder) == [f'{sid}.jsonl']
    assert os.path.exists(os.path.join(folder, f'{sid}.name'))
    assert 'Session deleted' not in cap.plain


def test_archived_delete_cancelled_keeps_the_archived_session(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    arch = archive_first(folder, sids[0])
    asked = []
    monkeypatch.setattr(session_menu, 'menu', lambda items, title: 'delete')
    monkeypatch.setattr(session_menu, 'confirm',
                        lambda q, **k: asked.append(q) or False)

    _ret, cap, _ = drive(monkeypatch, flat(typed('A'), typed('d'), ESC, ESC),
                         folder, actual)

    assert len(asked) == 1
    assert jsonl_names(arch) == [f'{sids[0]}.jsonl']
    assert 'Session deleted' not in cap.plain


def test_rename_prompt_cancelled_saves_nothing(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    saved = []
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: None)
    monkeypatch.setattr(session_menu, 'save_name', lambda *a: saved.append(a))

    drive(monkeypatch, flat(DOWN, DOWN, typed('r'), ESC), folder, actual)

    assert saved == []
    assert not os.path.exists(os.path.join(folder, f'{sids[0]}.name'))


def test_tag_prompt_cancelled_keeps_existing_tags(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    save_tags(folder, {sids[0]: ['keep']})
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: None)

    drive(monkeypatch, flat(DOWN, DOWN, typed('t'), ESC), folder, actual)

    assert load_tags(folder) == {sids[0]: ['keep']}


def test_tag_prompt_blank_answer_removes_the_tags(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    save_tags(folder, {sids[0]: ['keep']})
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: '  ,  ')

    drive(monkeypatch, flat(DOWN, DOWN, typed('t'), ESC), folder, actual)

    assert sids[0] not in load_tags(folder)


def test_rename_is_guarded_off_in_the_archived_view(monkeypatch, tmp_path):
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    arch = archive_first(folder, sids[0])
    prompts = []
    monkeypatch.setattr(session_menu, 'text_input',
                        lambda *a, **k: prompts.append(a) or 'X')

    drive(monkeypatch, flat(typed('A'), typed('r'), ESC, ESC), folder, actual)

    assert prompts == []
    assert not os.path.exists(os.path.join(arch, f'{sids[0]}.name'))


def test_key_rows_hide_the_discovery_key_and_list_no_key_twice():
    keys = [k for k, _blurb in session_menu.key_rows()]
    assert '/' not in keys
    assert '?' in keys
    assert len(keys) == len(set(keys))


def test_delete_session_leaves_a_prefix_sibling_alone(tmp_path):
    folder = tmp_path / 'proj'
    folder.mkdir()
    for fname in ['abc.jsonl', 'abc.name', 'abcd.jsonl', 'abcd.name']:
        (folder / fname).write_text('x', encoding='utf-8')
    (folder / 'abc').mkdir()
    (folder / 'abc' / 'f.txt').write_text('f', encoding='utf-8')
    (folder / 'abcd').mkdir()
    (folder / 'abcd' / 'g.txt').write_text('g', encoding='utf-8')

    assert _delete_session(str(folder), 'abc') == []

    assert sorted(os.listdir(folder)) == ['abcd', 'abcd.jsonl', 'abcd.name']
    assert os.listdir(folder / 'abcd') == ['g.txt']


def test_shared_sid_control_primary_row_acts_on_primary(monkeypatch, tmp_path):
    sb, actual, folder, other, sid = shared_sid_setup(monkeypatch, tmp_path)
    saved = []
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: 'X')
    monkeypatch.setattr(session_menu, 'save_name', lambda *a: saved.append(a))

    drive(monkeypatch, flat(DOWN, DOWN, typed('r'), ESC), folder, actual,
          extra=[('work', other)])

    assert saved == [(folder, sid, 'X')]


@pytest.mark.xfail(strict=True, reason=(
    "session_menu.py:508-509 finds the selected row's folder by sid alone, so a rename on "
    "the other account's row of a shared sid writes the primary account's name file "
    "(session_menu.py:557 gets the primary folder)"))
def test_shared_sid_rename_on_other_account_row_writes_that_account(monkeypatch, tmp_path):
    sb, actual, folder, other, sid = shared_sid_setup(monkeypatch, tmp_path)
    saved = []
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: 'X')
    monkeypatch.setattr(session_menu, 'save_name', lambda *a: saved.append(a))

    drive(monkeypatch, flat(DOWN, DOWN, DOWN, typed('r'), ESC), folder, actual,
          extra=[('work', other)])

    assert saved == [(other, sid, 'X')]


@pytest.mark.xfail(strict=True, reason=(
    "session_menu.py:508-509 finds the selected row's folder by sid alone, so a delete on "
    "the other account's row of a shared sid removes the primary account's transcript "
    "(session_menu.py:609 gets the primary folder)"))
def test_shared_sid_delete_on_other_account_row_spares_primary(monkeypatch, tmp_path):
    sb, actual, folder, other, sid = shared_sid_setup(monkeypatch, tmp_path)
    monkeypatch.setattr(session_menu, 'menu', lambda items, title: 'delete')
    monkeypatch.setattr(session_menu, 'confirm', lambda *a, **k: True)

    drive(monkeypatch, flat(DOWN, DOWN, DOWN, typed('d'), ESC), folder, actual,
          extra=[('work', other)])

    assert os.path.exists(os.path.join(folder, f'{sid}.jsonl'))
    assert not os.path.exists(os.path.join(other, f'{sid}.jsonl'))
