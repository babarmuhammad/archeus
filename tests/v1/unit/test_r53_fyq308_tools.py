"""Guards for the dev tools hardened in card fyq308 (round 53): gen_metrics, indexnow,
optimize_images, the migration and stage mutants, the fake agent and the crontab probe.
Every network call is faked; nothing reaches a socket or a user home."""

import importlib.util
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))


def load_tool(name):
    spec = importlib.util.spec_from_file_location(
        'tool_r53_' + name, os.path.join(ROOT, 'tools', name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def gen_metrics():
    return load_tool('gen_metrics')


@pytest.fixture
def indexnow():
    return load_tool('indexnow')


def _fake_remote(mod, monkeypatch, pypi_version):
    bodies = {
        'https://api.github.com/repos/': {'stargazers_count': 1, 'forks_count': 2,
                                          'open_issues_count': 3, 'pushed_at': None,
                                          'created_at': None},
        'https://pypi.org/pypi/': {'info': {'version': pypi_version}, 'releases': {},
                                   'urls': []},
        'https://pypistats.org/': {'data': {'last_day': 1, 'last_week': 2, 'last_month': 3}},
    }

    def fake_get(url):
        for prefix, body in bodies.items():
            if url.startswith(prefix):
                return body
        raise AssertionError('unexpected fetch: %s' % url)
    monkeypatch.setattr(mod, '_get', fake_get)


@pytest.mark.parametrize('hostile', ['1.0](javascript:alert(1))', '1.0 | x', '<b>1</b>'])
def test_a_pypi_version_that_is_not_a_version_stops_the_run(gen_metrics, monkeypatch, hostile):
    _fake_remote(gen_metrics, monkeypatch, hostile)
    with pytest.raises(ValueError, match='not a version'):
        gen_metrics.remote_facts()


def test_a_pypi_version_that_is_a_version_is_kept(gen_metrics, monkeypatch):
    _fake_remote(gen_metrics, monkeypatch, '1.2.3rc1')
    assert gen_metrics.remote_facts()['pypi_version'] == '1.2.3rc1'


def test_an_image_over_the_pixel_cap_is_refused_from_its_header(tmp_path, monkeypatch):
    Image = pytest.importorskip('PIL.Image')
    optimize_images = load_tool('optimize_images')
    path = tmp_path / 'big.png'
    Image.new('RGB', (20, 20), 'white').save(path)
    monkeypatch.setattr(optimize_images, 'MAX_PIXELS', 100)
    with pytest.raises(ValueError, match='over the 100-pixel cap'):
        optimize_images._optimized_png(str(path))


def test_a_fake_write_keeps_a_relative_parent_path(tmp_path, monkeypatch):
    from archeus.harnesses import fake_agent
    work = tmp_path / 'work'
    work.mkdir()
    monkeypatch.chdir(work)
    fake_agent.write({'file_path': '../escape.txt', 'content': 'x'})
    fake_agent.write({'file_path': 'sub/../inside.txt', 'content': 'y'})
    assert (tmp_path / 'escape.txt').read_text(encoding='utf-8') == 'x'
    assert (work / 'inside.txt').read_text(encoding='utf-8') == 'y'


def test_a_dirty_migrate_py_refuses_to_start_the_mutant_run(monkeypatch):
    from tools import _mut_migration as M
    monkeypatch.setattr(M, '_dirty', lambda: ' M claude_sessions/migrate.py')

    def refuse(*_a, **_k):
        raise AssertionError('no mutant may be written to a dirty migrate.py')
    monkeypatch.setattr(M, '_write', refuse)
    monkeypatch.setattr(M.subprocess, 'run', refuse)
    assert M.main() == 1


def test_a_baseline_is_cut_from_its_pinned_commit_by_git_archive(tmp_path, monkeypatch):
    import subprocess
    import tarfile
    from tools import p21_classifier_moves as P
    calls = []

    def fake_run(argv, **_kw):
        calls.append(list(argv))
        out = next(a for a in argv if a.startswith('--output='))[len('--output='):]
        tarfile.open(out, 'w').close()
        return subprocess.CompletedProcess(argv, 0)
    monkeypatch.setattr(P.subprocess, 'run', fake_run)
    with pytest.raises(ValueError, match='baseline archive unavailable'):
        P.baseline_root('f483f87', tmp_path)
    assert calls[0][1:3] == ['-C', P.REPO] and 'archive' in calls[0] and calls[0][-1] == 'f483f87'


class _Proc:
    def __init__(self, rc, out='', err=''):
        self.returncode, self.stdout, self.stderr = rc, out, err


def test_a_macos_no_crontab_message_is_an_empty_crontab(monkeypatch):
    from claude_sessions import loops
    calls, envs = [], []

    def fake_run(argv, **kw):
        calls.append(list(argv))
        envs.append(kw.get('env', {}).get('LC_ALL'))
        if argv == ['crontab', '-l']:
            return _Proc(1, '', 'crontab: no crontab for user')
        return _Proc(0)
    monkeypatch.setattr(loops.proc, 'run', fake_run)
    ok, _msg = loops._cron_write('abc12345', 0, None)
    assert ok is True and ['crontab', '-'] in calls
    assert envs[0] == 'C'


def test_a_gen_metrics_date_keeps_the_day_and_refuses_anything_else(gen_metrics):
    assert gen_metrics._day('2026-11-25T10:00:00Z') == '2026-11-25'
    with pytest.raises(ValueError, match='not a date'):
        gen_metrics._day('x](javascript:1)')


def test_a_crontab_error_that_only_mentions_no_crontab_is_refused(monkeypatch):
    from claude_sessions import loops
    calls = []

    def fake_run(argv, **_kw):
        calls.append(list(argv))
        if argv == ['crontab', '-l']:
            return _Proc(1, '', 'crontab: permission denied; no crontab')
        return _Proc(0)
    monkeypatch.setattr(loops.proc, 'run', fake_run)
    ok, _msg = loops._cron_write('abc12345', 0, None)
    assert ok is False
    assert ['crontab', '-'] not in calls


def test_urls_for_leaves_out_a_sitemap_loc_on_another_host(indexnow, monkeypatch):
    xml = ('<urlset><url><loc>https://h/a</loc></url>'
           '<url><loc>https://evil.invalid/b</loc></url>'
           '<url><loc>https://h.evil.invalid/c</loc></url></urlset>')
    monkeypatch.setattr(indexnow, '_get', lambda url: xml)
    assert indexnow.urls_for('h') == ['https://h/a']
