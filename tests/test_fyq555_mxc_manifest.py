"""Round-52 review probes (card fyq555) for verify_manifest.

A malformed frozen manifest must refuse with Refused, not escape as AttributeError
or KeyError: runtime_hashes must be a non-empty mapping, fixture_parent is
required metadata like the other frozen keys.
"""
import hashlib

import pytest

from tools.pv20_mxc.controller import verify_manifest
from tools.pv20_mxc.fixtures import Refused


def manifest_for(tmp_path):
    artifact = tmp_path / 'synthetic-probe.exe'
    artifact.write_bytes(b'never executed')
    digest = hashlib.sha256(b'never executed').hexdigest()
    return {'fixture_parent': str(tmp_path), 'candidate_sha': 'a' * 40,
            'protocol_hash': 'b' * 64, 'batch_id': 'fake-batch', 'os_build': 'fake-build',
            'architecture': 'fake', 'command_ids': ['fake-command'],
            'runtime_hashes': {'fake': digest}, 'approved_capability_inventory': [],
            'fixture_inventory': ['synthetic'],
            'executed_file_hashes': {str(artifact): digest}}


@pytest.mark.parametrize('poison', ['abc', [1, 2]])
def test_runtime_hashes_that_are_not_a_mapping_are_refused(tmp_path, poison):
    manifest = manifest_for(tmp_path)
    manifest['runtime_hashes'] = poison
    with pytest.raises(Refused, match='Missing frozen evidence metadata'):
        verify_manifest(manifest)


def test_fixture_parent_missing_is_refused(tmp_path):
    manifest = manifest_for(tmp_path)
    del manifest['fixture_parent']
    with pytest.raises(Refused, match='Missing frozen evidence metadata'):
        verify_manifest(manifest)


def test_fixture_parent_null_is_refused(tmp_path):
    manifest = manifest_for(tmp_path)
    manifest['fixture_parent'] = None
    with pytest.raises(Refused, match='Missing frozen evidence metadata'):
        verify_manifest(manifest)
