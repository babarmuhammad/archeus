"""T-1669 — round-24 gap probes for claude_sessions/cluster_spec.py.

Probes for constants and selectors the existing tests do not pin exactly:

 1. :280-283  lod_for at each break, one ulp either side, and a negative radius
 2. :286-299  family_for at the cumulative weight edges of PALETTE_FAMILIES
 3. :256-263  every family is four distinct role numbers in range(6) with a
              positive integer weight
 4. :154      ROD_ALPHA_BY_EDGES is keyed by exactly the edge counts the shells
              and the frame carry, and its alphas fall as the rod count rises
 5. :37       SHELL_BY_DETAIL satisfies the icosahedron subdivision identities
 6. :166,270-277  LOD_BREAKS ascend, the splits lie in (0, 1), FILAMENT_MIX is a
              non-decreasing cumulative ladder ending at or below 1
 7. :176-206,:92-98,:135-154  the concentric parts of the conduit, core, frame
              bead and hub are nested the way the comments describe them

Seams: none. Every probe reads module constants or calls a pure function.
"""

import pytest

from claude_sessions import cluster_spec as CS


@pytest.mark.parametrize('radius, want', [
    (-1.0, 0),
    (0.0, 0),
    (0.2199999, 0),
    (0.22, 1),
    (0.6999999, 1),
    (0.70, 2),
    (1.6, 2),
])
def test_the_level_of_detail_switches_exactly_at_each_break(radius, want):
    assert CS.lod_for(radius) == want


def test_a_seed_lands_in_the_family_whose_cumulative_weight_it_falls_under():
    total = sum(w for w, _n, _r in CS.PALETTE_FAMILIES)
    assert total == 22
    edges = [('violet', 8.5), ('blend', 9.5), ('cyan', 12.5),
             ('magenta', 15.5), ('gold', 17.5), ('green', 20.5)]
    for name, slot in edges:
        assert CS.family_for(slot / total)[0] == name
    assert CS.family_for(0.0)[0] == 'violet'
    assert CS.family_for(0.999999)[0] == 'green'


def test_a_family_is_a_pure_function_of_its_seed():
    assert CS.family_for(0.42) == CS.family_for(0.42)
    assert CS.family_for(0.42) == CS.family_for(0.42 + 1.0)


@pytest.mark.parametrize('weight, name, roles', CS.PALETTE_FAMILIES)
def test_every_family_is_a_chord_of_four_distinct_roles(weight, name, roles):
    assert isinstance(weight, int) and weight > 0, name
    assert len(roles) == 4 and len(set(roles)) == 4, name
    assert all(isinstance(r, int) and 0 <= r < len(CS.ROLE_UNIFORMS)
               for r in roles), name


def test_the_rod_alpha_table_is_keyed_by_the_edge_counts_the_shells_carry():
    edge_counts = {e for _v, e in CS.SHELL_BY_DETAIL.values()}
    assert set(CS.ROD_ALPHA_BY_EDGES) == edge_counts | {CS.FRAME_EDGES}
    by_edges = sorted(CS.ROD_ALPHA_BY_EDGES.items())
    alphas = [a for _e, a in by_edges]
    assert all(0 < a <= 1 for a in alphas)
    assert alphas == sorted(alphas, reverse=True)


def test_the_shell_table_is_an_icosahedron_subdivided_by_its_detail():
    for detail, (verts, edges) in CS.SHELL_BY_DETAIL.items():
        faces = 20 * 4 ** detail
        assert verts == 10 * 4 ** detail + 2, detail
        assert edges == 30 * 4 ** detail, detail
        assert verts - edges + faces == 2, detail


def test_the_breaks_ascend_and_the_splits_are_fractions():
    lo, hi = CS.LOD_BREAKS
    assert 0 < lo < hi
    assert 0 < CS.SHELL_SPLIT < 1 and 0 < CS.WEB_SPLIT < 1
    assert 0 < CS.MOTE_GOLD < 1 and 0 < CS.MOTE_WHITE < 1
    mix = CS.FILAMENT_MIX
    assert list(mix) == sorted(mix)
    assert 0 < mix[0] and mix[-1] <= 1


def test_each_nested_part_sits_inside_the_one_that_wraps_it():
    assert CS.SEED_R < CS.CORE_R < CS.CORE_ENERGY_R < CS.CORE_SHELL_R
    assert CS.FRAME_CORE_HALF < CS.FRAME_HALF
    assert CS.FRAME_BEAD_HOT < CS.FRAME_BEAD_ENERGY < CS.FRAME_BEAD_R
    assert CS.HUB_HOT < CS.HUB_ENERGY < CS.HUB_GLASS < CS.HUB_HOUSING
    assert CS.CONDUIT_CORE < CS.CONDUIT_GLASS < CS.CONDUIT_HOUSING
    assert CS.CONDUIT_RAIL_OFFSET < CS.CONDUIT_HOUSING
    assert 0 < CS.CONDUIT_CLAMP < CS.CONDUIT_REACH < 1
