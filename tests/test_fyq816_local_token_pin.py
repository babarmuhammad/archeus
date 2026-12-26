import pytest

from archeus.infra import discovery


@pytest.mark.xfail(strict=True, reason='OWNER: pinned by test_gaps27_infra_discovery_paths_b '
                   '(a directory at the token path reads as absent); needs an owner ruling')
def test_an_unreadable_local_token_file_is_an_error_not_no_token(tmp_path, monkeypatch):
    path = tmp_path / 'token'
    path.mkdir()
    monkeypatch.setattr(discovery, 'local_token_path', lambda: str(path))
    with pytest.raises(OSError):
        discovery.read_local_token()
