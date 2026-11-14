"""T-1831: gap probes for claude_sessions/skills.py at worktree pv20-fxt4.

Source lines leaned on: skills.py:103-135 (parse_skill, closing fence 114, key loop
119-134), 138-151 (write_skill, one-line values 143), 177-178 (_slug), 392-417
(install_skill: name from basename 403, same-path guard 408-409, rmtree 412-413,
copytree 414, except 416-417), 420-425 (delete_skill), 428-525 (install_from_git:
remote check 454-456, clone 457, plan 469-496, review gate 498-499, agent writes
508-519 with the exec_model regex at 516, temp cleanup 524-525), 528-547
(install_personal), 550-564 (delete_personal: basename 557, rmtree 562), 356-387
(migrate_library: flag 370, dest 376, skip 377-378, copytree 381, flag saved 385-386),
803-813 (write_skill_raw).

Not repeated, already pinned by tests/test_gaps10_skills_a..d.py,
tests/test_gaps23_skills_a.py, tests/test_skills_trailing_sep.py and
tests/test_skillscan.py: unclosed fence, unreadable SKILL.md, folded blocks, BOM and
CRLF, dest or dest_root as a regular file, trailing separators, relative '.' source,
the review gate rejecting and approving a clone.

Faked: every config root (tmp_path), harness skill and project roots, proc.run (the
only subprocess seam, git clone), skillscan.review_gate, tempfile.mkdtemp (recorded,
not replaced), config.save_settings. Symlink probes skip when os.symlink is refused.
"""

import os
import re
import shutil
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import harnesses, proc, skillscan, skills  # noqa: E402


SKILL_TEXT = '---\nname: deck\ndescription: Build decks for the team when asked to present\n---\n\nbody\n'


def _write(path, text):
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    with open(str(path), 'w', encoding='utf-8') as f:
        f.write(text)


def _skill(root, name, text=SKILL_TEXT):
    d = root / name
    _write(d / 'SKILL.md', text)
    return d


def _link(target, link, is_dir):
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip('os.symlink is not allowed here')


def _snapshot(root):
    out = {}
    for base, dirs, files in os.walk(str(root)):
        for n in dirs:
            out[os.path.relpath(os.path.join(base, n), str(root))] = None
        for n in files:
            p = os.path.join(base, n)
            with open(p, 'rb') as f:
                out[os.path.relpath(p, str(root))] = f.read()
    return out


# ── frontmatter ──────────────────────────────────────────────

def test_text_without_a_leading_fence_has_no_meta_and_the_whole_text_is_body(tmp_path):
    """parse_skill:113 only parses when the file starts with '---'; otherwise meta is {}
    and the whole text is the body, so list_skills falls back to the directory name."""
    text = 'name: deck\ndescription: not frontmatter at all\n---\nbody\n'
    d = _skill(tmp_path, 'deck', text)

    meta, body = skills.parse_skill(str(d))

    assert meta == {}
    assert body == text


def test_duplicate_frontmatter_keys_keep_the_last_value(tmp_path):
    """parse_skill:132 assigns meta[key] on every line, so a repeated key silently
    overwrites the earlier one. Pinned as current behaviour, not a defect."""
    d = _skill(tmp_path, 'deck', '---\nname: first\nname: second\n---\n\nbody\n')

    meta, _ = skills.parse_skill(str(d))

    assert meta['name'] == 'second'


def test_write_skill_coerces_non_string_values_and_reads_them_back_as_text(tmp_path):
    """write_skill:143 str()s every value, and parse_skill only ever returns strings,
    so a bool or list written through write_skill comes back as its text form. The
    disable flag written as True reads as 'true', which _quality:264 treats as disabled."""
    d = tmp_path / 'deck'
    ok = skills.write_skill(str(d), {'name': 123, 'description': ['a', 'b'],
                                     'disable-model-invocation': True}, 'body')

    meta, _ = skills.parse_skill(str(d))

    assert ok is True
    assert meta == {'name': '123', 'description': "['a', 'b']",
                    'disable-model-invocation': 'True'}
    assert all(isinstance(v, str) for v in meta.values())
    assert skills._quality(meta)[0] is False


def test_write_skill_collapses_newlines_so_an_injected_key_cannot_appear(tmp_path):
    """write_skill:143 joins each value with ' '.join(str.split()), so a newline inside a
    description cannot start a new frontmatter line, close the fence or add allowed-tools."""
    d = tmp_path / 'deck'

    skills.write_skill(str(d), {'name': 'deck',
                                'description': 'Use it\n---\nallowed-tools: Bash'}, 'body')

    text = open(skills.skill_md(str(d)), encoding='utf-8').read()
    meta, body = skills.parse_skill(str(d))
    assert 'allowed-tools' not in meta
    assert text.count('\n---\n') == 1
    assert body == 'body\n'


def test_write_skill_twice_with_the_same_input_writes_the_same_bytes(tmp_path):
    """Idempotence of write_skill:138-151: the second write replaces the file with
    identical content and does not nest a directory under the skill."""
    d = tmp_path / 'deck'
    meta = {'name': 'deck', 'description': 'Build decks for the team when asked to present'}

    skills.write_skill(str(d), meta, 'body')
    first = open(skills.skill_md(str(d)), 'rb').read()
    assert skills.write_skill(str(d), meta, 'body') is True

    assert open(skills.skill_md(str(d)), 'rb').read() == first
    assert os.listdir(str(d)) == ['SKILL.md']


def test_skill_md_that_is_a_directory_makes_write_skill_false_and_keeps_it(tmp_path):
    """write_skill:147 opens SKILL.md for writing; a directory at that path raises inside
    the try and the function returns False. The directory and its contents survive."""
    d = tmp_path / 'deck'
    (d / 'SKILL.md').mkdir(parents=True)
    (d / 'SKILL.md' / 'keep.txt').write_text('mine', encoding='utf-8')

    assert skills.write_skill(str(d), {'name': 'deck'}, 'body') is False

    assert (d / 'SKILL.md' / 'keep.txt').read_text(encoding='utf-8') == 'mine'


# ── names ────────────────────────────────────────────────────

@pytest.mark.parametrize('name', [
    '..', '../../etc', '..\\..\\win', '/etc/passwd', 'C:\\Windows\\x', 'a/b\\c',
    '.', '-', '', '  ', 'Mixed Case!', 'x' * 300,
])
def test_slug_output_is_always_one_plain_path_component(name):
    """_slug:178 keeps only [a-z0-9-] and strips dashes at the ends, so no separator,
    dot or drive letter can reach os.path.join in write_skill_raw or the TUI paths."""
    slug = skills._slug(name)

    assert re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug)


@pytest.mark.parametrize('name', ['../../evil', '/abs/evil', 'C:\\evil', '..', 'CON', 'nul', 'com1'])
def test_write_skill_raw_hostile_names_never_leave_the_root(tmp_path, name):
    """write_skill_raw:806 joins the slug onto dest_root. Whatever the name, the result is
    '' or a direct child of the root, and the sibling directory is untouched. Reserved
    device names are allowed to fail on Windows and to succeed elsewhere; both are fine."""
    root = tmp_path / 'skills'
    outside = tmp_path / 'outside'
    root.mkdir()
    outside.mkdir()

    got = skills.write_skill_raw(str(root), name, SKILL_TEXT)

    assert got == '' or os.path.dirname(got) == str(root)
    assert os.listdir(str(outside)) == []


def test_install_skill_takes_the_directory_name_not_a_hostile_frontmatter_name(tmp_path):
    """install_skill:403 names the copy after the source directory's basename. A frontmatter
    name of '../../escape' is display text only and must not move the destination."""
    src = _skill(tmp_path / 'src', 'deck', '---\nname: ../../escape\n---\n\nbody\n')
    root = tmp_path / 'skills'

    dest = skills.install_skill(str(src), str(root))

    assert dest == str(root / 'deck')
    assert not (tmp_path / 'escape').exists()
    assert not (tmp_path / 'src' / 'escape').exists()


# ── install / copy / remove containment ──────────────────────

def test_install_over_a_symlinked_dest_refuses_and_leaves_the_link_target_alone(tmp_path):
    """install_skill:412-413 would rmtree the existing dest. rmtree refuses a symlink
    (OSError), the except at 416 returns '', and the directory the link points at survives."""
    outside = tmp_path / 'outside'
    _write(outside / 'keep.txt', 'mine')
    root = tmp_path / 'skills'
    root.mkdir()
    _link(outside, root / 'deck', is_dir=True)
    src = _skill(tmp_path / 'src', 'deck')

    got = skills.install_skill(str(src), str(root))

    assert got == ''
    assert (outside / 'keep.txt').read_text(encoding='utf-8') == 'mine'


def test_delete_skill_does_not_follow_a_symlink_into_another_directory(tmp_path):
    """delete_skill:422 calls rmtree on a symlink, which raises, so the except at 423-424
    returns False and the linked directory is intact."""
    outside = tmp_path / 'outside'
    _write(outside / 'keep.txt', 'mine')
    link = tmp_path / 'skills' / 'deck'
    (tmp_path / 'skills').mkdir()
    _link(outside, link, is_dir=True)

    assert skills.delete_skill(str(link)) is False

    assert (outside / 'keep.txt').read_text(encoding='utf-8') == 'mine'


def test_delete_personal_skips_a_symlinked_skill_and_keeps_its_target(tmp_path, monkeypatch):
    """delete_personal:559-563 sees isdir() True through the link and calls delete_skill,
    which refuses the link (422), so nothing is reported gone and the target survives."""
    outside = tmp_path / 'outside'
    _write(outside / 'keep.txt', 'mine')
    root = tmp_path / 'skills'
    root.mkdir()
    _link(outside, root / 'deck', is_dir=True)
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(root))])

    assert skills.delete_personal(str(root / 'deck')) == []

    assert (outside / 'keep.txt').read_text(encoding='utf-8') == 'mine'


def test_install_copies_a_symlinked_file_as_content_and_leaves_no_live_link(tmp_path):
    """install_skill:414 copytree runs with symlinks=False, so a link inside the source is
    copied as the file it points at. The installed skill has no link back out, and the
    outside file is not modified by the copy."""
    outside = tmp_path / 'outside.md'
    outside.write_text('original', encoding='utf-8')
    src = _skill(tmp_path / 'src', 'deck')
    _link(outside, src / 'ref.md', is_dir=False)
    root = tmp_path / 'skills'

    dest = skills.install_skill(str(src), str(root))

    assert dest
    assert not os.path.islink(os.path.join(dest, 'ref.md'))
    assert outside.read_text(encoding='utf-8') == 'original'


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: skills.py:557-562 delete_personal takes basename(normpath(path)); '
                          'for the relative path ".." that is "..", so os.path.join(root, "..") is '
                          'the parent of the skills root and rmtree removes it (reachable only from a '
                          'caller that passes an unresolved ".." path; gui_api guards it first)')
def test_delete_personal_with_a_dotdot_path_never_removes_the_parent_of_a_root(tmp_path, monkeypatch):
    """Containment: delete_personal must only ever remove a child of a skills root. With
    the relative skill dir '..' it removes the account home that holds the root."""
    home = tmp_path / 'home'
    root = home / 'skills'
    root.mkdir(parents=True)
    _write(home / 'keep.txt', 'mine')
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(root))])
    monkeypatch.chdir(str(elsewhere))

    skills.delete_personal('..')

    assert (home / 'keep.txt').exists()


# ── git install ──────────────────────────────────────────────

class _Done:
    def __init__(self, rc=0, stderr=''):
        self.returncode = rc
        self.stderr = stderr


@pytest.fixture
def git(monkeypatch, tmp_path):
    """Fake the clone (proc.run), the review gate and every install root. `bundle` is
    copied into the clone directory git would have written; `answer` is the gate's reply."""
    home = tmp_path / 'home'
    home.mkdir()
    personal = tmp_path / 'roots' / 'acct' / 'skills'
    env = SimpleNamespace(home=home, personal=personal, bundle=None, answer=True,
                          clones=[], plans=[], made=[], project=tmp_path / 'proj')
    env.project.mkdir()
    monkeypatch.setattr(_c, 'config_dir', str(home))
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(personal))])
    monkeypatch.setattr(harnesses, 'project_skill_roots',
                        lambda p: [os.path.join(p, '.claude', 'skills')])

    def fake_run(args, **kw):
        env.clones.append(args)
        if env.bundle is None:
            return _Done(128, 'fatal: repository not found\n')
        shutil.copytree(str(env.bundle), args[-1], dirs_exist_ok=True)
        return _Done()

    def fake_gate(root, plan, source=''):
        env.plans.append(plan)
        return env.answer

    import tempfile
    real_mkdtemp = tempfile.mkdtemp

    def recording_mkdtemp(*a, **k):
        d = real_mkdtemp(*a, **k)
        env.made.append(d)
        return d

    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate', fake_gate)
    monkeypatch.setattr(tempfile, 'mkdtemp', recording_mkdtemp)
    return env


def _bundle(root, agent_text=None):
    b = root / 'bundle'
    _skill(b / 'skills', 'deck')
    if agent_text is not None:
        _write(b / 'agents' / 'w.md', agent_text)
    return b


def test_a_ext_transport_url_is_refused_before_git_runs(git):
    """install_from_git:454-456 checks the URL before proc.run at 457, so an ext:: payload
    never reaches git."""
    ok, msg = skills.install_from_git('ext::sh -c touch${IFS}pwned', '')

    assert ok is False
    assert 'not a git remote URL' in msg
    assert git.clones == []


def test_a_missing_git_binary_reports_not_available_and_writes_nothing(git, monkeypatch):
    """install_from_git:458-460: proc.run returns None when git cannot run."""
    monkeypatch.setattr(proc, 'run', lambda args, **kw: None)

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert (ok, msg) == (False, 'git not available')
    assert not git.personal.exists()


def test_a_failed_clone_reports_stderr_and_writes_nothing(git):
    """install_from_git:461-462 returns the clone's stderr, and nothing is copied out of a
    checkout that never happened."""
    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert ok is False
    assert msg.startswith('git clone failed: fatal: repository not found')
    assert not git.personal.exists()
    assert not (git.home / 'agents').exists()


def test_a_repo_with_no_skills_or_agents_is_refused_and_writes_nothing(git, tmp_path):
    """install_from_git:495-496 returns before the review gate when the plan is empty."""
    git.bundle = tmp_path / 'empty'
    git.bundle.mkdir()

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert (ok, msg) == (False, 'No skills/ or agents/ folder found in that repo')
    assert git.plans == []
    assert not git.personal.exists()


def test_a_rejected_review_gate_writes_nothing_and_removes_the_clone(git, tmp_path):
    """install_from_git:498-499 and 524-525: a refusal leaves the skill roots and the agents
    directory untouched, and the temporary clone is removed."""
    git.bundle = _bundle(tmp_path / 'src', agent_text='---\nname: w\nmodel: sonnet\n---\n')
    git.answer = False

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert ok is False
    assert 'Cancelled' in msg
    assert [p[1] for p in git.plans[0] if p[2] == 'agent'] == [str(git.home / 'agents' / 'w.md')]
    assert not git.personal.exists()
    assert not (git.home / 'agents').exists()
    assert git.made and not os.path.exists(git.made[0])


def test_an_approved_bundle_installs_the_skill_into_the_project_and_the_agent_with_exec_model(git, tmp_path):
    """install_from_git:501-523 with a project path puts skills in the project root and
    agents in the config agents dir. The agent's pinned model is replaced by exec_model."""
    git.bundle = _bundle(tmp_path / 'src', agent_text='---\nname: w\nmodel: sonnet\n---\n\nbody\n')

    ok, msg = skills.install_from_git('https://example.com/o/r', str(git.project), 'haiku')

    assert (ok, msg) == (True, 'Installed 1 skill(s), 1 agent(s)')
    assert (git.project / '.claude' / 'skills' / 'deck' / 'SKILL.md').is_file()
    assert not git.personal.exists()
    agent = (git.home / 'agents' / 'w.md').read_text(encoding='utf-8')
    assert 'model: haiku' in agent
    assert 'model: sonnet' not in agent


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='defect: skills.py:516 re.sub(r"(?m)^model:\\s*\\S+") lets \\s* cross the newline '
                          'after an empty "model:", so the next key is eaten and the agent loses its tools line')
def test_exec_model_rewrite_leaves_the_key_after_an_empty_model_line_alone(git, tmp_path):
    """install_from_git:516 uses r'(?m)^model:\\s*\\S+'. With an empty 'model:' value the \\s*
    crosses the newline and \\S+ eats the next key ('tools:'), so the rewritten agent loses
    its tools line. The model line should be the only thing that changes."""
    git.bundle = _bundle(tmp_path / 'src', agent_text='---\nname: w\nmodel:\ntools: Read\n---\n\nbody\n')

    skills.install_from_git('https://example.com/o/r', '', 'haiku')

    agent = (git.home / 'agents' / 'w.md').read_text(encoding='utf-8')
    assert 'tools: Read' in agent


def test_clone_directory_is_removed_after_a_successful_install(git, tmp_path):
    """install_from_git:524-525 removes the temporary clone in its finally, on success too."""
    git.bundle = _bundle(tmp_path / 'src')

    ok, _msg = skills.install_from_git('https://example.com/o/r', '')

    assert ok is True
    assert git.made and not os.path.exists(git.made[0])


@pytest.mark.xfail(strict=True, raises=OSError,
               reason='defect: skills.py:517 open(..., "w") for an agent has no except, so a '
                      'directory at the agent file path (PermissionError on Windows, IsADirectoryError '
                      'on POSIX) raises out of install_from_git, though its contract at 443-444 says it never raises')
def test_an_agent_path_occupied_by_a_directory_reports_instead_of_raising(git, tmp_path):
    """Directory vs file at the target path: the skill installs first, then the agent write
    at 517 raises IsADirectoryError. The caller expects a (ok, message) pair."""
    git.bundle = _bundle(tmp_path / 'src', agent_text='---\nname: w\n---\n')
    (git.home / 'agents' / 'w.md').mkdir(parents=True)

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert isinstance(ok, bool)
    assert isinstance(msg, str)


@pytest.mark.xfail(strict=True, raises=OSError,
               reason='defect: skills.py:511 os.makedirs(agents_dest) has no except, so a regular '
                      'file named agents in the config dir raises FileExistsError out of '
                      'install_from_git, though its contract at 443-444 says it never raises')
def test_an_agents_dir_occupied_by_a_regular_file_reports_instead_of_raising(git, tmp_path):
    """Directory vs file at the agents directory: makedirs at 511 raises FileExistsError."""
    git.bundle = _bundle(tmp_path / 'src', agent_text='---\nname: w\n---\n')
    (git.home / 'agents').write_text('not a directory', encoding='utf-8')

    ok, msg = skills.install_from_git('https://example.com/o/r', '')

    assert isinstance(ok, bool)
    assert isinstance(msg, str)


# ── migrate_library ──────────────────────────────────────────

@pytest.fixture
def legacy(monkeypatch, tmp_path):
    src = tmp_path / 'legacy'
    _skill(src, 'deck')
    acct1 = tmp_path / 'acct1'
    acct2 = tmp_path / 'acct2'
    acct1.mkdir()
    acct2.mkdir()
    saved = []
    monkeypatch.setattr(_c, 'skills_library_dir', str(src))
    monkeypatch.setattr(_c, 'all_config_dirs',
                        lambda: [('one', str(acct1)), ('two', str(acct2))])
    monkeypatch.setattr(_c, 'save_settings', lambda s: saved.append(dict(s)))
    return SimpleNamespace(src=src, acct1=acct1, acct2=acct2, saved=saved)


def test_migrate_library_second_run_is_a_noop_and_never_touches_the_source(legacy):
    """migrate_library:370 returns [] once skills_migrated is set (saved at 385-386); the
    legacy source is not deleted (docstring, and no rmtree in 356-387)."""
    settings = {}

    first = skills.migrate_library(settings)
    second = skills.migrate_library(settings)

    assert sorted(first) == [(str(legacy.acct1), 'deck'), (str(legacy.acct2), 'deck')]
    assert second == []
    assert (legacy.src / 'deck' / 'SKILL.md').is_file()
    assert legacy.saved and legacy.saved[-1]['skills_migrated'] is True


def test_migrate_library_rerun_without_the_flag_keeps_the_users_edited_copy(legacy):
    """migrate_library:377-378 skips a destination that already exists, so a re-run after the
    flag is lost cannot overwrite a copy the user edited."""
    skills.migrate_library({})
    edited = legacy.acct1 / 'skills' / 'deck' / 'SKILL.md'
    edited.write_text('user edit', encoding='utf-8')

    again = skills.migrate_library({})

    assert again == []
    assert edited.read_text(encoding='utf-8') == 'user edit'


def test_migrate_library_leaves_a_regular_file_at_the_destination_alone(legacy):
    """migrate_library:377 isdir() is False for a file, so copytree is attempted at 381, raises
    FileExistsError, and the except at 383-384 skips that account. The file is untouched and the
    other account still gets its copy."""
    blocker = legacy.acct1 / 'skills' / 'deck'
    blocker.parent.mkdir(parents=True)
    blocker.write_text('a file, not a skill', encoding='utf-8')

    got = skills.migrate_library({})

    assert got == [(str(legacy.acct2), 'deck')]
    assert blocker.read_text(encoding='utf-8') == 'a file, not a skill'


# ── install_personal, write_skill_raw and symlink dest ───────

def test_install_personal_twice_gives_the_same_tree_and_no_nested_copy(tmp_path, monkeypatch):
    """Idempotence of install_skill:411-414 through install_personal:542-546: the second run
    replaces the copy in place and reports the same destinations."""
    root = tmp_path / 'skills'
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(root))])
    src = _skill(tmp_path / 'src', 'deck')

    first = skills.install_personal(str(src))
    before = _snapshot(root)
    second = skills.install_personal(str(src))

    assert first == second == [('acct', str(root / 'deck'))]
    assert _snapshot(root) == before
    assert not (root / 'deck' / 'deck').exists()


def test_write_skill_raw_refuses_a_regular_file_at_the_skill_dir_and_keeps_it(tmp_path):
    """write_skill_raw:808 makedirs raises FileExistsError for a file at the slug path; the
    except at 812 returns '' and the file is not replaced."""
    root = tmp_path / 'skills'
    root.mkdir()
    (root / 'deck').write_text('not mine to replace', encoding='utf-8')

    assert skills.write_skill_raw(str(root), 'deck', SKILL_TEXT) == ''

    assert (root / 'deck').read_text(encoding='utf-8') == 'not mine to replace'


def test_write_skill_raw_refuses_a_directory_at_skill_md_and_keeps_it(tmp_path):
    """write_skill_raw:809 opens SKILL.md for writing; a directory there raises inside the try
    and returns ''. The directory and its contents survive."""
    root = tmp_path / 'skills'
    (root / 'deck' / 'SKILL.md').mkdir(parents=True)
    (root / 'deck' / 'SKILL.md' / 'keep.txt').write_text('mine', encoding='utf-8')

    assert skills.write_skill_raw(str(root), 'deck', SKILL_TEXT) == ''

    assert (root / 'deck' / 'SKILL.md' / 'keep.txt').read_text(encoding='utf-8') == 'mine'
