"""gen_api_docs writes generated contracts: a renderer that fails must write
nothing, and a write must replace the file whole, never truncate it in place."""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    spec = importlib.util.spec_from_file_location(
        'gen_api_docs', os.path.join(ROOT, 'tools', 'gen_api_docs.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_a_renderer_failure_writes_no_output(tmp_path, monkeypatch):
    tool = _load()
    monkeypatch.setattr(tool, 'ROOT', str(tmp_path))
    first = tmp_path / 'a.md'
    second = tmp_path / 'b.md'

    def boom():
        raise KeyError('type')

    monkeypatch.setattr(tool, 'OUTPUTS', ((str(first), lambda: 'one\n'), (str(second), boom)))
    with pytest.raises(KeyError):
        tool.main([])
    assert not first.exists()


def test_a_failed_replace_keeps_the_previous_file(tmp_path, monkeypatch):
    tool = _load()
    monkeypatch.setattr(tool, 'ROOT', str(tmp_path))
    out = tmp_path / 'api.md'
    out.write_text('old\n', encoding='utf-8')
    monkeypatch.setattr(tool, 'OUTPUTS', ((str(out), lambda: 'new\n'),))

    def refuse(src, dst):
        raise OSError('locked')

    monkeypatch.setattr(tool.os, 'replace', refuse)
    with pytest.raises(OSError):
        tool.main([])
    assert out.read_text(encoding='utf-8') == 'old\n'
