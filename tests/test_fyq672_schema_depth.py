"""fyq672: a policy schema nested past the JSON decoder's recursion limit is a StageError.

2468 F5: mxc_pins.load treats RecursionError as an unreadable pin; the schema validator's
own try did not, so the error escaped as a non-StageError and surfaced as a generic
activation refusal.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v1', 'unit'))

from test_pv20_mxc_pins import SDK_FILES, document, reviewed, sha, tree  # noqa: F401

from archeus.node import staging
from archeus.node.staging import StageError


def test_a_schema_nested_past_the_decoder_limit_is_refused_as_a_stage_error(reviewed, tmp_path):
    deep = b'[' * 100000 + b']' * 100000
    files = dict(SDK_FILES, **{'schema/policy.json': deep})
    doc = document()
    doc['mxc_sdk']['files']['schema/policy.json'] = sha(deep)
    reviewed.put(doc)
    root = tree(tmp_path / 'sdk', files)
    with pytest.raises(StageError, match='cannot be applied'):
        staging.mxc_schema_validator(root)
