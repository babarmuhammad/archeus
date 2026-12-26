import hashlib
import json
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq593-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

from archeus.node import mxc_pins, staging  # noqa: E402


def test_a_pinned_schema_saved_with_a_bom_is_applied(tmp_path, monkeypatch):
    schema = b'\xef\xbb\xbf' + json.dumps({'type': 'object', 'required': ['version'],
                                           'properties': {'version': {'const': '1.0.0'}}}).encode()
    (tmp_path / 'schema').mkdir()
    (tmp_path / 'schema' / 'policy.json').write_bytes(schema)
    monkeypatch.setattr(mxc_pins, 'schema_path', lambda: 'schema/policy.json')
    monkeypatch.setattr(staging, 'mxc_sdk_pins',
                        lambda: {'schema/policy.json': hashlib.sha256(schema).hexdigest()})
    check = staging.mxc_schema_validator(str(tmp_path))
    assert check({'version': '1.0.0'}) is True
    assert check({'version': '2.0.0'}) is False
