"""fyq680: inside() judges the spelling it cleans itself (Qwen T-2490 F1, T-2491 F4)
and refuses a device name that carries an NTFS stream (T-2491 F6). Windows rules are
reached by patching os.name on the review host."""
import contextlib
import os

from archeus.core.policy import rules as R


@contextlib.contextmanager
def _nt():
    saved, os.name = os.name, 'nt'
    try:
        yield
    finally:
        os.name = saved


def test_a_space_spelled_parent_is_not_inside_the_base():
    with _nt():
        assert R.inside('a/ ../secret', 'a/**') is False
        assert R.inside('a/. ./secret', 'a/**') is False
        assert R.inside('docs/ .. / . . /secret', 'docs/**') is False


def test_a_device_name_with_a_stream_is_not_inside_the_base():
    with _nt():
        assert R.inside('src/CON:x', 'src/**') is False
        assert R.inside('src/nul:x.txt', 'src/**') is False
