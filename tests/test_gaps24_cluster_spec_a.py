"""T-1736 — round-27 gap probes for claude_sessions/cluster_spec.py.

Probes for branches no existing test pins (test_gaps21, test_cluster_parity,
test_stage and test_connections were read first):

 1. :280-283  lod_for on non-finite radii returns a valid shell key; wrong
              types raise TypeError rather than returning a level
 2. :280-283  lod_for's reachable levels are exactly SHELL_BY_DETAIL's keys,
              and the level never falls as the radius rises
 3. :286-299  family_for over 2200 midpoint seeds gives each family exactly
              100 x its weight, so the counted weights are what is drawn
 4. :225-232  each ROLE_* number indexes ROLE_UNIFORMS at its own uniform name
 5. :306-322  EXPORTED has no duplicate names, every name resolves, and every
              name is an upper-case module constant (no helpers leak in)
 6. :306-322  every leaf value of every EXPORTED constant is a finite number
              (or a uniform name string), never a bool
 7. :106-107, :147-148, :148, :37  the counts are positive ints, MOTE_MIN is
              below MOTE_MAX, and FRAME_NODES/FRAME_EDGES are the detail-0
              icosahedron's vertices and edges
 8. :68-76, :98  the spoke starts outside the core glass and its fade fits
              inside the spoke's own span
 9. :68-70, :98, :166  every radius fraction lies in (0, 1), and the core glass
              sits inside the orbit gold
10. :256-263  family names are unique, and each named family's primary role
              is the colour its name says

Seams: none. Every probe reads module constants or calls a pure function.
No strict xfails: no source defect was found that a fixture cannot explain.
"""

import math
from collections import Counter

import pytest

from claude_sessions import cluster_spec as CS


def test_a_non_finite_radius_still_names_a_real_shell_and_a_wrong_type_raises():
    for radius in (float('nan'), float('inf'), float('-inf')):
        assert CS.lod_for(radius) in CS.SHELL_BY_DETAIL, radius
    assert CS.lod_for(float('inf')) == 2
    assert CS.lod_for(float('-inf')) == 0
    for bad in (None, '0.5'):
        with pytest.raises(TypeError):
            CS.lod_for(bad)


def test_the_levels_lod_can_return_are_exactly_the_shells_there_are():
    radii = [i / 100 for i in range(-50, 250)]
    levels = [CS.lod_for(r) for r in radii]
    assert set(levels) == set(CS.SHELL_BY_DETAIL)
    assert levels == sorted(levels)


def test_a_uniform_seed_grid_draws_each_family_in_its_counted_proportion():
    grid = [(k + 0.5) / 2200 for k in range(2200)]
    counts = Counter(CS.family_for(s)[0] for s in grid)
    for weight, name, _roles in CS.PALETTE_FAMILIES:
        assert counts[name] == 100 * weight, (name, counts[name])
    assert sum(counts.values()) == 2200


def test_each_role_number_indexes_the_uniform_of_its_own_name():
    expect = {
        'ROLE_ACC': 'u_acc', 'ROLE_ACC2': 'u_acc2', 'ROLE_ERR': 'u_err',
        'ROLE_WARN': 'u_warn', 'ROLE_OK': 'u_ok', 'ROLE_WHITE': 'u_white',
    }
    assert len(CS.ROLE_UNIFORMS) == len(expect) == 6
    for const, uniform in expect.items():
        assert CS.ROLE_UNIFORMS[getattr(CS, const)] == uniform, const


def test_the_export_list_names_only_distinct_upper_case_constants():
    names = list(CS.EXPORTED)
    assert len(set(names)) == len(names), sorted(
        n for n in set(names) if names.count(n) > 1)
    for name in names:
        assert name == name.upper(), name
        assert hasattr(CS, name), name


def _leaves(value):
    if isinstance(value, dict):
        value = list(value.keys()) + list(value.values())
    if isinstance(value, (tuple, list)):
        for item in value:
            yield from _leaves(item)
    else:
        yield value


def test_every_exported_leaf_is_a_finite_number_or_a_uniform_name():
    for name in CS.EXPORTED:
        for leaf in _leaves(getattr(CS, name)):
            if isinstance(leaf, str):
                family_names = {n for _w, n, _r in CS.PALETTE_FAMILIES}
                assert leaf in CS.ROLE_UNIFORMS or leaf in family_names, (name, leaf)
                continue
            assert not isinstance(leaf, bool), (name, leaf)
            assert isinstance(leaf, (int, float)), (name, leaf)
            assert math.isfinite(leaf), (name, leaf)


def test_the_counts_are_positive_ints_and_the_frame_is_the_icosahedron():
    for name in ('MOTE_MIN', 'MOTE_MAX', 'ORBIT_N', 'FRAME_NODES', 'FRAME_EDGES'):
        value = getattr(CS, name)
        assert isinstance(value, int) and not isinstance(value, bool), name
        assert value > 0, name
    assert CS.MOTE_MIN < CS.MOTE_MAX
    verts, edges = CS.SHELL_BY_DETAIL[0]
    assert (CS.FRAME_NODES, CS.FRAME_EDGES) == (verts, edges)


def test_the_spoke_starts_outside_the_core_glass_and_fades_within_its_span():
    assert CS.SPOKE_IN > CS.CORE_SHELL_R
    assert CS.SPOKE_IN < CS.SPOKE_OUT
    assert 0 < CS.SPOKE_FADE <= (CS.SPOKE_OUT - CS.SPOKE_IN) + 1e-9


def test_every_radius_fraction_is_inside_the_hull_and_the_core_is_inside_the_orbit():
    fractions = [CS.WEB_R, CS.MOTE_R, CS.ORBIT_R, CS.SPOKE_OUT, CS.SPOKE_IN,
                 CS.CORE_SHELL_R]
    assert all(0 < f < 1 for f in fractions), fractions
    assert CS.CORE_SHELL_R < CS.ORBIT_R


def test_family_names_are_unique_and_each_named_family_leads_with_its_colour():
    names = [name for _w, name, _r in CS.PALETTE_FAMILIES]
    assert len(set(names)) == len(names) == 6
    lead = {'violet': 'u_acc2', 'cyan': 'u_acc', 'magenta': 'u_err',
            'gold': 'u_warn', 'green': 'u_ok'}
    for _w, name, roles in CS.PALETTE_FAMILIES:
        if name in lead:
            assert CS.ROLE_UNIFORMS[roles[0]] == lead[name], name
