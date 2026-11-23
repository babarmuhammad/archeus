from types import SimpleNamespace

import pytest

from archeus.api import routes


@pytest.mark.xfail(strict=True, reason='_device builds the user_device ref from the principal id, not the device id')
def test_device_ref_is_the_requesting_device():
    req = SimpleNamespace(principal={'principal_id': 'usr_1', 'device_id': 'dvc_1'})
    assert routes._device(req).id == 'dvc_1'
