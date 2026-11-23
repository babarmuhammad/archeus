from types import SimpleNamespace

from archeus.api import routes


def test_device_ref_is_the_requesting_device():
    req = SimpleNamespace(principal={'principal_id': 'usr_1', 'device_id': 'dvc_1'})
    assert routes._device(req).id == 'dvc_1'
