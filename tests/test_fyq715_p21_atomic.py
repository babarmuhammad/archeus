import importlib.util
import json
import os
import pathlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'p21_fyq715', os.path.join(ROOT, 'tools', 'p21_classifier_moves.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_classify_never_leaves_a_half_written_result(tmp_path, monkeypatch):
    mod = _load()
    shapes = tmp_path / 'shapes.json'
    shapes.write_text(json.dumps({
        'commands': [['Bash', 'ls']], 'paths': {}, 'policies': mod.policies(),
        'context': {'workdir': str(tmp_path), 'cwd': str(tmp_path), 'branch': 'main',
                    'remotes': {'origin': 'github.com'}}}), encoding='utf-8')
    out = tmp_path / 'out.json'
    real = pathlib.Path.write_text

    def dying_write(self, data, *a, **kw):
        if self.name == 'out.json':
            real(self, data[:10], *a, **kw)
            raise OSError('killed mid-write')
        return real(self, data, *a, **kw)

    monkeypatch.setattr(pathlib.Path, 'write_text', dying_write)
    try:
        mod.classify(ROOT, str(shapes), str(out), False)
    except OSError:
        pass
    monkeypatch.setattr(pathlib.Path, 'write_text', real)
    assert not out.exists() or isinstance(json.loads(out.read_text(encoding='utf-8')), list)
