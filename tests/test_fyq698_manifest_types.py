"""fyq698 triage: a non-string hash in a frozen manifest is refused as Refused,
not a TypeError that aborts the batch (review T-9338 #8)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.pv20_mxc import controller


@pytest.mark.parametrize('key, value', [('candidate_sha', 12345), ('protocol_hash', ['x'])])
def test_non_string_hash_is_refused_not_a_type_error(key, value):
    manifest = {'candidate_sha': 'a' * 40, 'protocol_hash': 'b' * 64, key: value}
    with pytest.raises(controller.Refused):
        controller.verify_manifest(manifest)
