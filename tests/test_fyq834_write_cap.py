import pytest

from archeus.core.domain import entities, ids


def _legacy_device(host_label):
    token = entities.STORED.set(True)
    try:
        return entities.Device(id=ids.new_id('device'), principal_id=ids.new_id('principal'), name='laptop', platform='desktop',
                               host_label=host_label)
    finally:
        entities.STORED.reset(token)


def test_resubmitting_a_stored_over_long_host_label_is_accepted():
    stored = _legacy_device('x' * 300)
    out = entities.rebuilt(stored, host_label=stored.host_label)
    assert out.host_label == stored.host_label


def test_a_new_over_long_host_label_is_still_refused():
    stored = _legacy_device('short')
    with pytest.raises(ValueError):
        entities.rebuilt(stored, host_label='x' * 300)


def test_fyq1078_a_control_character_in_host_label_is_refused_before_the_pairing_code_is_spent():
    from archeus.api.routes import _fits
    from archeus.api.schemas import Invalid
    with pytest.raises(Invalid):
        _fits('host_label', 'Office PC\r\n')
