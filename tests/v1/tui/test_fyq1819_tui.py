"""Q511 in the terminal client: a folder that does not answer is said in Core's words."""
import pytest

from archeus.cli._api import endpoints
from archeus.cli.tui import client as C
from archeus.core.domain import ids
from archeus.core.world import inspection

from .conftest import app_on
from .test_fyq1782_projects import _key, _screen, _type

SLOW = 'The folder did not answer in time. Nothing was saved.'


def test_a_folder_that_does_not_answer_is_said(core, tmp_path, monkeypatch):
    for name in ('a', 'b'):
        (tmp_path / name / '.git').mkdir(parents=True)
    pid = core.http('POST', '/v1/projects', body={
        'name': 'one', 'root_paths': [str(tmp_path / 'a')],
        'idempotency_key': ids.new_ulid()}).json()['project']['id']
    monkeypatch.setattr(inspection, '_CHILD', 'import time; time.sleep(600)', raising=False)
    monkeypatch.setattr(inspection, 'WALK_SECONDS', 2, raising=False)
    app = app_on(core)
    app.go({'view': 'world', 'project': pid})
    app.frame()
    _key(app, ('char', 'F'))
    _type(app, str(tmp_path / 'b'))
    _key(app, ('enter',), ('char', 'y'))
    said = ' '.join(_screen(app).split())
    assert 'did not answer in time' in said and 'Nothing was saved' in said, said


@pytest.mark.parametrize('path, searches', [
    (endpoints.create_project(), True), (endpoints.add_project_folder('prj_1'), True),
    (endpoints.hide_project('prj_1'), False)])
def test_a_command_that_searches_is_waited_for_longer_than_the_search(monkeypatch, path, searches):
    sent = []

    def sends(self, method, at, body=None, headers=None, timeout=C.TIMEOUT_S, deadline=None,
              clock=None):
        sent.append((timeout, deadline))
        raise LookupError
    monkeypatch.setattr(C.Core, '_open', sends)
    monkeypatch.setattr(C.time, 'monotonic', lambda: 1000.0)
    with pytest.raises(LookupError):
        C.Core(1, 'token').post(path, {})
    wait = C.SEARCH_TIMEOUT_S if searches else C.TIMEOUT_S
    assert sent == [(wait, 1000.0 + wait)]
    assert not searches or wait > inspection.WALK_SECONDS + C.TIMEOUT_S
