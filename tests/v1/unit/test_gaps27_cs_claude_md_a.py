"""T-1854 (Haiku probe, self-carded): claude_sessions/claude_md.py branches not pinned
by the claude_md suites already in tests/ (test_gaps3_claude_sessions_claude_md_a/b,
test_gaps10_claude_md_a/b, test_gaps23_claude_md_a, test_gaps25_claude_md_a,
test_claude_md_bytes.py).

Source leaned on: claude_md.py 46-68 (_markers, fence and held markers), 71-88
(block_span, well_formed), 91-133 (upsert_block), 136-163 (write_memory_block, digest
written verbatim at 151-155), 437-496 (_build_autogen_block, commit lines 473-475,
README quoting 481), 499-536 (replace_machine_blocks, _swap_block), 690-711
(write_claude_md, .bak first at 699), 714-734 (set_manual_prose), 347-434
(_build_sessions_block); config.py 778-840 (write_atomic and its replace budget).

Strict xfails are source defects; each was checked against the source path, the
fake seam and tests/ before it was kept. Every repo and CLAUDE.md lives under
tmp_path. Git, the harness list, settings, session folders and the editor are faked;
no process, socket or real home is touched.
"""

import builtins
import contextlib
import os

import pytest

from claude_sessions import claude_md as cm
from claude_sessions import config as cfg
from claude_sessions import diffview, harnesses, sessions, workspace
from claude_sessions.config import (_AUTOGEN_START as AS, _AUTOGEN_END as AE,
                                    _SESSIONS_START as SS, _SESSIONS_END as SE,
                                    _MEMORY_START as MS, _MEMORY_END as ME,
                                    _AGENTS_START as AGS, _AGENTS_END as AGE,
                                    _LOOP_START as LS, _LOOP_END as LE)

ALL_MARKERS = (AS, AE, SS, SE, MS, ME, AGS, AGE, LS, LE)

README_OPEN_FENCE = '# alpha\n\nIntro line\n\n```python\n' + 'x = 1\n' * 10


def _fake_git(args, repo):
    return ''


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    monkeypatch.setattr(cfg, 'load_settings', lambda: {})
    monkeypatch.setattr(cm, 'read_extra_paths', lambda proj_folder: [])
    monkeypatch.setattr(cm, 'find_git_repos', lambda root, max_depth=2: [root])
    monkeypatch.setattr(cm, 'open_in_editor', lambda path: None)
    monkeypatch.setattr(cm, '_git', _fake_git)
    monkeypatch.setattr(harnesses, 'instructions_files', lambda: ['CLAUDE.md'])
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: None)
    monkeypatch.setattr(workspace, 'update_manifest', lambda *a, **k: None)


def _proj(tmp_path, readme=None):
    if readme is not None:
        with open(os.path.join(str(tmp_path), 'README.md'), 'w', encoding='utf-8', newline='') as f:
            f.write(readme)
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


def _set_git_log(monkeypatch, log):
    def fake(args, repo):
        return log if args[0] == 'log' else ''
    monkeypatch.setattr(cm, '_git', fake)


@contextlib.contextmanager
def _reads_denied(name):
    real_open = builtins.open

    def denied(path, mode='r', *a, **k):
        if os.path.basename(str(path)) == name and 'r' in mode and '+' not in mode:
            raise OSError(13, 'denied')
        return real_open(path, mode, *a, **k)

    builtins.open = denied
    try:
        yield
    finally:
        builtins.open = real_open


# ── 1. a fence opened inside the AUTOGEN README excerpt ───────────────────────

@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_md.py:63-64 _markers drops the markers it held inside a fence when '
    'that fence closes. A README excerpt that opens a fence and stops (claude_md.py:476-484, '
    'islice 15) hides the AUTOGEN END; a fence the user writes after the block closes it, '
    'so _swap_block (:521-536) finds no END and appends a second AUTOGEN block'))
def test_readme_fence_inside_autogen_cannot_hide_its_own_end(tmp_path):
    proj = _proj(tmp_path, readme=README_OPEN_FENCE)
    assert cm.scaffold_claude_md(proj)
    path = _md(proj)
    seeded = _get(path)
    assert cm.well_formed(seeded, AS, AE), 'precondition: the first refresh writes a well-formed block'

    _put(path, seeded + '\nmy notes\n\n```bash\nmake test\n```\n')
    assert cm.scaffold_claude_md(proj)
    out = _get(path)
    assert _count_lines(out, AS) == 1 and cm.well_formed(out, AS, AE)
    assert 'my notes' in out


# ── 2. a digest line equal to a MEMORY marker (model output, not quoted) ──────

@pytest.mark.xfail(strict=True, raises=AssertionError, reason=(
    'defect: claude_md.py:151-155 write_memory_block puts the model digest into the block '
    'without checking it for marker lines. A digest line equal to a MEMORY START or END '
    'splits the block, and the rest of the digest stays as prose outside it (contrast '
    '_build_autogen_block :481, which quotes its marker lines)'))
@pytest.mark.parametrize('marker', [ME, MS], ids=['end', 'start'])
def test_digest_line_equal_to_a_memory_marker_cannot_split_the_block(tmp_path, marker):
    proj = _proj(tmp_path)
    _put(_md(proj), '# alpha\n\nUSER PROSE\n')
    ok, _old, _new = cm.write_memory_block(proj, 'first line\n' + marker + '\nTAIL OF DIGEST\n')
    assert ok
    out = _get(_md(proj))
    assert _count_lines(out, MS) == 1 and _count_lines(out, ME) == 1
    assert cm.well_formed(out, MS, ME)


def test_memory_digest_secret_is_masked_before_it_reaches_the_file(tmp_path):
    proj = _proj(tmp_path)
    _put(_md(proj), '# alpha\n\nUSER PROSE\n')
    ok, _old, _new = cm.write_memory_block(proj, 'retries use sk-A1b2C3d4E5f6G7h8 for auth')
    assert ok
    out = _get(_md(proj))
    assert 'A1b2C3d4E5f6G7h8' not in out
    assert 'retries use' in out and 'USER PROSE' in out


# ── 3. git output and README text shaped like markers ─────────────────────────

def test_commit_subjects_shaped_like_markers_cannot_cut_the_block(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    _set_git_log(monkeypatch, 'abc1234 ' + AE + '\ndef5678 ```\nbee0000 ' + SS + '\n')
    _put(_md(proj), '# alpha\n\nTOP PROSE\n\n' + AS + '\nold\n' + AE + '\n\nBOTTOM PROSE\n')
    assert cm.scaffold_claude_md(proj)
    out = _get(_md(proj))
    assert cm.well_formed(out, AS, AE)
    assert _count_lines(out, AE) == 1
    assert 'TOP PROSE' in out and 'BOTTOM PROSE' in out
    assert 'abc1234 ' + AE in out


def test_readme_quotes_every_archeus_marker_and_the_file_stays_stable(tmp_path):
    readme = '# alpha\n' + '\n'.join(ALL_MARKERS) + '\n'
    proj = _proj(tmp_path, readme=readme)
    _put(_md(proj), '# alpha\n\nTOP PROSE\n')
    assert cm.scaffold_claude_md(proj)
    first = _get(_md(proj))
    assert _count_lines(first, AS) == 1 and _count_lines(first, AE) == 1
    assert cm.well_formed(first, AS, AE)
    assert all(('> ' + m) in first for m in ALL_MARKERS)
    assert cm.scaffold_claude_md(proj)
    assert _get(_md(proj)) == first


def test_control_characters_in_readme_do_not_disturb_the_block_or_the_prose(tmp_path):
    readme = '# alpha\n\x1b[31mred\x1b[0m \x07bell\x00nul\n' + 'line\n' * 3
    proj = _proj(tmp_path, readme=readme)
    _put(_md(proj), '# alpha\n\nTOP PROSE\n' + AS + '\nold\n' + AE + '\n\nBOTTOM PROSE\n')
    assert cm.scaffold_claude_md(proj)
    first = _get(_md(proj))
    assert cm.well_formed(first, AS, AE)
    assert first.startswith('# alpha\n\nTOP PROSE\n' + AS)
    assert first.endswith(AE + '\n\nBOTTOM PROSE\n')
    assert cm.scaffold_claude_md(proj)
    assert _get(_md(proj)) == first


def test_session_preview_with_markers_and_carriage_returns_stays_one_row(tmp_path, monkeypatch):
    folder = tmp_path / 'sessions'
    folder.mkdir()
    (folder / 'abcdef12.jsonl').write_text('', encoding='utf-8')
    monkeypatch.setattr(sessions, 'project_session_folders', lambda proj: [str(folder)])
    monkeypatch.setattr(sessions, 'get_session_stats',
                        lambda p: {'preview': 'hi\r' + SE + '\rmore', 'count': 2, 'headless': False})
    proj = str(tmp_path)
    _put(_md(proj), '# alpha\n\nTOP PROSE\n\nBOTTOM PROSE\n')

    def refresh():
        existing = _get(_md(proj))
        block = cm._build_sessions_block(str(folder), cm._parse_existing_sessions(existing), cap=10)
        new = f"{SS}\n{block}{SE}\n"
        return cm.replace_machine_blocks(existing, '', new)

    _put(_md(proj), refresh())
    first = _get(_md(proj))
    assert cm.well_formed(first, SS, SE)
    assert _count_lines(first, SE) == 1
    assert 'TOP PROSE' in first and 'BOTTOM PROSE' in first and 'more' in first
    _put(_md(proj), refresh())
    assert _get(_md(proj)) == first


# ── 4. very large files and repeated refreshes ────────────────────────────────

def test_refresh_of_a_large_file_keeps_every_prose_byte_and_is_stable(tmp_path):
    prose_top = ''.join(f'line {i} of user prose\n' for i in range(120000))
    prose_tail = '\nTAIL PROSE\n'
    proj = _proj(tmp_path)
    _put(_md(proj), prose_top + AS + '\nold body\n' + AE + '\n' + prose_tail)
    assert cm.scaffold_claude_md(proj)
    out = _get(_md(proj))
    assert out.startswith(prose_top) and out.endswith(prose_tail)
    assert cm.well_formed(out, AS, AE)
    assert cm.scaffold_claude_md(proj)
    assert _get(_md(proj)) == out


def test_scaffold_refresh_over_a_fresh_file_is_a_fixed_point_after_one_run(tmp_path):
    proj = _proj(tmp_path, readme='# alpha\n\nA README.\n')
    assert cm.scaffold_claude_md(proj)
    first = _get(_md(proj))
    assert cm.scaffold_claude_md(proj)
    second = _get(_md(proj))
    assert cm.scaffold_claude_md(proj)
    assert second == _get(_md(proj)) == first


# ── 5. unreadable or locked CLAUDE.md followed by a write ─────────────────────

def test_manual_save_over_an_unreadable_claude_md_writes_nothing(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    original = '# alpha\n\nkeep me\n'
    _put(_md(proj), original)
    with _reads_denied('CLAUDE.md'):
        ok, err = cm.set_manual_prose(proj, None, text='# alpha\n\nnew\n')
    assert ok is False and err
    assert _get(_md(proj)) == original
    assert not os.path.exists(_md(proj) + '.bak')


def test_a_refused_backup_stops_the_manual_save_before_claude_md_is_touched(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    original = '# alpha\n\nkeep me\n'
    _put(_md(proj), original)
    real_write = cfg.write_atomic
    monkeypatch.setattr(cfg, 'write_atomic',
                        lambda p, t, mode=None: False if p.endswith('.bak') else real_write(p, t, mode))
    recorded = []
    monkeypatch.setattr(diffview, 'record', lambda *a, **k: recorded.append(a))
    ok, err = cm.set_manual_prose(proj, None, text='# alpha\n\nnew prose here\n')
    assert ok is False and 'untouched' in err
    assert _get(_md(proj)) == original
    assert recorded == []


def test_a_locked_claude_md_keeps_its_bytes_and_leaves_no_temp_file(tmp_path, monkeypatch):
    proj = _proj(tmp_path)
    original = '# alpha\n\nkeep me\n'
    _put(_md(proj), original)
    monkeypatch.setattr(cfg, '_REPLACE_BUDGET', 0)
    real_replace = os.replace

    def locked(src, dst):
        if os.path.basename(str(dst)) == 'CLAUDE.md':
            raise PermissionError(32, 'sharing violation')
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', locked)
    ok, err = cm.set_manual_prose(proj, None, text='# alpha\n\nnew prose here\n')
    assert ok is False and 'untouched' in err
    assert _get(_md(proj)) == original
    assert not [f for f in os.listdir(proj) if f.endswith('.tmp')]
