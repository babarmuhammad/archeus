"""fyq920 / T-3240: Device.host_label gets the one-line check on new writes only.

A stored row with a control character in host_label must keep loading (owner rule, same as
the length caps: a stored row is never refused on read).
"""

import json

import pytest

from archeus.core.domain import entities, ids
from archeus.infra.db import rows


def _device(**over):
    values = dict(id=ids.new_id('device'), principal_id=ids.new_id('principal'),
                  name='phone', platform='desktop')
    values.update(over)
    return entities.Device(**values)


def test_a_host_label_with_an_escape_sequence_is_refused():
    with pytest.raises(ValueError, match='control character'):
        _device(host_label='lab' + chr(27) + '[2J')


def test_a_host_label_with_a_line_break_is_refused():
    with pytest.raises(ValueError, match='control character'):
        _device(host_label='two\nlines')


def test_a_device_without_a_host_label_is_accepted():
    assert _device().host_label is None


def test_a_plain_host_label_is_accepted():
    assert _device(host_label='Office laptop').host_label == 'Office laptop'


def test_a_stored_device_with_an_escape_in_host_label_still_loads():
    data = _device().to_dict()
    data['host_label'] = 'lab' + chr(27) + '[2J'
    record = {'body': json.dumps(data), 'version': 1, 'created_at': '', 'updated_at': '',
              'created_by': '', 'updated_by': ''}
    assert rows.decode(entities.Device, record).entity.host_label == 'lab' + chr(27) + '[2J'
