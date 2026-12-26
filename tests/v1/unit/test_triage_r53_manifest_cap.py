"""Triage r53 row 5: an inspection never reads a manifest past MANIFEST_MAX_BYTES.

An oversized package.json is skipped with a note, not read and parsed whole.
"""
import json
import os

from archeus.core.world import inspection


def _oversized_package_json(root):
    path = os.path.join(root, 'package.json')
    body = json.dumps({'dependencies': {'left-pad': '1.0.0'}, 'pad': 'a' * (4 * 1024 * 1024)})
    with open(path, 'w', encoding='utf-8') as f:
        f.write(body)
    return path


def test_an_oversized_package_json_is_skipped_with_a_note(tmp_path):
    _oversized_package_json(str(tmp_path))
    notes = []
    deps = inspection._dependencies(str(tmp_path), notes)
    assert deps == []
    assert len(notes) == 1 and notes[0].startswith('package.json could not be read')


def test_a_package_json_under_the_cap_is_still_read(tmp_path):
    with open(os.path.join(str(tmp_path), 'package.json'), 'w', encoding='utf-8') as f:
        json.dump({'dependencies': {'left-pad': '1.0.0'}}, f)
    notes = []
    deps = inspection._dependencies(str(tmp_path), notes)
    assert [d['name'] for d in deps] == ['left-pad']
    assert notes == []
