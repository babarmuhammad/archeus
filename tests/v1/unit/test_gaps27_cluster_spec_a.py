"""T-1807 — gap probes for claude_sessions/cluster_spec.py.

Probes for branches no existing test pins (test_gaps21, test_gaps24,
test_cluster_parity, test_stage and test_connections were read first):

 1. :293        family_for on a negative seed reads the fractional part with
                int() truncation, so every seed in (-1, 0) lands in violet
                (strict xfail: defect)
 2. :286-293    family_for on non-finite seeds raises rather than picking a
                family silently
 3. :286-293    family_for on a wrong type raises rather than returning a family
 4. :293-299    family_for returns the (name, roles) row of the family its seed
                falls in, at each family's midpoint
 5. :286-299    an ascending seed sweep visits the families in table order, each
                as one contiguous block
 6. :293        family_for is periodic on dyadic seeds in [0, 1) shifted by
                whole numbers, which the fractional-part reading promises
 7. :280-283,:37  lod_for takes integer radii, and its level is a valid index
                into SHELL_BY_DETAIL across a sweep
 8. :54-106     each size constant is a finite positive fraction of R, and the
                junction radius is between 2.5x and 4x its frame tube (:102-105,
                :130-135)
 9. whole file  the spec file has no BOM and no CR bytes (the generator imports
                the module, but the front-end copies are read back as text)

Seams: none. Every probe reads module constants, calls a pure function or
reads the module's own source bytes (read only, under the repository).
"""

import math
from pathlib import Path

import pytest

from claude_sessions import cluster_spec as CS


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason='defect: claude_sessions/cluster_spec.py:293 '
           'seed - int(seed) truncates toward zero, so a negative seed keeps a '
           'negative fraction and every seed in (-1, 0) is read as violet')
def test_a_negative_seed_is_read_by_its_fractional_part_like_its_wrap():
    assert CS.family_for(-0.42) == CS.family_for(0.58)


@pytest.mark.parametrize('seed', [float('nan'), float('inf'), float('-inf')])
def test_a_non_finite_seed_raises_instead_of_picking_a_family(seed):
    with pytest.raises((ValueError, OverflowError)):
        CS.family_for(seed)


@pytest.mark.parametrize('bad', [None, '0.5', [0.5]])
def test_a_wrong_type_seed_raises_instead_of_picking_a_family(bad):
    with pytest.raises((TypeError, ValueError)):
        CS.family_for(bad)


def test_a_midpoint_seed_returns_the_name_and_roles_of_its_own_row():
    total = sum(w for w, _n, _r in CS.PALETTE_FAMILIES)
    start = 0
    for weight, name, roles in CS.PALETTE_FAMILIES:
        mid = (start + weight / 2) / total
        assert CS.family_for(mid) == (name, roles), name
        start += weight


def test_an_ascending_seed_sweep_visits_the_families_in_table_order_once_each():
    grid = [(k + 0.5) / 2200 for k in range(2200)]
    runs = []
    for seed in grid:
        name = CS.family_for(seed)[0]
        if not runs or runs[-1] != name:
            runs.append(name)
    assert runs == [name for _w, name, _r in CS.PALETTE_FAMILIES]


def test_a_dyadic_seed_is_periodic_under_whole_number_shifts():
    for k in range(64):
        seed = k / 64
        for shift in (1, 7, 1000):
            assert CS.family_for(seed + shift) == CS.family_for(seed), (seed, shift)


def test_lod_takes_integer_radii_and_its_level_indexes_the_shell_table():
    assert CS.lod_for(0) == 0
    assert CS.lod_for(1) == 2
    for i in range(-20, 200):
        level = CS.lod_for(i / 100)
        assert isinstance(CS.SHELL_BY_DETAIL[level], tuple)
    assert sorted(CS.SHELL_BY_DETAIL) == [0, 1, 2]


def test_every_size_constant_is_a_finite_positive_fraction_of_the_hull():
    sizes = [
        CS.SHELL_ROD_HALF, CS.SPOKE_HALF, CS.WEB_ROD_HALF, CS.SHELL_BEAD_R,
        CS.CORE_R, CS.SEED_R, CS.CORE_ENERGY_R, CS.CORE_SHELL_R,
        CS.FRAME_HALF, CS.FRAME_CORE_HALF, CS.FRAME_BEAD_R,
        CS.FRAME_BEAD_HOT, CS.FRAME_BEAD_ENERGY,
    ]
    for value in sizes:
        assert math.isfinite(value) and 0 < value < 1, value


def test_a_junction_is_between_two_and_a_half_and_four_times_its_frame_tube():
    ratio = CS.FRAME_BEAD_R / CS.FRAME_HALF
    assert 2.5 < ratio < 4.0, ratio


def test_the_spec_file_is_plain_lf_utf8_without_a_bom():
    raw = Path(CS.__file__).read_bytes()
    assert not raw.startswith(b'\xef\xbb\xbf')
    assert b'\r' not in raw
    raw.decode('utf-8')
