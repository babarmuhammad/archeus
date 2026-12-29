r'''T-3474: `ingest.under_roots` collapses for a shallow root, so one project
with `root_paths == ["/"]` makes the meeting-import file guard decorative.

The source under test is the whole of ingest.py:43-49 (unchanged today):

    def under_roots(path, roots):
        """Is *path* one of *roots* or inside one? Links and '..' are resolved first."""
        if not isinstance(path, str):
            return False
        key = inspection.path_key(path)
        return any(key == k or key.startswith(k.rstrip(os.sep) + os.sep)
                   for k in map(inspection.path_key, roots))

`rstrip` deletes the root's own separator BEFORE it is re-added, so a root that
is nothing but a separator becomes the empty string, `'' + os.sep` is `'/'`, and
every absolute key starts with `'/'`: the guard answers True for anything. Such a
root is freely creatable — `core/application/world.py:83-88` checks only
`os.path.isabs` — and `api/routes.py:552-560` (`import_meeting`) takes
`b['path']` as a bare string, passes the stored roots to this one predicate, and
only then calls `ingest.read_notes`, whose content is stored as an artifact and
served back verbatim. On Windows the same arithmetic with `'C:\\'` contains the
whole drive.

Everything here is a string: nothing is opened, created, moved or read, and
`tmp_path` is used only to build plausible absolute names. `path_key` is
`os.path.normcase(os.path.realpath(os.path.abspath(path)))`, so links and `..`
are resolved before the comparison and an absent name is still a key.

RED pair before the fix: probe 1 `test_the_file_system_root_root_contains_nothing`
(`/etc/shadow` under `['/']` answers True today) and probe 2
`test_a_private_key_under_the_root_root_is_not_contained` (the same collapse one
step deeper, the actual file read). Every other probe is a control that is green
before AND after, so the fix cannot be a loosening: the deep root still contains
its own files and still refuses `/etc/passwd`, a `..` climb, a sibling whose name
merely starts with the root, a non-string path, and an empty roots list.
'''
import pytest

from archeus.core.knowledge import ingest


def _root(tmp_path):
    """A deep, legitimate project root — a NAME only, never created."""
    return str(tmp_path / 'proj')


def _notes(root):
    return root + '/notes/2026-05-04-team.md'


# --- controls: green before and after the fix -------------------------------

def test_a_file_under_a_deep_root_is_contained(tmp_path):
    """The guard's legitimate job (routes.py:558's happy path): a note inside
    the project root stays contained, so the fix is not a refusal-everything."""
    root = _root(tmp_path)
    assert ingest.under_roots(_notes(root), [root]) is True


def test_the_root_itself_is_contained(tmp_path):
    """`key == k`, the first arm of the comparison: the root as a path."""
    root = _root(tmp_path)
    assert ingest.under_roots(root, [root]) is True


def test_a_path_outside_a_deep_root_is_refused(tmp_path):
    """The control that makes the fix measurable as a tightening: with a deep
    root the guard already refuses a system file, and must keep refusing it."""
    assert ingest.under_roots('/etc/passwd', [_root(tmp_path)]) is False


def test_a_parent_traversal_out_of_the_root_is_refused(tmp_path):
    """`'..'` is resolved by `path_key` before the comparison, so the climb
    lands in `<tmp>/proj-confidential` and is not under `<tmp>/proj`."""
    root = _root(tmp_path)
    climbing = root + '/../proj-confidential/2026-05-04-team.md'
    assert ingest.under_roots(climbing, [root]) is False


def test_a_sibling_whose_name_only_starts_with_the_root_is_refused(tmp_path):
    """The separator in `k + os.sep` is what stops `proj` matching
    `proj-confidential`: a name-prefix match is not containment."""
    root = _root(tmp_path)
    sibling = str(tmp_path / 'proj-confidential' / 'x.md')
    assert ingest.under_roots(sibling, [root]) is False


@pytest.mark.parametrize('bad', [None, 7, b'/etc/shadow', ['x'], {'x': 1}])
def test_a_non_string_path_is_refused(bad):
    """ingest.py:45-46, kept by the fix: a non-string never reaches `path_key`."""
    assert ingest.under_roots(bad, ['/']) is False


def test_no_roots_contains_nothing(tmp_path):
    """A project with no roots may import nothing: no root ever matches."""
    assert ingest.under_roots(_notes(_root(tmp_path)), []) is False


# --- THE DEFECT PINS: red today, green only after the fix --------------------

def test_the_file_system_root_root_contains_nothing():
    """THE pin: a project stored with `root_paths == ['/']` (world.py:83-88
    checks only `os.path.isabs`) currently contains every absolute path, because
    `'/'.rstrip(os.sep)` is `''` and `'' + os.sep` is `'/'`. `/etc/shadow` is a
    literal string — no such file is opened here, and none needs to exist."""
    assert not ingest.under_roots('/etc/shadow', ['/'])


def test_a_private_key_under_the_root_root_is_not_contained():
    """The same collapse one step deeper, and the reason it is a file READ and
    not a curiosity: routes.py:552-560 passes `b['path']` (a bare `{'type':
    'string'}` in api/schemas.py) straight to `read_notes` behind this single
    predicate, and the content becomes an artifact served back verbatim. The
    string is synthetic and is never opened."""
    assert not ingest.under_roots('/home/renata/.ssh/id_ed25519', ['/'])


# --- paired controls for the fix: per-root refusal, not whole-call refusal ---

def test_a_deep_root_still_contains_its_own_file_alongside_a_root_root(tmp_path):
    """The refusal is PER ROOT, not 'refuse the whole call': a project that
    stored `['/']` plus a real root must still import the file under that real
    root — the fix `continue`s past the useless root and compares against the
    rest, it does not fail closed for the whole list."""
    root = _root(tmp_path)
    assert ingest.under_roots(_notes(root), ['/', root]) is True
