"""T-1719: the branches of `archeus/cli/_api.py` that test_gaps_cli_api.py,
test_gaps10_cli_api_a.py and test_cli_api_dot_ids.py leave open: a percent sign in an id
is encoded once and never read back as an escape, the builders work through an instance
as well as the class, and the stream route constant is kept apart from the event list.

`_api.py` is generated and holds no HTTP client, so its transport, error and timeout
paths are not reachable here; they belong to archeus/cli/tui/client.py.
"""

from archeus.cli._api import STREAM_PATH, endpoints


def test_a_percent_sign_in_an_id_is_encoded_once_and_never_read_as_an_escape():
    """`_path` quotes the id with `safe=''`, so a literal `%` becomes `%25`. An id that
    already looks escaped (`a%2Fb`) must become `a%252Fb`: it stays one segment and is not
    decoded into a slash on the way to the server."""
    assert endpoints.get_mission('a%2Fb') == '/v1/missions/a%252Fb'
    assert endpoints.get_mission('100%') == '/v1/missions/100%25'


def test_a_builder_answers_through_an_instance_as_well_as_the_class():
    """Each builder is a staticmethod, so `endpoints().health()` must give the same path
    as `endpoints.health()`. A client that holds an instance would otherwise get a
    TypeError for an id-less route."""
    assert endpoints().health() == endpoints.health() == '/v1/health'
    assert endpoints().get_mission('m_1') == '/v1/missions/m_1'


def test_the_stream_route_is_its_own_constant_and_not_the_event_list():
    """STREAM_PATH is the server-sent events route. The event list builder is
    `/v1/events` with an optional query; the two must never collapse into one string, or
    the client would page the list where it should open the stream."""
    assert STREAM_PATH == '/v1/events/stream'
    assert endpoints.events() == '/v1/events'
    assert STREAM_PATH != endpoints.events()
