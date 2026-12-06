import logging
import os

from claude_sessions import config, workspace


def test_an_abandoned_manifest_write_is_logged(monkeypatch, tmp_path, caplog):
    project = tmp_path / 'project'
    folder = tmp_path / 'folder'
    manifest = project / workspace.MANIFEST_DIR / workspace.MANIFEST_NAME
    os.makedirs(manifest.parent)
    manifest.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(config, 'write_json_atomic', lambda path, m: False)
    with caplog.at_level(logging.WARNING, logger='archeus'):
        assert workspace.save_manifest(str(project), {}, str(folder)) is False
    assert any('manifest not written' in r.getMessage() for r in caplog.records)
    assert not (folder / workspace.MANIFEST_DIR / workspace.MANIFEST_NAME).exists()
