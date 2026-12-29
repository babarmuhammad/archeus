"""fyq598 rows (dev tools): the two deferred items of fyq579 in tools/_rename_brand.py and
tools/set_domain.py. Real git in a tmp repo where it is needed; nothing outside tmp_path
is written."""

import importlib.util
import os
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OLD = 'claude' + 'ctl'


def _load(name):
    path = os.path.join(ROOT, 'tools', name + '.py')
    spec = importlib.util.spec_from_file_location('fyq598_' + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git_repo(root, files):
    for rel, text in files.items():
        path = os.path.join(str(root), rel.replace('/', os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
    subprocess.run(['git', 'init', '-q'], cwd=str(root), check=True)
    subprocess.run(['git', 'add', '-A'], cwd=str(root), check=True)


def _not_utf8_ls_files(*a, **k):
    return subprocess.CompletedProcess(a, 0, stdout=b'bad\xffname\0README.md\0')


def test_rename_brand_refuses_ls_files_output_that_is_not_utf8(tmp_path, monkeypatch):
    rb = _load('_rename_brand')
    (tmp_path / 'README.md').write_text(OLD + '\n', encoding='utf-8')
    monkeypatch.setattr(rb, 'ROOT', str(tmp_path))
    monkeypatch.setattr(rb.subprocess, 'run', _not_utf8_ls_files)
    with pytest.raises(SystemExit, match='not UTF-8'):
        rb.main()
    assert (tmp_path / 'README.md').read_text(encoding='utf-8') == OLD + '\n'


def test_set_domain_refuses_ls_files_output_that_is_not_utf8(tmp_path, monkeypatch):
    sd = _load('set_domain')
    (tmp_path / 'README.md').write_text(OLD + '.space\n', encoding='utf-8')
    monkeypatch.setattr(sd, 'ROOT', str(tmp_path))
    monkeypatch.setattr(sd.subprocess, 'run', _not_utf8_ls_files)
    with pytest.raises(SystemExit, match='not UTF-8'):
        list(sd.tracked_text_files())
    assert (tmp_path / 'README.md').read_text(encoding='utf-8') == OLD + '.space\n'


def test_rename_brand_names_a_tracked_symlink_it_leaves_alone(tmp_path, monkeypatch, capsys):
    rb = _load('_rename_brand')
    _git_repo(tmp_path, {'README.md': OLD + '\n', 'link.md': OLD + '\n'})
    monkeypatch.setattr(rb, 'ROOT', str(tmp_path))
    real_islink = os.path.islink
    monkeypatch.setattr(rb.os.path, 'islink',
                        lambda p: str(p).endswith('link.md') or real_islink(p))
    rb.main()
    out = capsys.readouterr().out
    assert 'README.md' in out
    assert 'link.md' in out
