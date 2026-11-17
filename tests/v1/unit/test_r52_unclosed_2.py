"""tools/gen_api_docs.py `main(['--check'])`: reading the generated file to compare it must close
it. The probe records the ResourceWarnings raised during the check and points OUTPUTS at a
temporary file, so no real generated file is read or written."""

import gc
import importlib.util
import os
import warnings

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def _tool(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location(
        'gen_api_docs_under_test', os.path.join(ROOT, 'tools', 'gen_api_docs.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    target = tmp_path / 'api.md'
    target.write_text('stale\n', encoding='utf-8')
    monkeypatch.setattr(mod, 'ROOT', str(tmp_path))
    monkeypatch.setattr(mod, 'OUTPUTS', [(str(target), lambda: 'fresh\n')])
    return mod


@pytest.mark.xfail(strict=True, reason='tools/gen_api_docs.py:349 main --check: '
                                       "cur = open(path, encoding='utf-8').read() leaves the "
                                       'generated file open until it is freed, a ResourceWarning '
                                       'and a Windows lock on the file')
def test_checking_a_generated_file_leaves_no_file_open(monkeypatch, tmp_path):
    mod = _tool(monkeypatch, tmp_path)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter('always', ResourceWarning)
        mod.main(['--check'])
        gc.collect()
    assert [w for w in caught if issubclass(w.category, ResourceWarning)] == []
