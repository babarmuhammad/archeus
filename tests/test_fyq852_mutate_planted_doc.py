import importlib
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
MP = importlib.import_module('mutate_planted')


@pytest.mark.parametrize('path', [MP.LOCAL, MP.PROC, MP.EVD])
def test_docstring_names_every_file_the_runner_edits(path):
    assert path in MP.__doc__
