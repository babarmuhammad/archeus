"""An empty login folder is the harness's own login, so it is one account (ADR-0048): a second
one is refused, as a repeated folder is."""
import pytest

from archeus.core.application import resources
from v1.integration.test_routing import Rig


@pytest.fixture
def r(db):
    return Rig(db)


def _register(r, label, home_ref=None):
    return r.do(resources.register_account, who=r.user, harness_id='fake', label=label,
                auth_kind='api_key', home_ref=home_ref)['id']


def test_a_second_account_on_the_default_login_is_refused(r):
    first = _register(r, 'Main')
    with pytest.raises(ValueError, match='already registered as account %s' % first):
        _register(r, 'Again')


def test_a_folder_of_its_own_makes_another_account(r, tmp_path):
    _register(r, 'Main')
    _register(r, 'Work', str(tmp_path / 'work'))
