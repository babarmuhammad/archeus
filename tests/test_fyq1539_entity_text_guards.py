import inspect

import pytest

from archeus.core.application import world
from archeus.core.automation import matcher
from archeus.core.domain import entities, ids


def _entity_classes():
    return [obj for _name, obj in vars(entities).items()
            if inspect.isclass(obj) and issubclass(obj, entities.Entity) and obj is not entities.Entity]


def test_every_write_cap_field_has_a_max_len():
    missing = [(cls.__name__, f) for cls in _entity_classes() for f in cls._WRITE_CAP
               if f not in cls._MAX_LEN]
    assert missing == []


def test_repository_path_with_a_bidi_override_is_refused():
    with pytest.raises(ValueError):
        entities.Repository(id=ids.new_id('repository'), workspace_id=ids.new_id('workspace'),
                            project_id=ids.new_id('project'), path='/srv/a‮b', path_key='/srv/ab')


def test_matcher_scrubs_every_character_entities_refuse():
    # matcher stays import-pure (test_automation_units B1), so the set is copied, not
    # imported; since Q300 it is wider (it also scrubs U+200C-200F)
    for cp in range(0x110000):
        if 0xd800 <= cp <= 0xdfff:
            continue
        if entities.CONTROL.search(chr(cp)):
            assert matcher._CONTROL.search(chr(cp)), hex(cp)


def test_project_root_path_with_a_line_break_is_refused():
    with pytest.raises(ValueError):
        entities.Project(id=ids.new_id('project'), workspace_id=ids.new_id('workspace'),
                         name='p', root_paths=('/a\nb',))


def test_execution_workdir_with_a_line_break_is_refused():
    with pytest.raises(ValueError):
        entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                           mission_id=ids.new_id('mission'), workdir='/w\nx')


def test_create_project_refuses_a_line_break_before_discover(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(world.inspection, 'discover', lambda paths: calls.append(paths) or [])
    with pytest.raises(ValueError, match='control character or line break'):
        world.create_project(None, actor=None, name='p', root_paths=[str(tmp_path / 'a\nb')])
    assert calls == []


def test_stored_rows_with_long_and_line_break_values_still_load():
    token = entities.STORED.set(True)
    try:
        repo = entities.Repository(id=ids.new_id('repository'), workspace_id=ids.new_id('workspace'),
                                   project_id=ids.new_id('project'), path='/p/' + 'x' * 5000,
                                   path_key='/p/' + 'x' * 5000)
        proj = entities.Project(id=ids.new_id('project'), workspace_id=ids.new_id('workspace'),
                                name='p', root_paths=('/a\nb',))
        ex = entities.Execution(id=ids.new_id('execution'), task_id=ids.new_id('task'),
                                mission_id=ids.new_id('mission'), workdir='/w\nx' + 'y' * 5000)
    finally:
        entities.STORED.reset(token)
    assert len(repo.path) == 5003 and proj.root_paths == ('/a\nb',) and ex.workdir.startswith('/w\nx')
