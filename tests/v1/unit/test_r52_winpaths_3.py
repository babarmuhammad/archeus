"""R52 string-only path probes for archeus: canonical._glob_base and openable (the
glob target and the 'no OS can open it' refusal), and staging._inside (a source
must sit under the runtime it is copied from). Nothing is copied or executed; the
staging probe uses tmp_path names only.
"""

import os

import pytest

from archeus.core.execution import canonical as C
from archeus.node import staging


def test_a_rooted_glob_reads_where_its_prefix_points():
    assert C._glob_base('/work', '/etc/*') == os.path.join('/work', '/etc')


def test_a_glob_with_a_dot_dot_after_a_wildcard_targets_the_outermost_reach():
    got = C._glob_base('/work', 'src/*/../../secret')
    assert '..' not in got.split(os.sep)


def test_a_plain_relative_glob_stays_under_its_base():
    assert C._glob_base('/work', 'src/*.py') == '/work'


@pytest.mark.parametrize('path', ['a\x00b', 'x' * 256, 'dir/' + 'y' * 256])
def test_a_path_no_os_can_open_is_refused_before_resolution(path):
    with pytest.raises(ValueError):
        C.openable(path)


def test_a_sibling_directory_sharing_the_runtime_prefix_is_not_inside_it(tmp_path):
    run = tmp_path / 'run'
    sibling = tmp_path / 'run2' / 'x'
    with pytest.raises(staging.StageError):
        staging._inside(str(run), str(sibling))


def test_a_source_under_the_runtime_is_inside_it(tmp_path):
    run = tmp_path / 'run'
    staging._inside(str(run), str(run / 'x'))
