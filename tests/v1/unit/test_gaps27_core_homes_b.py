"""T-2178 probes for archeus/core/homes.py: spellings, nesting order, 8.3 names under
path keys, POSIX file URLs, lone surrogates, non-ASCII and very long text.

Pins (passing) cover behaviour that is right today and untested elsewhere:
  test_a_posix_home_with_a_trailing_separator_is_the_same_home ........ homes.py:59,173
  test_inner_home_registered_first_is_replaced_whole ................. homes.py:117-119,198
  test_a_non_ascii_home_matches_backslash_and_file_url_spellings ..... homes.py:84,177
  test_non_ascii_text_around_a_home_is_kept_byte_for_byte ............ homes.py:26,193-200
  test_a_very_long_text_is_scrubbed_in_full .......................... homes.py:193-200
  test_cut_safe_at_every_cut_never_leaves_a_home_prefix .............. homes.py:203-213
  test_an_msys_like_segment_inside_a_url_is_not_a_home ............... homes.py:56-58,26
Defects (strict xfail, each fails at its assert):
  test_a_posix_file_url_with_localhost_host_leaks_the_home ........... homes.py:160
  test_a_posix_triple_slash_file_url_keeps_the_scheme_and_eats_the_slashes  homes.py:160
  test_an_outer_home_registered_first_leaves_the_inner_home_name ..... homes.py:117-119,198
  test_public_value_nulls_an_eight_dot_three_home_under_a_path_key ... homes.py:120-121,231
  test_homes_construction_survives_a_lone_surrogate_in_a_registered_home  homes.py:84
"""

import pytest

from archeus.core import homes as H

W = 'C:/' + 'Users/' + 'probe'
P = '/' + 'home/' + 'probe/.claude'


def _no_short(_p):
    return None


def _shorts_for_probe(p):
    return {'c:/users/probe': 'C:/Users/PROBE~1'}.get(p.lower())


def _h(*registered, shorts=_no_short, **kw):
    return H.Homes(list(registered), shorts=shorts, **kw)


# ---------------------------------------------------------------- pins (passing)


def test_a_posix_home_with_a_trailing_separator_is_the_same_home():
    assert H.scrub_text('/home/probe/.claude/x', _h(P + '/')) == 'its home/x'


def test_inner_home_registered_first_is_replaced_whole():
    outer = W + '/.claude'
    inner = outer + '/work'
    assert H.scrub_text(inner + '/projects/x', _h(inner, outer)) == 'its home/projects/x'


def test_a_non_ascii_home_matches_backslash_and_file_url_spellings():
    home = 'C:/' + 'Users/' + 'Jos\u00e9'
    h = _h(home)
    assert H.scrub_text('C:\\Users\\Jos\u00e9\\x', h) == 'its home\\x'
    assert H.scrub_text('file:///C:/Users/Jos%C3%A9/x', h) == 'its home/x'


def test_non_ascii_text_around_a_home_is_kept_byte_for_byte():
    text = '\u00e9\u4e2d\U0001F600 ' + W + '/x \u00e9'
    assert H.scrub_text(text, _h(W)) == '\u00e9\u4e2d\U0001F600 its home/x \u00e9'
    # a letter directly before the drive makes it part of another word: left alone
    assert H.scrub_text('\u00e9' + W + '/x', _h(W)) == '\u00e9' + W + '/x'


def test_a_very_long_text_is_scrubbed_in_full():
    h = _h(W)
    big = (W + '/x ') * 50000
    assert H.scrub_text(big, h) == 'its home/x ' * 50000
    no_home = 'a' * 2000000
    assert H.scrub_text(no_home, h) == no_home


def test_cut_safe_at_every_cut_never_leaves_a_home_prefix():
    text = 'hi ' + W + '/x'
    h = _h(W)
    for n in range(len(text)):
        cut = H.cut_safe(text, h, n)
        assert text.startswith(cut)
        assert 'probe' not in H.scrub_text(cut, h)


def test_an_msys_like_segment_inside_a_url_is_not_a_home():
    url = 'https://host/c/Users/probe/a'
    assert H.scrub_text(url, _h(W, platform='win32')) == url


# ---------------------------------------------------------------- defects (strict xfail)


@pytest.mark.xfail(strict=True, reason='homes.py:160 POSIX spellings have no file: prefix, '
                   'so file://localhost/home/... leaks the home unchanged')
def test_a_posix_file_url_with_localhost_host_leaks_the_home():
    assert H.scrub_text('file://localhost/home/probe/.claude/x', _h(P)) == 'its home/x'


@pytest.mark.xfail(strict=True, reason='homes.py:160 POSIX spellings have no file: prefix, '
                   'so file:///home/... becomes file:its home/x (scheme kept, slashes eaten)')
def test_a_posix_triple_slash_file_url_keeps_the_scheme_and_eats_the_slashes():
    assert H.scrub_text('file:///home/probe/.claude/x', _h(P)) == 'its home/x'


@pytest.mark.xfail(strict=True, reason='homes.py:117-119,198 patterns run in registration '
                   'order, so an outer home listed first leaves the inner home name in place')
def test_an_outer_home_registered_first_leaves_the_inner_home_name():
    outer = W + '/.claude'
    inner = outer + '/work'
    assert H.scrub_text(inner + '/projects/x', _h(outer, inner)) == 'its home/projects/x'


@pytest.mark.xfail(strict=True, reason='homes.py:120-121,231 norms omit 8.3 spellings, so a '
                   '8.3 home under a path key is returned raw while scrub_text replaces it')
def test_public_value_nulls_an_eight_dot_three_home_under_a_path_key():
    h = _h(W, shorts=_shorts_for_probe)
    assert H.public_value({'home': 'C:/Users/PROBE~1'}, h, path_keys=('home',)) == {'home': None}


@pytest.mark.xfail(strict=True, reason='homes.py:84 quote() raises UnicodeEncodeError on a lone '
                   'surrogate in a registered home, so Homes() crashes')
def test_homes_construction_survives_a_lone_surrogate_in_a_registered_home():
    err, built = None, None
    try:
        built = _h(W + '\ud800')
    except Exception as e:  # noqa: BLE001 - the failure is the assert below
        err = e
    assert err is None, repr(err)
    assert isinstance(built, H.Homes)
