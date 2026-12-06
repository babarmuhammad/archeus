import pathlib
import uuid

import pytest

from tools.pv20_mxc import fixtures

FIXTURE = str(uuid.UUID(int=714))


def test_marker_is_not_written_before_the_directory_tree(tmp_path, monkeypatch):
    real_mkdir = pathlib.Path.mkdir

    def failing_mkdir(self, *args, **kwargs):
        if self.name == 'evidence':
            raise OSError('disk full')
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, 'mkdir', failing_mkdir)
    with pytest.raises(OSError):
        fixtures.create_root(str(tmp_path), FIXTURE)
    assert not (tmp_path / FIXTURE / '.pv20-created').exists()
