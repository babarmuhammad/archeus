"""fyq410: rows 9082-6 (memory export docstring) from the T-9072..9084 audit (triage r55)."""

from archeus.core import memory_export


def test_9082_6_export_docstring_says_byte_identical_only_per_host_and_home():
    assert 'byte-identical per host and per $HOME value' in memory_export.__doc__
