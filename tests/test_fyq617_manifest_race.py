import os
import sys
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq617-home-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'cc')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from claude_sessions import config as _c  # noqa: E402
from claude_sessions import workspace as W  # noqa: E402


def test_a_manifest_written_by_another_writer_during_a_failed_save_is_not_shadowed(tmp_path, monkeypatch):
    proj = str(tmp_path / 'proj')
    folder = str(tmp_path / 'folder')
    os.makedirs(proj)
    os.makedirs(folder)
    first = os.path.join(proj, W.MANIFEST_DIR, W.MANIFEST_NAME)
    real = _c.write_json_atomic

    def racing(path, obj, **kw):
        if path == first:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write('{"schema_version": 1, "operations": {}}')
            return False
        return real(path, obj, **kw)

    monkeypatch.setattr(_c, 'write_json_atomic', racing)
    m = W._empty_manifest()
    m['generated_at'] = 'NEW'
    assert W.save_manifest(proj, m, folder) is False
    assert not os.path.exists(os.path.join(folder, W.MANIFEST_DIR, W.MANIFEST_NAME))
