import pytest

from archeus.core.application import resources
from archeus.core.domain.actions import Action


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by test_fyq431_rows; an empty windows map '
                   'should fall back to the last good snapshot')
def test_an_empty_windows_feed_reading_is_refused():
    assert resources._feed_reading_ok({'observed_at': 1_700_000_000, 'windows': {},
                                       'source': 's'}) is False


@pytest.mark.xfail(strict=True, reason='OWNER: Action.paths skips the check_glob rules that '
                   'add_dirs and rule patterns get')
def test_an_action_path_that_leaves_the_workspace_is_refused():
    with pytest.raises(ValueError):
        Action(action_class='read', target='cat', argv=('cat', 'x'), paths=('../secrets/token',))
