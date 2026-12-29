"""fyq672: findings whose fix contradicts a pinned owner ruling. Each is a strict xfail:
it fails today on purpose and turns red (XPASS) the day the owner changes the ruling
and the code follows, so the question cannot be closed by accident.
"""

import importlib.util
import os
import zipfile

import pytest

from archeus.core.application import public
from archeus.core.homes import Homes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.xfail(strict=True, reason='owner: test_fyq385 pins a :443 own URL verbatim (2463 F1)')
def test_a_default_port_url_is_submitted_in_its_canonical_form(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        'tool_fyq672_indexnow', os.path.join(ROOT, 'tools', 'indexnow.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    xml = '<urlset><loc>https://claudectl.space:443/x</loc></urlset>'
    monkeypatch.setattr(mod, '_get', lambda url: xml)
    assert mod.urls_for('claudectl.space') == ['https://claudectl.space/x']


@pytest.mark.xfail(strict=True, reason='owner: test_fyq564 pins quiet binaries as not reported as partly (2465 F1)')
def test_an_oversized_archive_stays_visible_in_the_skill_report(tmp_path):
    from claude_sessions import skillscan
    (tmp_path / 'vendor').mkdir()
    with zipfile.ZipFile(tmp_path / 'vendor' / 'payload.zip', 'w') as z:
        z.writestr('a.txt', 'a' * (skillscan._MAX_BYTES + 10))
    findings, _stats = skillscan.scan_bundle(
        str(tmp_path), [('vendor/payload.zip', 'dest/payload.zip', 'skill')])
    assert any(f[1] == 'vendor/payload.zip' for f in findings), findings


@pytest.mark.xfail(strict=True, reason='owner: public_output calls agent text an approved scrub lane (2464 F8)')
def test_execution_output_strings_drop_an_unregistered_home(monkeypatch):
    homes = Homes([], [], shorts=lambda _: None, path_flavour='posix')
    out = {'events': [{'text': 'waiting on /home/analyst/.aws'}]}
    assert '/home/analyst' not in repr(public.public_output(out, homes))
