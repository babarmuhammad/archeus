"""A dot-only path id is encoded, so it can never become a dot segment that
resolves to another route (owner decision, 14 Nov 2026). Mirrors the TypeScript
client's `seg` helper in clients/app/src/api/generated.ts."""

from archeus.cli._api import endpoints


def test_dot_only_ids_are_encoded_per_dot():
    assert endpoints.get_mission('.') == '/v1/missions/%2E'
    assert endpoints.get_mission('..') == '/v1/missions/%2E%2E'


def test_normal_ids_are_quoted_as_before():
    assert endpoints.get_mission('m 1') == '/v1/missions/m%201'
    assert endpoints.get_mission('a/b') == '/v1/missions/a%2Fb'


def test_ids_with_a_dot_inside_are_left_alone():
    assert endpoints.get_mission('a.b') == '/v1/missions/a.b'
