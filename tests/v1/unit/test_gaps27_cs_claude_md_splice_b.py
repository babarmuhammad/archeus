"""T-2159 (probe card r47, phase P20): claude_sessions/claude_md.py splice edges.

Earlier suites already pin: stray and duplicate markers, reversed markers, nested
starts, fenced and inline markers, unclosed fences, CRLF and CR-only bytes, BOM,
trailing spaces, lower-case markers, memory digest secrets, README marker and control
characters, commit subjects shaped like markers, locked and undecodable files, failed
backups, and the atomic write that dies midway. This file probes what they leave out.

Status key: DEFECT = strict xfail (the assert is the defect); pass = correct edge, pinned.

Defects (strict xfail):
  D1  claude_md.py:492-493  origin URL written raw; userinfo password reaches CLAUDE.md
  D2  claude_md.py:503-504  README excerpt written raw; sk-ant- key reaches CLAUDE.md
  D3  claude_md.py:419-420  session preview written raw; key-shaped text reaches CLAUDE.md
  D4  claude_md.py:419-420  .name with a line break forges a SESSIONS:END line
  D5  claude_md.py:494-497  commit subject ESC/BEL written raw into the file
  D6  claude_md.py:114-121  CRLF file gets LF lines from a generated section (mixed endings)
  D7  claude_md.py:117,121  section written unchecked: an embedded END line grows the file
  D8  claude_md.py:131      symlinked CLAUDE.md replaced by a regular file (link lost)
  D9  claude_md.py:61,65    marker in a 4-space indented code example is taken as a block

Pins (plain pass):
  P1  claude_md.py:715-731  write_claude_md: .bak written, CLAUDE.md write refused -> False, both old
  P2  claude_md.py:458-530  nested repo labelled relative, project path never written
  P3  claude_md.py:91-131   upsert_block(filename='AGENTS.md') never creates CLAUDE.md
  P4  claude_md.py:685-713  echoed START in model output drops one paragraph, rest kept

Not probed here, with reason: read-only CLAUDE.md (os.replace succeeds on POSIX and fails
on Windows, so one assert cannot hold on all three); the locked-file and failed-replace
cases are pinned by tests/v1/unit/test_gaps27_cs_claude_md_a.py:233-259.

No subprocess, no network. Every root is under tmp_path with HOME, USERPROFILE and
CLAUDE_CONFIG_DIR pointed there. Git, the session scan, the settings and the diff/manifest
hooks are faked. Fake secrets are assembled from fragments so no literal signature is on disk.
"""

import os

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as cfg
from claude_sessions import diffview, harnesses, sessions, workspace
from claude_sessions.config import (_AUTOGEN_START as AS, _AUTOGEN_END as AE,
                                    _SESSIONS_START as SS, _SESSIONS_END as SE,
                                    _MEMORY_START as MS, _MEMORY_END as ME)

SECRET_PW = 'hunt' + 'er22'
FAKE_KEY = 'sk-' + 'ant-' + 'x' * 20


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('USERPROFILE', str(home))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(home / '.claude'))
    monkeypatch.setattr(cfg, 'load_settings', lambda: {})
    monkeypatch.setattr(cm, 'read_extra_paths', lambda proj_folder: [])
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [root])
    monkeypatch.setattr(cm, 'open_in_editor', lambda path: None)
    monkeypatch.setattr(cm, '_git', lambda args, repo: '')
    monkeypatch.setattr(harnesses, 'instructions_files', lambda: ['CLAUDE.md'])
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)


def _proj(tmp_path):
    return str(tmp_path)


def _md(proj):
    return os.path.join(proj, 'CLAUDE.md')


def _put(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


def _get(path):
    with open(path, encoding='utf-8', newline='') as f:
        return f.read()


def _count_lines(text, marker):
    return sum(1 for ln in text.split('\n') if ln.strip() == marker)


def _session_folder(tmp_path, monkeypatch, name_bytes=None, preview='hi'):
    folder = tmp_path / 'sessions'
    folder.mkdir()
    (folder / 'abcdef12.jsonl').write_text('', encoding='utf-8')
    if name_bytes is not None:
        (folder / 'abcdef12.name').write_bytes(name_bytes)
    monkeypatch.setattr(sessions, 'project_session_folders', lambda proj: [str(folder)])
    monkeypatch.setattr(sessions, 'get_session_stats',
                        lambda p: {'preview': preview, 'count': 1, 'headless': False})
    return str(folder)


# ── D1: origin URL credentials ────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:492-493 origin URL written raw; '
                   'a userinfo password reaches CLAUDE.md (house redactor not applied)')
def test_origin_url_password_is_not_written_to_claude_md(tmp_path, monkeypatch):
    origin = 'https://ci-bot:' + SECRET_PW + '@git.example.invalid/acme/app.git'
    monkeypatch.setattr(cm, '_git',
                        lambda args, repo: origin if args[:2] == ['remote', 'get-url'] else '')
    proj = _proj(tmp_path)
    assert cm.scaffold_claude_md(proj)
    assert SECRET_PW not in _get(_md(proj))


# ── D2: README excerpt secret ─────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:503-504 README excerpt written raw; '
                   'an sk-ant- key in the README reaches CLAUDE.md')
def test_readme_excerpt_key_is_masked_before_it_is_written(tmp_path):
    _put(os.path.join(str(tmp_path), 'README.md'),
         '# alpha\n\nset ANTHROPIC for the demo: ' + FAKE_KEY + '\n')
    proj = _proj(tmp_path)
    assert cm.scaffold_claude_md(proj)
    assert FAKE_KEY not in _get(_md(proj))


# ── D3: session preview secret ────────────────────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:420 session preview written raw into '
                   'Session topics; a key-shaped prompt reaches CLAUDE.md')
def test_session_preview_key_is_masked_before_it_is_written(tmp_path, monkeypatch):
    folder = _session_folder(tmp_path, monkeypatch,
                             preview='deploy with key ' + FAKE_KEY)
    proj = _proj(tmp_path)
    assert cm.scaffold_claude_md(proj, folder)
    assert FAKE_KEY not in _get(_md(proj))


# ── D4: session name with a line break forges a block end ─────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:419-420 session key from the .name file '
                   'is not single-line; a line break forges a SESSIONS:END line')
def test_session_name_with_a_line_break_cannot_forge_a_sessions_end(tmp_path, monkeypatch):
    folder = _session_folder(tmp_path, monkeypatch,
                             name_bytes=('alpha\n' + SE + '\nbeta').encode('utf-8'))
    proj = _proj(tmp_path)
    assert cm.scaffold_claude_md(proj, folder)
    assert _count_lines(_get(_md(proj)), SE) == 1


# ── D5: control characters in a commit subject ────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:494-497 commit log written raw; '
                   'ESC and BEL from a commit subject reach the file')
def test_control_characters_in_a_commit_subject_are_not_written(tmp_path, monkeypatch):
    esc, bel = chr(0x1b), chr(0x07)
    log = 'abc1234 fix ' + esc + '[31mred' + bel + '\n'
    monkeypatch.setattr(cm, '_git', lambda args, repo: log if args[0] == 'log' else '')
    proj = _proj(tmp_path)
    assert cm.scaffold_claude_md(proj)
    text = _get(_md(proj))
    assert esc not in text and bel not in text


# ── D6: CRLF file gets a mixed-ending block ───────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:114-121 upsert_block splices an LF '
                   'section into a CRLF file; the file ends up with mixed line endings')
def test_a_crlf_file_gets_a_crlf_block_not_a_mixed_one(tmp_path):
    proj = _proj(tmp_path)
    with open(_md(proj), 'wb') as f:
        f.write(b'# P\r\n\r\nUSER\r\n')
    assert cm.upsert_block(proj, MS, ME, f"{MS}\nmemo\n{ME}\n")[0]
    out = _get(_md(proj))
    assert out.count('\n') == out.count('\r\n')


# ── D7: an embedded END line grows the file on every refresh ──────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:117,121 upsert_block writes the section '
                   'unchecked; an END line inside it makes each refresh append text')
def test_a_section_carrying_an_end_line_is_a_fixed_point(tmp_path):
    proj = _proj(tmp_path)
    section = f"{MS}\nline one\n{ME}\nline two\n{ME}\n"
    assert cm.upsert_block(proj, MS, ME, section)[0]
    first = _get(_md(proj))
    assert cm.upsert_block(proj, MS, ME, section)[0]
    assert _get(_md(proj)) == first


# ── D8: a symlinked CLAUDE.md loses its link ──────────────────────────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:131 write_atomic os.replace over a '
                   'symlinked CLAUDE.md replaces the link with a regular file')
def test_a_symlinked_claude_md_keeps_its_link(tmp_path):
    proj = tmp_path / 'proj'
    proj.mkdir()
    target = tmp_path / 'shared-rules.md'
    target.write_text('# shared\n', encoding='utf-8')
    try:
        os.symlink(str(target), _md(str(proj)))
    except (OSError, NotImplementedError):
        pytest.skip('creating a symlink needs a privilege this host does not grant')
    assert cm.upsert_block(str(proj), MS, ME, f"{MS}\nmemo\n{ME}\n")[0]
    assert os.path.islink(_md(str(proj)))


# ── D9: a marker in an indented code example is taken as a block ──────────────

@pytest.mark.xfail(strict=True, reason='claude_md.py:61,65 _markers strips indentation, so a '
                   '4-space indented example of a marker pair is replaced as a real block')
def test_a_marker_pair_in_an_indented_example_is_prose(tmp_path):
    example = '    ' + MS + '\n    ## example\n    ' + ME + '\n'
    proj = _proj(tmp_path)
    _put(_md(proj), '# P\n\nExample of the block:\n\n' + example + '\nTAIL\n')
    assert cm.upsert_block(proj, MS, ME, f"{MS}\nreal\n{ME}\n")[0]
    assert '    ## example' in _get(_md(proj))


# ── P1: a failed CLAUDE.md write after the backup ─────────────────────────────

def test_a_failed_claude_md_write_after_the_backup_keeps_both_old_copies(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    old = '# P\n\nold prose\n'
    _put(_md(proj), old)
    real = cfg.write_atomic

    def refuse_claude_md(path, text, mode=None):
        if os.path.abspath(path) == os.path.abspath(_md(proj)):
            return False
        return real(path, text, mode=mode)

    monkeypatch.setattr(cfg, 'write_atomic', refuse_claude_md)
    assert cm.write_claude_md(_md(proj), old, '# P\n\nnew\n', proj, None, 'prose') is False
    assert _get(_md(proj)) == old
    assert _get(_md(proj) + '.bak') == old


# ── P2: nested repo label is relative, project path never written ─────────────

def test_a_nested_repo_is_labelled_relatively_and_the_project_path_is_not_written(tmp_path,
                                                                                  monkeypatch):
    sub = tmp_path / 'sub'
    sub.mkdir()
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [str(sub)])
    text = cm._build_autogen_block(_proj(tmp_path), None, commits=3)
    assert '## Repo: sub' in text
    assert str(tmp_path) not in text


# ── P3: AGENTS.md writes never create CLAUDE.md ───────────────────────────────

def test_an_agents_md_write_leaves_claude_md_alone(tmp_path):
    proj = _proj(tmp_path)
    assert cm.upsert_block(proj, MS, ME, f"{MS}\nrouting\n{ME}\n", filename='AGENTS.md')[0]
    assert os.path.exists(os.path.join(proj, 'AGENTS.md'))
    assert not os.path.exists(_md(proj))


# ── P4: an echoed START in model output costs one paragraph, not the file ─────

def test_an_echoed_start_in_model_output_drops_one_paragraph_not_the_rest(tmp_path):
    proj = _proj(tmp_path)
    existing = '# P\n\n' + MS + '\nmemo\n' + ME + '\n'
    manual = '# P\n\nTOP PROSE\n\n' + MS + '\necho of the digest\n\nKEEP PROSE\n'
    final = cm.assemble_with_manual(manual, existing, proj, None)
    assert 'TOP PROSE' in final and 'KEEP PROSE' in final
    assert final.count(MS) == 1 and cm.well_formed(final, MS, ME)
    assert cm.well_formed(final, AS, AE) and cm.well_formed(final, SS, SE)
