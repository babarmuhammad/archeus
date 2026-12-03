"""fyq554: a sitemap <loc> written with the default :443 port is submitted under the bare host."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))

import pytest  # noqa: E402

import indexnow  # noqa: E402


@pytest.mark.xfail(strict=True, reason='contradicts test_fyq385_rows f10a, which keeps a default-port URL as written; owner choice Q-R60-INDEXNOW')
def test_port_443_url_is_submitted_as_the_canonical_host_url(monkeypatch):
    xml = '<loc>https://claudectl.space:443/page</loc><loc>https://claudectl.space/other</loc>'
    monkeypatch.setattr(indexnow, '_get', lambda url: xml)
    assert indexnow.urls_for('claudectl.space') == [
        'https://claudectl.space/page', 'https://claudectl.space/other']
