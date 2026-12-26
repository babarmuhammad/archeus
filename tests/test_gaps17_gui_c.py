"""Gap tests for gui's motion, surface, brightness and stage-tier helpers.

Pure functions of a settings dict: each test passes a plain dict and never
loads settings. Stage tiers are checked against themes.STAGE_TIERS.
"""
import copy

from claude_sessions import gui, themes


def test_stage_tier_motion_off_wins():
    assert gui._stage_tier({'motion': 'off', 'stage': 'cinematic'}) == 'off'


def test_stage_tier_legacy_motion_off_wins():
    assert gui._stage_tier({'theme_motion': 'off', 'stage': 'cinematic'}) == 'off'


def test_stage_tier_defaults_to_lite():
    assert gui._stage_tier({}) == 'lite'
    assert gui._stage_tier({'stage': 'bogus'}) == 'lite'
    assert gui._stage_tier({'stage': None}) == 'lite'


def test_stage_tier_passthrough():
    for tier in themes.STAGE_TIERS:
        assert gui._stage_tier({'stage': tier}) == tier
    assert gui._stage_tier({'motion': 'subtle', 'stage': 'cinematic'}) == 'cinematic'


def test_motion_explicit_beats_legacy():
    assert gui._motion_level({'motion': 'subtle', 'theme_motion': 'off'}) == 'subtle'
    assert gui._motion_level({'motion': 'full', 'theme_motion_scope': 'off'}) == 'full'


def test_motion_invalid_explicit_falls_through():
    assert gui._motion_level({'motion': 'bogus', 'theme_motion': 'off'}) == 'off'
    assert gui._motion_level({'motion': 'bogus'}) == 'full'


def test_motion_legacy_off_switches():
    assert gui._motion_level({'theme_motion': 'off'}) == 'off'
    assert gui._motion_level({'theme_motion_scope': 'off'}) == 'off'


def test_motion_legacy_panels_and_default():
    assert gui._motion_level({'theme_motion_scope': 'panels'}) == 'subtle'
    assert gui._motion_level({}) == 'full'
    assert gui._motion_level({'theme_motion': 'on'}) == 'full'


def test_surface_clamps_and_coerces():
    cases = {None: 0, 0: 0, -5: 0, 'abc': 0, 1: 40, 39: 40, 40: 40,
             55: 55, '55': 55, 100: 100, 101: 100, 500: 100}
    for raw, want in cases.items():
        assert gui._surface({'surface': raw}) == want, raw
    assert gui._surface({}) == 0


def test_brightness_clamps_and_coerces():
    cases = {None: 0, 0: 0, 'abc': 0, 1: 40, 39: 40, 40: 40,
             150: 150, '150': 150, 220: 220, 221: 220, 999: 220}
    for raw, want in cases.items():
        assert gui._brightness({'brightness': raw}) == want, raw
    assert gui._brightness({}) == 0


def test_brightness_100_is_identity():
    for v in range(40, 221):
        assert gui._brightness({'brightness': v}) == v


def test_motion_helpers_do_not_mutate_settings():
    s = {'motion': 'subtle', 'theme_motion': 'off', 'theme_motion_scope': 'panels',
         'stage': 'cinematic', 'surface': 55, 'brightness': 500}
    legacy = {'theme_motion': 'off', 'theme_motion_scope': 'panels'}
    before, before_legacy = copy.deepcopy(s), copy.deepcopy(legacy)

    for d in (s, legacy):
        gui._motion_level(d)
        gui._stage_tier(d)
        gui._surface(d)
        gui._brightness(d)

    assert s == before
    assert legacy == before_legacy
