"""Q511 in the terminal client: a folder that does not answer is said in Core's words."""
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
