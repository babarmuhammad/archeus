"""T-2164 (P20): gaps in `archeus/core/application/attention.py`, `live.py` and
`public.py` that the existing unit suites do not reach.

Tests:
- test_two_spellings_of_one_home_as_keys_keep_both_values  (public.py:20-22) xfail: keys scrubbed to one handle overwrite each other
- test_keys_that_scrub_apart_all_survive                    (public.py:20-22) pin
- test_a_root_list_of_paths_projects_each_item              (public.py:23-27) pin
- test_an_authored_empty_tuple_stays_a_tuple                (public.py:25-26) pin

The one defect here is a real-caller shape: `system_value` is what `public_output`
(GET executions output, public.py:65-68) runs over adapter event payloads, so a
dict-valued field keyed by a home path reaches it as-is. The other probes in the
three modules were read against their callers and are already pinned by
test_gaps_core_application_{attention,live,public}.py, so they are not repeated here.

Same seams as the neighbouring public tests: `Homes` built with path_flavour='windows',
no database, no clock, no process, no network.
"""

import pytest

from archeus.core.application.public import system_value
from archeus.core.homes import Homes

HOME = 'C:/T736/Work-Claude'
#: the same home spelled with backslashes: a second key a real harness can emit
HOME_BACKSLASH = 'C:\\T736\\Work-Claude'


@pytest.fixture
def homes():
    return Homes([HOME], [], shorts=lambda _: None, path_flavour='windows')


@pytest.mark.xfail(strict=True, reason='public.py:20-22 two dict keys that are spellings of one '
                   'home scrub to the same handle, so the second overwrites the first and a '
                   'value is lost')
def test_two_spellings_of_one_home_as_keys_keep_both_values(homes):
    out = system_value({HOME: 1, HOME_BACKSLASH: 2}, homes)
    assert sorted(out.values()) == [1, 2]


def test_keys_that_scrub_apart_all_survive(homes):
    out = system_value({HOME + '/a': 1, 'plain': 2}, homes)
    assert out == {'its home/a': 1, 'plain': 2}


def test_a_root_list_of_paths_projects_each_item(homes):
    assert system_value([HOME, 'C:/other/x'], homes) == ['its home', 'C:/other/x']


def test_an_authored_empty_tuple_stays_a_tuple(homes):
    out = system_value({'added': {'requirements': ()}}, homes,
                       authored=(('added', 'requirements'),))
    assert out == {'added': {'requirements': ()}}
    assert isinstance(out['added']['requirements'], tuple)
