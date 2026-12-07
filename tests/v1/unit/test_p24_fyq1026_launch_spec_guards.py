"""Triage fyq1026 (Qwen T-2557 F7): launch_spec refuses an argv string, an empty argv and a
cwd that is not an absolute path (None would inherit Core's own working directory)."""
import pytest

from archeus.node import appcontainer_spec as spec


def test_argv_must_be_a_sequence_not_a_string():
    with pytest.raises(TypeError):
        spec.launch_spec('git status', 'C:/w', {})


def test_argv_must_name_a_program():
    with pytest.raises(ValueError):
        spec.launch_spec((), 'C:/w', {})


@pytest.mark.parametrize('cwd', [None, '', 'relative/dir'])
def test_cwd_must_be_an_absolute_path(cwd):
    with pytest.raises(ValueError):
        spec.launch_spec(['cli'], cwd, {})
