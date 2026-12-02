"""fyq426: rows 9272 F1 and 9194 F1 from the T-9098..9308 review (triage r56), one probe per row.

Each probe names its row. The Windows path rule is reached by patching os.name on the
review host; nothing here touches a real device or a second OS.
"""

import contextlib
import os

from archeus.core.execution import canonical as C
from archeus.core.policy import rules as R


@contextlib.contextmanager
def _nt():
    saved, os.name = os.name, 'nt'
    try:
        yield
    finally:
        os.name = saved


# 9272-1: NTFS drops trailing spaces from a segment, so "secrets /x" is "secrets/x"
def test_9272_1_nt_trailing_space_in_a_segment_is_stripped():
    with _nt():
        assert R._clean('secrets /x') == 'secrets/x'


# 9272-2: a DENY on secrets/** still covers the space-padded spelling on Windows
def test_9272_2_nt_space_padded_segment_is_inside_the_denied_base():
    with _nt():
        assert R.inside('secrets /x', 'secrets/**') is True


# 9272-3: a space-padded dot segment is still the parent: `.. /x` is `../x` on Windows
def test_9272_3_nt_dot_segment_with_trailing_space_is_the_parent():
    with _nt():
        assert R._clean('.. /x') == '../x'
        assert R._clean('secrets . /x') == 'secrets/x'
        assert R._clean('.. ./outside') == '../outside'
        assert R._clean('./a/ . /b') == 'a/./b'


def test_sentinel_present_is_true_when_the_retry_lstat_finds_it(monkeypatch, tmp_path):
    from archeus.infra import paths
    sentinel = tmp_path / 'stop'
    sentinel.write_text('x')
    monkeypatch.setattr(paths.os.path, 'lexists', lambda p: False)
    assert paths.sentinel_present(str(sentinel)) is True
    assert paths.sentinel_present(str(tmp_path / 'absent')) is False


# 9194-1: find -fprint writes a file, so it is not a read
def test_9194_1_find_fprint_is_not_a_read():
    actions, unclassified = C._find(['.', '-fprint', 'x'], ['find', '.', '-fprint', 'x'], {})
    assert unclassified is False
    assert all(a.action_class != 'read' for a in actions)


# 9194-1b: the file find writes to is one of the paths the action covers
def test_9194_1b_find_fprint_target_is_in_the_action_paths():
    actions, _ = C._find(['.', '-fprint', '../out/x'], ['find', '.', '-fprint', '../out/x'], {})
    assert C.workspace_path('../out/x', None) in actions[0].paths


# 9194-2: the other write primaries are classed the same way
def test_9194_2_find_fls_fprint0_fprintf_are_not_reads():
    for primary in ('-fls', '-fprint0', '-fprintf'):
        args = ['.', primary, 'x']
        actions, _ = C._find(args, ['find'] + args, {})
        assert all(a.action_class != 'read' for a in actions), primary
