import os

import pytest

from archeus.harnesses import hook


def test_failed_request_write_leaves_no_part_file(tmp_path, monkeypatch):
    box = str(tmp_path / 'box')

    def boom(*args, **kwargs):
        raise OSError('disk full')

    monkeypatch.setattr(hook.json, 'dump', boom)
    with pytest.raises(OSError):
        hook._reserve(box, {'a': 1})
    assert not [n for n in os.listdir(box) if n.endswith('.req.part')]
