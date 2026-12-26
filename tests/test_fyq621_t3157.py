import json
import os
import tempfile

_HOME = tempfile.mkdtemp(prefix='fyq621-t3157-')
os.environ['ARCHEUS_HOME'] = _HOME
os.environ['CLAUDE_CONFIG_DIR'] = os.path.join(_HOME, 'claude')

from claude_sessions import repos  # noqa: E402


def test_a_repos_cache_written_with_a_bom_is_read_back(tmp_path, monkeypatch):
    path = tmp_path / 'archeus-repostate.json'
    data = {'/repo/a': {'branch': 'main'}}
    path.write_text(json.dumps(data), encoding='utf-8-sig')
    monkeypatch.setattr(repos, '_cache_file', lambda: str(path))
    assert repos._load_cache()['/repo/a'] == data['/repo/a']
