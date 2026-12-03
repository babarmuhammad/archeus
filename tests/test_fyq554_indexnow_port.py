"""fyq554: a sitemap <loc> written with the default :443 port is submitted under the bare host."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))

import indexnow  # noqa: E402


def test_port_443_url_is_submitted_as_the_canonical_host_url(monkeypatch):
    xml = '<loc>https://claudectl.space:443/page</loc><loc>https://claudectl.space/other</loc>'
    monkeypatch.setattr(indexnow, '_get', lambda url: xml)
    assert indexnow.urls_for('claudectl.space') == [
        'https://claudectl.space/page', 'https://claudectl.space/other']
