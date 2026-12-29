"""T-1764 — claude_sessions/gui_api.py output-style endpoints, lines 4321-4355, driven through call().

Area: the /api/output-style/* handlers (install, select, save, delete). No test references them by
route or by function name; the gaps8 and gaps21 output-style files test claude_sessions/outputstyles.py
directly and never send a request body through gui_api.call.

Probes (highest risk first):
  1. gui_api.py:4334-4336  select with scope=project and no path passes path=None, so the ACCOUNT
                           settings.json is written (outputstyles.py:214)                      (xfail)
  2. gui_api.py:4341-4348  save with scope=project and no path writes into the account output-styles dir  (xfail)
  3. gui_api.py:4321-4328  install with scope=project and no path copies the starter into the account dir (xfail)
  4. outputstyles.py:232   select stores a non-string name (123, null) as outputStyle in settings.json   (xfail)
  5. outputstyles.py:193   select on settings.json holding [] or null overwrites it; `or {}` turns the
                           falsy value into a dict before the non-object check                       (xfail)
  6. outputstyles.py:311   save with a non-string body raises AttributeError out of call(), not a 400  (xfail)
  7. outputstyles.py:298 and :278  delete and install with a non-string name raise AttributeError    (xfail)
  8. gui_api.py:4334-4336  control: scope=project with a path writes only the project settings.json   (pass)

Seams: harnesses._homes is replaced so the cfgdir the bodies name passes _cfgdir_ok. Every config
dir and project tree is under tmp_path. Every body names cfgdir, so _c.config_dir (the real home)
is never read. No subprocess, no network.
"""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import gui_api, harnesses


@pytest.fixture()
def home(monkeypatch, tmp_path):
    cfg = tmp_path / 'cfg'
    cfg.mkdir()
    proj = tmp_path / 'proj'
    (proj / '.claude' / 'output-styles').mkdir(parents=True)
    monkeypatch.setattr(harnesses, '_homes', lambda: [('claude', str(cfg))])
    monkeypatch.setattr(gui_api._store, 'all_projects',
                        lambda: [('mode', str(proj), 'enc', None)])
    return cfg, proj


def _body(cfg, **kw):
    return {'cfgdir': str(cfg), **kw}


def _call(fn, body):
    try:
        return gui_api.call(fn, {}, body)
    except gui_api.BadRequest:
        return {'ok': False}
    except Exception as e:
        raise AssertionError(f'{fn.__name__} crashed: {type(e).__name__}: {e}') from e


def test_select_project_scope_without_a_path_must_not_change_account_settings(home):
    cfg, _proj = home
    out = _call(gui_api.api_output_style_select, _body(cfg, scope='project', name='Terse'))
    assert out['ok'] is False
    assert not (cfg / 'settings.json').exists()


def test_save_project_scope_without_a_path_must_not_write_account_styles(home):
    cfg, _proj = home
    out = _call(gui_api.api_output_style_save,
                _body(cfg, scope='project', name='Pair', description='d', body='b'))
    assert out['ok'] is False
    assert not (cfg / 'output-styles' / 'Pair.md').exists()


def test_install_project_scope_without_a_path_must_not_copy_starter_to_account(home):
    cfg, _proj = home
    out = _call(gui_api.api_output_style_install, _body(cfg, scope='project', name='Terse'))
    assert out['ok'] is False
    assert not (cfg / 'output-styles' / 'Terse.md').exists()


@pytest.mark.parametrize('name', [123, None])
def test_select_refuses_a_non_string_name(home, name):
    cfg, _proj = home
    out = _call(gui_api.api_output_style_select, _body(cfg, name=name))
    assert out['ok'] is False
    assert not (cfg / 'settings.json').exists()


@pytest.mark.parametrize('text', ['[]', 'null'])
def test_select_leaves_a_falsy_non_object_settings_file_alone(home, text):
    cfg, _proj = home
    settings = cfg / 'settings.json'
    settings.write_text(text, encoding='utf-8')
    out = _call(gui_api.api_output_style_select, _body(cfg, name='Terse'))
    assert out['ok'] is False
    assert settings.read_text(encoding='utf-8') == text


@pytest.mark.parametrize('body_text', [None, 123])
def test_save_refuses_a_non_string_body(home, body_text):
    cfg, _proj = home
    out = _call(gui_api.api_output_style_save,
                _body(cfg, name='Pair', description='d', body=body_text))
    assert out['ok'] is False
    assert not (cfg / 'output-styles' / 'Pair.md').exists()


@pytest.mark.parametrize('fn', [gui_api.api_output_style_delete, gui_api.api_output_style_install],
                         ids=['delete', 'install'])
def test_delete_and_install_refuse_a_non_string_name(home, fn):
    cfg, _proj = home
    out = _call(fn, _body(cfg, name=123))
    assert out['ok'] is False


def test_select_project_scope_with_a_path_writes_only_the_project_file(home):
    cfg, proj = home
    out = gui_api.call(gui_api.api_output_style_select, {},
                       _body(cfg, scope='project', path=str(proj), name='Terse'))
    assert out['ok'] is True
    settings = json.loads((proj / '.claude' / 'settings.json').read_text(encoding='utf-8'))
    assert settings == {'outputStyle': 'Terse'}
    assert not (cfg / 'settings.json').exists()
