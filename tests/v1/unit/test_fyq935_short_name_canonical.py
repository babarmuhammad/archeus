"""Owner 399 (23 Nov): an 8.3 short name is spelt long when the action is canonicalised; a path
that does not exist keeps its text and is not refused for that. The matcher's no-disk pin is
test_fyq233_relative_short.py::test_the_matcher_makes_no_filesystem_call."""
import ctypes
import os

import pytest

from archeus.core.execution import canonical as C


def _short(path):
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetShortPathNameW(path, buf, 32768)
    return buf.value if 0 < n < 32768 else path


@pytest.mark.skipif(os.name != 'nt', reason='8.3 short names are Windows only')
def test_an_existing_file_under_its_short_spelling_canonicalises_to_the_long_form(tmp_path):
    long_dir = tmp_path / 'a_directory_with_a_long_name'
    long_dir.mkdir()
    env = long_dir / 'secret_file_long.env'
    env.write_text('SECRET=1\n', encoding='utf-8')
    short = _short(str(env))
    if short == str(env):
        pytest.skip('UNVERIFIABLE: no 8.3 short name on this volume')
    long_act, long_unclassified = C.canonicalise('Write', {'file_path': str(env)}, {'workdir': str(tmp_path)})
    short_act, short_unclassified = C.canonicalise('Write', {'file_path': short}, {'workdir': str(tmp_path)})
    assert not long_unclassified and not short_unclassified
    assert short_act[0].paths == long_act[0].paths


def test_a_path_that_does_not_exist_keeps_its_text_and_is_not_refused(tmp_path):
    for name in ('no_such_dir', 'NOSUCH~1'):
        path = os.path.join(str(tmp_path), name, 'x.txt')
        actions, unclassified = C.canonicalise('Write', {'file_path': path}, {'workdir': str(tmp_path)})
        assert not unclassified
        assert actions[0].paths == (name + '/x.txt',)
