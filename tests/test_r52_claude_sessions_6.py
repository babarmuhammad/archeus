"""R52 probes for claude_sessions/store.py (project and session folder names taken
from the wire) and omniroute.py (failure classification and URL credential strip).

Every probe is a branch no test_r52 file names. The store probes use a temporary
config dir only; nothing is read from or written to the real account.
"""

import pytest

from claude_sessions import omniroute
from claude_sessions import store


@pytest.mark.parametrize('name', ['COM¹', 'nul', 'Con', 'lpt9', 'a.b', '..', '', None, 5])
def test_names_that_are_not_encoder_output_are_not_project_folders(name):
    assert store.is_encoded(name) is False


def test_a_project_folder_name_from_the_wire_must_come_from_the_encoder(tmp_path):
    with pytest.raises(ValueError):
        store.project_folder(str(tmp_path), '..')
    with pytest.raises(ValueError):
        store.project_folder(str(tmp_path), 'C--Users-x\\..')
    assert store.project_folder(str(tmp_path), 'C--Users-me-app').endswith('C--Users-me-app')


def test_a_session_id_with_a_separator_is_refused_before_any_path_is_built(tmp_path):
    with pytest.raises(ValueError):
        store.session_file(str(tmp_path), 'C--Users-me-app', 'a/b')
    with pytest.raises(ValueError):
        store.session_file(str(tmp_path), 'C--Users-me-app', '..')


@pytest.mark.parametrize('detail, want', [
    ('HTTP 401: Unauthorized', 'auth'),
    ('connection refused', 'error'),
    (None, 'error'),
    ('HTTP 429: rate limit', 'limited'),
    ('HTTP 410: gone', 'gone'),
])
def test_failure_text_maps_to_one_verdict(detail, want):
    assert omniroute.classify_failure(detail) == want


def test_an_empty_base_url_stays_empty_after_the_credential_strip():
    assert omniroute._without_userinfo('') == ''
    assert omniroute._without_userinfo(None) == ''
