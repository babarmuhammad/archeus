from archeus.cli._api import endpoints
from archeus.cli.tui import app as A
from archeus.cli.tui.view import Style

MID = 'msn_fyq581'
MISSION = {'id': MID, 'title': 'Ship the digest labels', 'state': 'EXECUTING',
           'updated_at': '2026-10-04T12:00:00Z', 'version': 1}


class _Core:
    """Answers by path (unknown paths read as still loading); records every GET."""

    def __init__(self):
        self.data = {
            endpoints.list_missions(): {'missions': [MISSION]},
            endpoints.attention_items(): {'items': [], 'count': 0},
            endpoints.digest(): {'groups': [{'ref': {'kind': 'mission', 'id': MID},
                                             'headline': 'progressed', 'count': 1}],
                                 'count': 1, 'up_to_seq': 1},
        }
        self.gets = []

    def get(self, path):
        self.gets.append(path)
        if path in self.data:
            return self.data[path], 1
        if path == '/v1/sync':
            return {'client': {'scopes': ['observe', 'control']}}, 1
        return None, None


def test_a_digest_row_is_named_from_the_missions_already_read_not_a_request_per_row():
    core = _Core()
    app = A.App(core, Style(False, 'dark', False), size=lambda: (100, 40), stream=False)
    app.signal('stream_open')
    app.frame()
    assert endpoints.get_mission(MID) not in core.gets
    row = next(x for x in app._doc.lines if 'progressed' in x['text'])
    assert 'Ship the digest labels' in row['text']
