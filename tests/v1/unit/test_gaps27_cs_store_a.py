"""T-1834: claude_sessions/store.py branches no earlier test pins (gaps27 cs-store A).

Probes, by source line:
- store.py:57-59    is_encoded(): the one validator for enc and sid; non-str input
- store.py:62-74    projects_root / project_folder(): the enc gate and the containment shape
- store.py:77-94    transcript_path() / _transcript_claude(): sid gate, containment
- store.py:97-120   _projects_claude / _has_project_claude: missing and non-directory roots
- store.py:123-158  temp_root / under_temp: normcase case folding, '..', lexical checks
- store.py:161-179  all_projects(): no homes
- store.py:182-187  session_file(): sid gate, one-component result
- store.py:26-41    workdir(): creates the missing project folder and its marker
- paths.py:13-17    encode_component(): the encoder whose output store trusts

Pinned already by tests/test_gaps6_claude_sessions_store_a.py and _b.py and
tests/test_gaps10_store_a.py: the enc and sid refusal lists, the workfile purity,
the workdir error path, the Codex dispatch, the direct '../../secret' sid, the
projects-root listing and decoder order, temp_root and under_temp basics.

Strict xfails are the three defects found here (see each reason).
"""

import os
import tempfile

import pytest

from claude_sessions import config as _c
from claude_sessions import harnesses as _harnesses
from claude_sessions import paths, store


ENCODER_INPUTS = [
    'D:\\Work\\app',
    '\\\\server\\share\\repo',
    'D:\\Work\\repo\\',
    '/home/u/a.b',
    'my project',
    'é-projet',
    '..',
    '../../etc',
    'C:',
    '~/x',
    'a' * 400,
]

TRAVERSAL_SIDS = [
    '..',
    '../x',
    '..\\x',
    'a/b',
    'a\\b',
    '/abs',
    'C:x',
    'C:\\x',
    '\\\\server\\share\\x',
    'a\x00b',
    'a\nb',
    '.hidden',
    'a.b',
    '\u2215x',
    '\uff11\uff12',
    '\u0661',
    'ß',
    '',
    None,
]

RESERVED_NAMES = ['CON', 'NUL', 'aux', 'COM1', 'LPT9']


def _refuse(*_a, **_k):
    raise AssertionError('filesystem touched')


def _claude_only(monkeypatch, tmp_path):
    monkeypatch.setattr(_harnesses, '_homes', lambda: [])
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path / 'default-account'))


@pytest.mark.parametrize('name', ENCODER_INPUTS)
def test_encoder_output_always_passes_is_encoded(name):
    """Lines store.py:57-59 and paths.py:13-17: the encoder's output is always an enc store accepts."""
    enc = paths.encode_component(name)
    assert enc
    assert store.is_encoded(enc)


@pytest.mark.parametrize('name', ENCODER_INPUTS)
def test_encoded_project_folder_is_a_direct_child_of_projects_root(tmp_path, name):
    """Lines store.py:62-74: an encoded name lands directly under <cfgdir>/projects, never deeper."""
    cfg = str(tmp_path / 'acct')
    enc = paths.encode_component(name)
    folder = store.project_folder(cfg, enc)
    assert os.path.dirname(folder) == store.projects_root(cfg)
    assert os.path.basename(folder) == enc


def test_dot_names_encode_to_dashes_not_parent_references(tmp_path):
    """paths.py:13-17 and store.py:72-74: '..' and '.' become '--' and '-', never a parent reference."""
    cfg = str(tmp_path / 'acct')
    assert paths.encode_component('..') == '--'
    assert paths.encode_component('.') == '-'
    for name in ('..', '.', '../..'):
        folder = store.project_folder(cfg, paths.encode_component(name))
        assert os.path.basename(folder) not in ('.', '..')
        assert os.path.dirname(folder) == store.projects_root(cfg)


def test_drive_and_unc_paths_encode_to_flat_names():
    """paths.py:13-17 feeding store.py:72: a drive and a UNC share each flatten to one name."""
    assert paths.encode_component('D:\\Work\\app') == 'D--Work-app'
    assert paths.encode_component('\\\\server\\share\\repo') == '--server-share-repo'


def test_trailing_separator_keeps_a_dash_and_stays_a_project(tmp_path):
    """paths.py:13-17 and store.py:72-74: a trailing separator is a trailing dash, a distinct project folder."""
    cfg = str(tmp_path / 'acct')
    enc = paths.encode_component('D:\\Work\\repo\\')
    assert enc == 'D--Work-repo-'
    folder = store.project_folder(cfg, enc)
    assert folder != store.project_folder(cfg, paths.encode_component('D:\\Work\\repo'))
    assert folder.endswith('-')


def test_empty_name_is_refused_and_never_maps_to_projects_root(tmp_path):
    """store.py:59 and 72-73: an empty name encodes to '' and is refused, not joined as the root itself."""
    cfg = str(tmp_path / 'acct')
    assert paths.encode_component('') == ''
    with pytest.raises(ValueError):
        store.project_folder(cfg, paths.encode_component(''))


def test_long_encoded_name_is_kept_whole(tmp_path):
    """store.py:59 and 72-74: a 400-character enc is accepted and joined without truncation."""
    cfg = str(tmp_path / 'acct')
    enc = paths.encode_component('x' * 400)
    assert len(enc) == 400
    assert os.path.basename(store.project_folder(cfg, enc)) == enc


@pytest.mark.parametrize('bad', ['a\x00b', 'a\nb', '\u2215x', '\uff11\uff12', '\u0661', 'ß', '.'])
def test_project_folder_refuses_control_and_non_ascii_names(tmp_path, bad):
    """store.py:59 and 72-73: the enc gate is ASCII alnum and hyphen only, not str.isalnum()."""
    with pytest.raises(ValueError):
        store.project_folder(str(tmp_path / 'acct'), bad)


@pytest.mark.parametrize('sid', TRAVERSAL_SIDS)
def test_crafted_session_id_is_refused_by_session_file(tmp_path, sid):
    """store.py:182-187: every traversal, device-relative, control or non-ASCII sid is refused before any path."""
    with pytest.raises(ValueError):
        store.session_file(str(tmp_path / 'acct'), 'C-work-a', sid)


@pytest.mark.parametrize('sid', TRAVERSAL_SIDS)
def test_crafted_session_id_is_refused_by_transcript_path(monkeypatch, tmp_path, sid):
    """store.py:77-94: the Claude transcript route refuses the same sids; a refused sid is never joined."""
    _claude_only(monkeypatch, tmp_path)
    folder = str(tmp_path / 'acct' / 'projects' / 'C-work-a')
    with pytest.raises(ValueError):
        store.transcript_path(folder, sid)


@pytest.mark.parametrize('sid', ['abc', '-', '0', 'A-b-9', 'x' * 200])
def test_valid_session_id_is_exactly_one_file_in_the_project_folder(tmp_path, sid):
    """store.py:182-187 and 91-94: an accepted sid yields <project folder>/<sid>.jsonl and nothing else."""
    cfg = str(tmp_path / 'acct')
    got = store.session_file(cfg, 'C-work-a', sid)
    assert os.path.dirname(got) == store.project_folder(cfg, 'C-work-a')
    assert os.path.basename(got) == sid + '.jsonl'


def test_transcript_claude_result_stays_under_folder_for_valid_sid(tmp_path):
    """store.py:91-94: the join is contained: normalised, the transcript sits inside its folder."""
    folder = os.path.abspath(str(tmp_path / 'acct' / 'projects' / 'C-work-a'))
    got = os.path.abspath(store._transcript_claude(folder, 'sess-1'))
    assert os.path.commonpath([got, folder]) == folder


@pytest.mark.parametrize('sid', [None, ''])
def test_missing_or_empty_session_id_is_refused(tmp_path, sid):
    """store.py:59 and 92-93: None and '' are both not ids; is_encoded returns False rather than raising."""
    assert store.is_encoded(sid) is False
    with pytest.raises(ValueError):
        store._transcript_claude(str(tmp_path), sid)


@pytest.mark.xfail(
    strict=True, raises=TypeError,
    reason='defect: store.py:59 is_encoded raises TypeError on a non-iterable non-str instead of answering False')
def test_is_encoded_answers_false_for_a_non_string_number():
    assert store.is_encoded(5) is False


@pytest.mark.xfail(
    strict=True, raises=AttributeError,
    reason='defect: store.py:59 is_encoded raises AttributeError on bytes (iterates ints) instead of answering False')
def test_is_encoded_answers_false_for_bytes():
    assert store.is_encoded(b'ab') is False


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: store.py:59 is_encoded accepts a list of single ASCII characters as an enc/sid')
def test_is_encoded_refuses_a_list_of_characters():
    assert store.is_encoded(['a', 'b']) is False


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: store.py:92-94 and 182-187 accept Windows device names as sids, so a sid of NUL or CON opens a device, not a transcript')
@pytest.mark.parametrize('name', RESERVED_NAMES)
def test_windows_device_name_is_not_accepted_as_session_id(tmp_path, name):
    got = store._transcript_claude(str(tmp_path / 'folder'), name)
    stem = os.path.basename(got).split('.', 1)[0].upper()
    assert stem not in {n.upper() for n in RESERVED_NAMES}


def test_under_temp_matches_mixed_case_where_the_filesystem_folds(monkeypatch, tmp_path):
    """store.py:146-158: both sides go through normcase, so case only decides a match where normcase folds it."""
    root = tmp_path / 'Scratch'
    monkeypatch.setattr(os.path, 'normcase', str.lower)
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(root))
    monkeypatch.setattr(_c, '_USERPROFILE', str(tmp_path / 'home'))
    assert store.under_temp(str(root).swapcase() + os.sep + 'proj') is True
    assert store.under_temp(str(root).swapcase()) is True


def test_user_profile_compare_is_case_insensitive_too(monkeypatch, tmp_path):
    """store.py:141: a temp dir that is the user profile in another case still disables the filter."""
    profile = tmp_path / 'Profile'
    monkeypatch.setattr(os.path, 'normcase', str.lower)
    monkeypatch.setattr(_c, '_USERPROFILE', str(profile))
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(profile).upper())
    assert store.temp_root() == ''


def test_under_temp_is_lexical_so_a_never_created_path_is_classified(monkeypatch, tmp_path):
    """store.py:146-158: classification needs no filesystem; a path that does not exist yet is still scratch."""
    root = tmp_path / 'scratch'
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(root))
    monkeypatch.setattr(_c, '_USERPROFILE', str(tmp_path / 'home'))
    monkeypatch.setattr(os.path, 'isdir', _refuse)
    monkeypatch.setattr(os, 'stat', _refuse)
    assert store.under_temp(str(root / 'never-created' / 'proj')) is True


def test_under_temp_resolves_dotdot_before_comparing(monkeypatch, tmp_path):
    """store.py:154-158: '..' is folded by abspath, so a path that climbs out of the temp root is not scratch."""
    root = tmp_path / 'scratch'
    monkeypatch.setattr(tempfile, 'gettempdir', lambda: str(root))
    monkeypatch.setattr(_c, '_USERPROFILE', str(tmp_path / 'home'))
    assert store.under_temp(str(root / '..' / 'work')) is False
    assert store.under_temp(str(root / 'a' / '..' / 'b')) is True


def test_has_project_claude_is_false_for_a_missing_project(tmp_path):
    """store.py:119-120: a project with no folder on disk is not a project."""
    assert store._has_project_claude(str(tmp_path / 'acct'), 'C-never-run') is False


def test_has_project_claude_is_false_when_the_name_is_a_file(tmp_path):
    """store.py:119-120: os.path.isdir decides it, so a regular file of that name is not a project."""
    root = store.projects_root(str(tmp_path / 'acct'))
    os.makedirs(root)
    with open(os.path.join(root, 'C-work-a'), 'w', encoding='utf-8', newline='') as f:
        f.write('stray\n')
    assert store._has_project_claude(str(tmp_path / 'acct'), 'C-work-a') is False


def test_projects_root_that_is_a_file_lists_nothing(tmp_path):
    """store.py:105-107: a projects path that is a regular file is treated as absent, not listed."""
    home = str(tmp_path / 'acct')
    os.makedirs(home)
    with open(store.projects_root(home), 'w', encoding='utf-8', newline='') as f:
        f.write('not a directory\n')
    assert store._projects_claude(home) == []


def test_empty_projects_root_lists_nothing_and_stats_nothing(monkeypatch, tmp_path):
    """store.py:105-116: an existing but empty projects directory yields [] without a decoder call."""
    home = str(tmp_path / 'acct')
    os.makedirs(store.projects_root(home))
    monkeypatch.setattr(paths, 'find_actual_path', _refuse)
    assert store._projects_claude(home) == []


def test_all_projects_with_no_homes_is_empty(monkeypatch):
    """store.py:172-179: no harness home at all gives an empty list, not an error."""
    monkeypatch.setattr(_harnesses, 'instances', lambda: [])
    assert store.all_projects() == []


def test_project_folder_and_session_file_create_nothing(tmp_path):
    """store.py:66-74 and 182-187: both are pure joins; a missing account is not created by a lookup."""
    cfg = str(tmp_path / 'never-logged-in')
    store.project_folder(cfg, 'C-work-a')
    store.session_file(cfg, 'C-work-a', 'abc')
    assert not os.path.exists(cfg)


def test_workdir_creates_a_missing_project_with_its_never_commit_marker(tmp_path):
    """store.py:26-41 and config.py:745-768: workdir makes the project folder, the marker, and nothing outside it."""
    proj = str(tmp_path / 'new-project')
    d = store.workdir(proj)
    assert d == os.path.join(proj, store.WORKDIR)
    with open(os.path.join(d, '.gitignore'), encoding='utf-8') as f:
        assert '*' in f.read().split()
    assert sorted(os.listdir(proj)) == [store.WORKDIR]
