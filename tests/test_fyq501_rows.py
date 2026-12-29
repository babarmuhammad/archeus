"""Triage r59 rows for the migration, wheel, domain, brand and mutation tools
(G118-G125). Every test uses a temp dir or a stub; none runs a real pytest,
build or profile. Symlink cases patch os.path.islink because this machine
cannot create symlinks without privilege."""

import importlib.util
import os
import shutil
import subprocess
import sys
import types
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, 'tools')
sys.path.insert(0, TOOLS)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _repo(root, files):
    """A throwaway git repo at *root* with *files* ({rel: text}) added to the index."""
    os.makedirs(root, exist_ok=True)
    for rel, text in files.items():
        path = os.path.join(root, rel.replace('/', os.sep))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    subprocess.run(['git', 'add', '-A'], cwd=root, check=True)
    return root


# ---- G119 tools/check_wheel.py ----------------------------------------------

def test_check_wheel_drops_a_path_dir_that_holds_only_node_cmd(tmp_path):
    cw = _load('check_wheel')
    d = tmp_path / 'nodedir'
    d.mkdir()
    (d / 'node.cmd').write_text('@echo off')
    kept = cw.without_node({'PATH': str(d) + os.pathsep + str(tmp_path / 'other')})['PATH']
    assert str(d) not in kept.split(os.pathsep)


def test_check_wheel_child_env_has_one_path_key(tmp_path):
    cw = _load('check_wheel')
    env = cw.without_node({'Path': 'C:\\x', 'PATH': 'C:\\x'})
    assert [k for k in env if k.upper() == 'PATH'] == ['PATH']


def test_check_wheel_decodes_child_output_without_failing(tmp_path, monkeypatch):
    cw = _load('check_wheel')
    wheel = tmp_path / 'w.whl'
    with zipfile.ZipFile(wheel, 'w'):
        pass
    monkeypatch.setattr(cw, 'check_archive', lambda path: [])
    seen = {}

    def fake_run(*a, **kw):
        seen.update(kw)
        return types.SimpleNamespace(stdout='', stderr='', returncode=0)

    monkeypatch.setattr(cw.subprocess, 'run', fake_run)
    assert cw.main([str(wheel), '--python', sys.executable]) == 0
    assert seen.get('errors') == 'replace'


# ---- G118 tools/_e2e_migration.py -------------------------------------------

def _e2e_profile(tmp_path):
    prof = tmp_path / 'real' / '.claude'
    (prof / 'projects' / 'enc1').mkdir(parents=True)
    (prof / 'projects' / 'enc1' / 't.jsonl').write_text('{}')
    (prof / 'claudectl.json').write_text('{}')
    return prof


def test_e2e_probe_env_redirects_home_too(tmp_path, monkeypatch):
    em = _load('_e2e_migration')
    monkeypatch.setattr(em, 'REAL', str(_e2e_profile(tmp_path)))
    seen = {}

    def fake_run(*a, **kw):
        seen['env'] = kw['env']
        return types.SimpleNamespace(returncode=1, stdout='', stderr='stub')

    monkeypatch.setattr(em.subprocess, 'run', fake_run)
    assert em.main() == 1
    assert seen['env'].get('HOME') == seen['env'].get('USERPROFILE') != str(tmp_path / 'real')


def test_e2e_copies_project_folders_with_symlinks_kept(tmp_path, monkeypatch):
    em = _load('_e2e_migration')
    monkeypatch.setattr(em, 'REAL', str(_e2e_profile(tmp_path)))
    seen = []
    real_copytree = shutil.copytree

    def spy(src, dst, *a, **kw):
        seen.append(kw.get('symlinks', False))
        return real_copytree(src, dst, *a, **kw)

    monkeypatch.setattr(em.shutil, 'copytree', spy)
    monkeypatch.setattr(em.subprocess, 'run',
                        lambda *a, **kw: types.SimpleNamespace(returncode=1, stdout='', stderr=''))
    em.main()
    assert seen and all(seen)


def test_e2e_timeout_prints_partial_stderr(tmp_path, monkeypatch, capsys):
    em = _load('_e2e_migration')
    monkeypatch.setattr(em, 'REAL', str(_e2e_profile(tmp_path)))

    def boom(*a, **kw):
        raise subprocess.TimeoutExpired(cmd='probe', timeout=120, stderr=b'partial traceback')

    monkeypatch.setattr(em.subprocess, 'run', boom)
    assert em.main() == 1
    assert 'partial traceback' in capsys.readouterr().out


# ---- G120 tools/set_domain.py ----------------------------------------------

def test_set_domain_reads_accent_named_tracked_file(tmp_path, monkeypatch):
    sd = _load('set_domain')
    root = _repo(str(tmp_path / 'repo'), {'caf\u00e9.md': 'see claudectl.space\n'})
    monkeypatch.setattr(sd, 'ROOT', root)
    assert 'caf\u00e9.md' in sd.occurrences()


def test_set_domain_does_not_write_through_a_tracked_symlink(tmp_path, monkeypatch):
    sd = _load('set_domain')
    root = _repo(str(tmp_path / 'repo'), {'link.md': 'claudectl.space\n', 'plain.md': 'x\n'})
    monkeypatch.setattr(sd, 'ROOT', root)
    real_islink = os.path.islink
    monkeypatch.setattr(sd.os.path, 'islink',
                        lambda p: str(p).endswith('link.md') or real_islink(p))
    changed = sd.rewrite('new.dev')
    assert 'link.md' not in changed
    with open(os.path.join(root, 'link.md'), encoding='utf-8') as f:
        assert f.read() == 'claudectl.space\n'


# ---- G121 tools/_rename_brand.py -------------------------------------------

def test_rename_brand_rewrites_accent_named_tracked_file(tmp_path, monkeypatch, capsys):
    rb = _load('_rename_brand')
    root = _repo(str(tmp_path / 'repo'), {'caf\u00e9.md': 'claudectl here\n'})
    monkeypatch.setattr(rb, 'ROOT', root)
    rb.main()
    with open(os.path.join(root, 'caf\u00e9.md'), encoding='utf-8') as f:
        assert f.read() == 'archeus here\n'


def test_rename_brand_leaves_tracked_symlink_alone(tmp_path, monkeypatch):
    rb = _load('_rename_brand')
    root = _repo(str(tmp_path / 'repo'), {'link.md': 'claudectl\n'})
    monkeypatch.setattr(rb, 'ROOT', root)
    real_islink = os.path.islink
    monkeypatch.setattr(rb.os.path, 'islink',
                        lambda p: str(p).endswith('link.md') or real_islink(p))
    rb.main()
    with open(os.path.join(root, 'link.md'), encoding='utf-8') as f:
        assert f.read() == 'claudectl\n'


# ---- G123 tools/mutate_p18.py ----------------------------------------------

def test_mutate_p18_does_not_credit_an_unrelated_failure_to_a_mutant():
    mp = _load('mutate_p18')
    text = mp._attribution('M07', ['FAILED tests/test_x.py::test_unrelated'])
    assert 'UNATTRIBUTED' in text
    assert 'test_unrelated' in text


def test_mutate_p18_names_the_test_that_names_the_mutant():
    mp = _load('mutate_p18')
    text = mp._attribution('M07', ['FAILED tests/test_x.py::test_other',
                                   'not ok 3 - edge guard (M07) refuses'])
    assert 'edge guard (M07)' in text and 'UNATTRIBUTED' not in text


# ---- G124 tools/mutcheck_stage.py ------------------------------------------

def test_mutcheck_stage_refuses_stale_anchors_before_any_run(tmp_path, monkeypatch, capsys):
    mc = _load('mutcheck_stage')
    src = tmp_path / 'stage.js'
    src.write_text('const a = 1;\n', encoding='utf-8')
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test_stage.py').write_text('def test_present():\n    pass\n')
    monkeypatch.setattr(mc, 'ROOT', str(tmp_path))
    monkeypatch.setattr(mc, 'SRC', str(src))
    monkeypatch.setattr(mc, 'TESTS', str(tmp_path / 'tests' / 'test_stage.py'))
    monkeypatch.setattr(mc, 'BAK', str(src) + '.mutbak')
    monkeypatch.setattr(mc, 'MUTS', [('gone', 'x', 'test_present'),
                                     ('const a = 1;', 'const a = 2;', 'test_missing')])
    monkeypatch.setattr(mc, '_dirty', lambda path: '')
    ran = []
    monkeypatch.setattr(mc.subprocess, 'run', lambda *a, **kw: ran.append(a))
    assert mc.main() == 1
    assert ran == []
    out = capsys.readouterr().out
    assert 'gone' in out and 'test_missing' in out


# ---- G125 tools/_mut_migration.py ------------------------------------------

def test_mut_migration_refuses_when_unmutated_suite_is_red(tmp_path, monkeypatch):
    mm = _load('_mut_migration')
    target = tmp_path / 'migrate.py'
    find = mm.MUTANTS[0][1]
    target.write_text('head\n' + find + '\ntail\n', encoding='utf-8', newline='')
    monkeypatch.setattr(mm, 'TARGET', str(target))
    monkeypatch.setattr(mm, '_dirty', lambda: '')
    writes = []
    monkeypatch.setattr(mm, '_write', lambda text: writes.append(text))
    monkeypatch.setattr(mm.subprocess, 'run',
                        lambda *a, **kw: types.SimpleNamespace(returncode=1, stdout='', stderr=''))
    assert mm.main() == 1
    assert writes == []


def test_mut_migration_applies_anchors_to_crlf_target(tmp_path, monkeypatch):
    mm = _load('_mut_migration')
    label, find, repl = mm.MUTANTS[0]
    original = ('head\r\n' + find.replace('\n', '\r\n') + '\r\ntail\r\n')
    target = tmp_path / 'migrate.py'
    target.write_bytes(original.encode('utf-8'))
    monkeypatch.setattr(mm, 'TARGET', str(target))
    monkeypatch.setattr(mm, '_dirty', lambda: '')
    writes = []
    real_write = mm._write
    monkeypatch.setattr(mm, '_write', lambda text: (writes.append(text), real_write(text)))
    runs = []

    def fake_run(*a, **kw):     # baseline green, then the mutant red
        runs.append(a)
        return types.SimpleNamespace(returncode=0 if len(runs) == 1 else 1, stdout='', stderr='')

    monkeypatch.setattr(mm.subprocess, 'run', fake_run)
    mm.main()    # the other anchors are absent from this one-line fixture: reported, not run
    assert writes and repl.replace('\n', '\r\n') in writes[0]
    assert target.read_bytes() == original.encode('utf-8')
