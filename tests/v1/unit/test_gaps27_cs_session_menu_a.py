"""T-1859: round-27 gap probes for claude_sessions/session_menu.py, worktree pv20-fxw6.

Source slice: the row builder (session_menu.py:344-396), the key handlers for rename,
delete, archive, tag, export and resume/fork (:553-632, :653-664), the pure helpers
(_sid_of :143-151, _delete_session :154-170, _move_session :173-197), and the paths the
menu reaches into (transcript.export_transcript :206-242, sessions.load_tags :362-368,
save_name :315-323, launch.build_launch_command :24-219, codex.launch_argv :312-330).

Existing pins not repeated here: test_gaps16/21/24_session_menu_a.py and test_tui_sessions.py.

Probes, each docstring names the lines it leans on:
 1. session_menu.py:154-170         a sid that is '..' (a file named '...jsonl') reaches rmtree on the
                                    parent of the project folder (STRICT XFAIL, recorded, never run)
 2. session_menu.py:164-169         a sid directory that is a symlink is refused, its target survives (passes)
 3. session_menu.py:161, 157-158    a transcript symlink is unlinked, the file it points at survives (passes)
 4. session_menu.py:173-197         moving 'abc' leaves the prefix sibling 'abcd' in place (passes)
 5. session_menu.py:370-385         a title with an OSC escape reaches the row raw (STRICT XFAIL)
 6. session_menu.py:371, 364        a title with a line break reaches the row raw (STRICT XFAIL)
 7. session_menu.py:385, sessions.py:364-366  a tag list of non-strings crashes the row build (STRICT XFAIL)
 8. session_menu.py:385             a tag stored as a bare string is split into letters (STRICT XFAIL)
 9. session_menu.py:654-663, sessions.py:362-368  an unparseable or wrong-shaped tags.json is
                                    overwritten by the next tag write (STRICT XFAIL, two shapes)
10. session_menu.py:557, sessions.py:315-318  a rename to an illegal sid is refused, nothing written (passes)
11. session_menu.py:556-562         the rename failure is flashed, the row keeps its old name (passes)
12. sessions.py:315-318             save_name('..') raises, nothing is written outside the folder (passes)
13. session_menu.py:136, 709-711    the export name from a traversal title stays inside the target folder (passes)
14. transcript.py:225-240           an export never overwrites an existing markdown file (passes)
15. transcript.py:225-227           an unwritable project folder sends the export to the account folder (passes)
16. session_menu.py:141-151, build  a resume or fork id that starts with a dash is refused before argv (passes)
17. launch.py:126-131, codex.py:324-326  a Codex resume id that starts with a dash reaches argv as an option (STRICT XFAIL)

Every path is under tmp_path (harness Sandbox repoints config, home and temp roots). Keys come
from the scripted TuiScript; menu, prompt, flash and editor calls are faked at the names they are
imported under, and no process is started: subprocess.Popen raises if anything tries.
"""
import os
import subprocess

import pytest

from harness import Sandbox, run_flow, make_jsonl, typed, DOWN, ESC

from claude_sessions import codex
from claude_sessions import launch
from claude_sessions import session_menu
from claude_sessions import transcript
from claude_sessions.session_menu import _delete_session, _move_session, sessions_menu
from claude_sessions.sessions import save_name, save_tags, scan_sessions


SID = 'aaaa0000-0000-0000-0000-000000000000'


def flat(*parts):
    out = []
    for p in parts:
        out.extend(p)
    return out


def drive(monkeypatch, keys, folder, actual, extra=()):
    sess = scan_sessions(folder)
    return run_flow(monkeypatch, keys, sessions_menu,
                    sess, folder, 'alpha', actual, list(extra))


def no_process(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError('a process was started')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    monkeypatch.setattr(subprocess, 'run', refuse)


def symlink_or_skip(target, link, is_dir):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f'symlinks unavailable here: {e}')


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/session_menu.py:164-169 sid joined unchecked; a dot-dot sid reaches rmtree of the parent folder')
def test_delete_helper_refuses_a_sid_that_names_the_parent_folder(tmp_path, monkeypatch):
    """session_menu.py:154-170 joins the sid straight onto the folder. A transcript file
    named '...jsonl' scans as the sid '..' (sessions.py:487-514 takes f[:-6]), and
    os.path.isdir(folder/'..') is true, so shutil.rmtree would take the parent of the
    project folder. Filesystem calls are recorded, never executed."""
    root = tmp_path / 'projects'
    folder = root / 'proj'
    folder.mkdir(parents=True)
    removed = []
    monkeypatch.setattr(session_menu.shutil, 'rmtree',
                        lambda p, *a, **k: removed.append(os.path.normpath(p)))
    monkeypatch.setattr(session_menu.os, 'remove',
                        lambda p, *a, **k: removed.append(os.path.normpath(p)))

    _delete_session(str(folder), '..')

    folder_n = os.path.normpath(str(folder))
    assert removed
    assert all(os.path.commonpath([p, folder_n]) == folder_n for p in removed), removed


def test_delete_helper_does_not_follow_a_symlinked_session_directory(tmp_path):
    """session_menu.py:164-169 calls shutil.rmtree on whatever isdir() reports. Python's
    rmtree refuses a symlink, so the error is reported and the outside tree survives."""
    folder = tmp_path / 'proj'
    folder.mkdir()
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep.txt').write_text('keep', encoding='utf-8')
    symlink_or_skip(str(outside), str(folder / SID), is_dir=True)

    errors = _delete_session(str(folder), SID)

    assert errors
    assert (outside / 'keep.txt').read_text(encoding='utf-8') == 'keep'


def test_delete_helper_unlinks_a_symlinked_transcript_without_touching_its_target(tmp_path):
    """session_menu.py:157-161 uses os.remove, which removes the link itself; the file
    it points at is outside the project and must survive."""
    folder = tmp_path / 'proj'
    folder.mkdir()
    target = tmp_path / 'elsewhere.jsonl'
    target.write_text('{}\n', encoding='utf-8')
    symlink_or_skip(str(target), str(folder / f'{SID}.jsonl'), is_dir=False)

    assert _delete_session(str(folder), SID) == []

    assert target.read_text(encoding='utf-8') == '{}\n'
    assert not os.path.lexists(folder / f'{SID}.jsonl')


def test_move_helper_leaves_a_prefix_sibling_in_place(tmp_path):
    """session_menu.py:183-197 builds each source from the sid alone. Moving 'abc' must
    not carry 'abcd' with it, and the sibling's own directory stays where it is."""
    live = tmp_path / 'live'
    arch = live / 'archived'
    live.mkdir()
    for fname in ['abc.jsonl', 'abc.name', 'abcd.jsonl', 'abcd.name']:
        (live / fname).write_text('x', encoding='utf-8')
    (live / 'abc').mkdir()
    (live / 'abcd').mkdir()
    (live / 'abcd' / 'g.txt').write_text('g', encoding='utf-8')

    assert _move_session(str(live), str(arch), 'abc') == []

    assert sorted(os.listdir(live)) == ['abcd', 'abcd.jsonl', 'abcd.name', 'archived']
    assert sorted(os.listdir(arch)) == ['abc', 'abc.jsonl', 'abc.name']


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/session_menu.py:371 title drawn raw, render.clean unused')
def test_row_shows_a_title_with_an_osc_escape_inert(monkeypatch, tmp_path):
    """session_menu.py:370-371 puts the title into the row as-is. The title comes from the
    transcript's ai-title (sessions.py:203-206, which only strips whitespace), and
    render.clean (render.py:42-47) is the inert-text helper the row never calls. A
    terminal OSC in the title would be executed on the user's screen."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1, title='\x1b]0;pwned\x07Real title')
    no_process(monkeypatch)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, ESC), folder, actual)

    assert 'Real title' in cap.plain
    assert '\x1b]0;' not in cap.text


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/session_menu.py:371 multi-line title splits the row; sessions.py:206 keeps the newline')
def test_row_keeps_a_title_with_a_line_break_on_one_line(monkeypatch, tmp_path):
    """session_menu.py:371 writes the title raw. sessions.py:206 keeps interior newlines,
    so a two-line ai-title splits the list row and shifts every row below it. render.clean
    turns a break into a space; the row does not."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1, title='line one\nline two')
    no_process(monkeypatch)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, ESC), folder, actual)

    assert 'line one\nline two' not in cap.plain


@pytest.mark.xfail(strict=True, raises=TypeError, reason='defect: claude_sessions/session_menu.py:385 join of non-string tags raises; sessions.py:364-366 does not check')
def test_row_build_survives_a_tag_list_of_non_strings(monkeypatch, tmp_path):
    """session_menu.py:383-385 joins the stored tags with ' #'.join. sessions.py:364-366
    accepts any dict, so a tags.json holding numbers makes the join raise TypeError and
    the whole list fails to draw. The row should fall back to plain text."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    save_tags(folder, {sids[0]: [1, 2]})
    no_process(monkeypatch)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, ESC), folder, actual)

    assert '#1' in cap.plain


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/session_menu.py:385 string tag split per character; sessions.py:362-366 no shape check')
def test_row_shows_a_bare_string_tag_as_one_tag(monkeypatch, tmp_path):
    """session_menu.py:385 iterates whatever the tag value is. A string 'keep' is joined
    character by character to '#k #e #e #p'. sessions.py:362-366 does not check the shape."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    save_tags(folder, {sids[0]: 'keep'})
    no_process(monkeypatch)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, ESC), folder, actual)

    assert '#keep' in cap.plain


@pytest.mark.parametrize('payload', [
    '{"other-session": ["keep"]',
    '["not", "a", "dict"]',
], ids=['truncated-json', 'wrong-shape'])
@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/session_menu.py:654-663 with sessions.py:362-368 load_tags returns {} then save_tags overwrites tags.json')
def test_tag_write_does_not_overwrite_an_unreadable_tags_file(monkeypatch, tmp_path, payload):
    """session_menu.py:654-663 loads the tags, and on the write goes through save_tags
    (sessions.py:371-372). load_tags (sessions.py:362-368) returns {} for both shapes, so
    the write replaces the file and the other sessions' tags are gone. jsonstore.py:1-14
    names this exact failure and moves the file aside instead."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    path = os.path.join(folder, 'tags.json')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(payload)
    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: 'new')
    no_process(monkeypatch)

    drive(monkeypatch, flat(DOWN, DOWN, typed('t'), ESC), folder, actual)

    with open(path, encoding='utf-8') as f:
        after = f.read()
    quarantined = [n for n in os.listdir(folder) if n.startswith('tags.json.') and 'corrupt' in n]
    assert after == payload or quarantined, after


def test_rename_to_an_illegal_sid_is_refused_and_writes_nothing(tmp_path):
    """session_menu.py:557-562 catches the ValueError that sessions.py:316-317 raises for a
    sid outside the plain pattern, and flashes the failure. No .name file is written
    anywhere, including beside the project."""
    folder = tmp_path / 'proj'
    folder.mkdir()
    with pytest.raises(ValueError):
        save_name(str(folder), '../escape', 'x')
    with pytest.raises(ValueError):
        save_name(str(folder), '..', 'x')
    assert os.listdir(folder) == []
    assert not os.path.exists(tmp_path / 'escape.name')


def test_rename_failure_is_flashed_and_the_row_keeps_its_name(monkeypatch, tmp_path):
    """session_menu.py:557-562: when save_name raises, the menu flashes 'Rename failed'
    with ok=False and does not touch the name cache, so the row keeps its old title.
    save_name is faked to raise, since a real refusal needs a sid that store.py:94-98
    would already reject before the menu draws."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1, title='Old title')
    flashes = []

    def refuse(*a):
        raise ValueError('not a plain session id')

    monkeypatch.setattr(session_menu, 'text_input', lambda *a, **k: 'New')
    monkeypatch.setattr(session_menu, 'save_name', refuse)
    monkeypatch.setattr(session_menu, 'flash',
                        lambda msg, **k: flashes.append((msg, k.get('ok', True))))
    no_process(monkeypatch)

    _ret, cap, _ = drive(monkeypatch, flat(DOWN, DOWN, typed('r'), ESC), folder, actual)

    assert ('Rename failed: not a plain session id', False) in flashes, flashes
    assert 'Old title' in cap.plain
    assert not os.path.exists(os.path.join(folder, f'{sids[0]}.name'))


def test_export_name_from_a_traversal_title_stays_in_the_target_folder(monkeypatch, tmp_path):
    """transcript.py:202-203 slugs the title to [A-Za-z0-9_-], so a renamed title of
    '../../escape' cannot leave project_path (transcript.py:225-227, 233)."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1)
    save_name(folder, sids[0], '../../escape')
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)

    ok, msg = transcript.export_transcript(folder, sids[0], actual)

    assert ok, msg
    written = [n for n in os.listdir(actual) if n.endswith('.md')]
    assert len(written) == 1 and written[0].startswith('claude-session-escape')
    assert not os.path.exists(os.path.join(os.path.dirname(actual), 'escape.md'))


def test_export_never_overwrites_an_existing_markdown_file(monkeypatch, tmp_path):
    """transcript.py:229-236 opens each candidate with mode 'x' and moves on when the name
    is taken. A file that already holds the plain base name must keep its bytes."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1, title='Notes')
    base = os.path.join(actual, 'claude-session-Notes.md')
    with open(base, 'w', encoding='utf-8') as f:
        f.write('MY NOTES')
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)

    ok, msg = transcript.export_transcript(folder, sids[0], actual)

    assert ok, msg
    with open(base, encoding='utf-8') as f:
        assert f.read() == 'MY NOTES'
    assert len([n for n in os.listdir(actual) if n.endswith('.md')]) == 2


def test_export_falls_back_to_the_account_folder_when_the_project_is_read_only(monkeypatch, tmp_path):
    """transcript.py:225-227: when project_path is not writable the export lands in the
    account's project folder, not in the read-only project."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, _enc, folder, sids = sb.add_project(n_sessions=1, title='Locked')
    real_access = os.access

    def access(p, mode, *a, **k):
        if os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(actual)):
            return False
        return real_access(p, mode, *a, **k)

    monkeypatch.setattr(transcript.os, 'access', access)
    monkeypatch.setattr(transcript, 'open_in_editor', lambda p: None)

    ok, msg = transcript.export_transcript(folder, sids[0], actual)

    assert ok, msg
    assert [n for n in os.listdir(folder) if n.endswith('.md')]
    assert not [n for n in os.listdir(actual) if n.endswith('.md')]


def test_claude_resume_and_fork_refuse_option_shaped_ids_before_argv(monkeypatch, tmp_path):
    """session_menu.py:141-151 hands the sid back unchecked. launch.py:126-131 then
    refuses anything that fails checkpoints._PLAIN_SID (checkpoints.py:31), which needs a
    leading letter or digit, before any argv is built. No process is started."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, folder, sids = sb.add_project(n_sessions=1)
    no_process(monkeypatch)
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')

    for choice in ['resume:--dangerously-skip-permissions', 'fork:-x',
                   'resume-named::--all::label']:
        with pytest.raises(RuntimeError, match='not a plain session id'):
            launch.build_launch_command(actual, enc, choice, {'cfgdir': str(sb.cfg), 'effort': '', 'model': '', 'perm': '', 'agent': '', 'name': '', 'prompt': '', 'worktree': '', 'subagent_model': ''})


def test_claude_resume_with_a_plain_id_still_builds_argv(monkeypatch, tmp_path):
    """Control for the refusal above: the same path with a plain id builds the argv with
    the id after -r and nothing starts."""
    sb = Sandbox(monkeypatch, tmp_path)
    actual, enc, folder, sids = sb.add_project(n_sessions=1)
    no_process(monkeypatch)
    monkeypatch.setattr(launch, 'get_claude_exe', lambda: 'C:/fake/claude.exe')

    args, _env, _pf = launch.build_launch_command(actual, enc, f'fork:{sids[0]}',
                                                  {'cfgdir': str(sb.cfg), 'effort': '', 'model': '', 'perm': '', 'agent': '', 'name': '', 'prompt': '', 'worktree': '', 'subagent_model': ''})

    i = args.index('-r')
    assert args[i + 1] == sids[0]
    assert '--fork-session' in args


@pytest.mark.xfail(strict=True, raises=AssertionError, reason='defect: claude_sessions/codex.py:324-326 id unchecked; launch.py:95-99 returns before the plain-id check at launch.py:126-131')
def test_codex_resume_with_a_dash_id_is_not_passed_as_an_option(monkeypatch, tmp_path):
    """codex.py:324-326 appends the id after 'resume' with no check. launch.py:95-99
    returns the codex argv before the plain-id check at launch.py:126-131 ever runs, so
    an id of '--all' reaches the codex command line as a flag."""
    no_process(monkeypatch)

    argv = codex.launch_argv('C:/fake/codex.exe', 'resume:--all', {}, str(tmp_path))

    assert not argv[2].startswith('-'), argv
