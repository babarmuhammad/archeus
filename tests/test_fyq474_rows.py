"""fyq474: notify argv, the stage render loop and its disposal, and the pixel ratio."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import notify, proc

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import indexnow  # noqa: E402

_STAGE = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           'claude_sessions', 'web', 'stage.js'), encoding='utf-8').read()


def _body(start, end):
    return _STAGE[_STAGE.index(start):_STAGE.index(end, _STAGE.index(start) + 1)]


# ── G105 notify ──────────────────────────────────────────────

def test_macos_notification_text_has_no_raw_line_break(monkeypatch):
    monkeypatch.setattr(proc, 'WINDOWS', False)
    monkeypatch.setattr(notify.sys, 'platform', 'darwin')
    argv = notify.command('first\nline', 'detail\r\nmore')
    assert argv[0] == 'osascript'
    assert '\n' not in argv[2] and '\r' not in argv[2], argv[2]


# ── G117 indexnow ────────────────────────────────────────────

def test_sitemap_keeps_only_plain_https_urls_on_this_host(monkeypatch):
    """Credentials, a port and a backslash-before-@ must not get a <loc> past the
    host check: the URL would go verbatim to the IndexNow endpoint."""
    locs = ['https://claudectl.space/a', 'HTTPS://CLAUDECTL.space/b',
            'https://build:Hunter2@claudectl.space/c', 'https://claudectl.space:8443/d',
            'https://evil.com\\@claudectl.space/e', 'http://claudectl.space/f']
    xml = ''.join('<loc>%s</loc>' % u for u in locs)
    monkeypatch.setattr(indexnow, '_get', lambda url: xml)
    assert indexnow.urls_for('claudectl.space') == [
        'https://claudectl.space/a', 'HTTPS://CLAUDECTL.space/b']


# ── G109 stage.js ────────────────────────────────────────────

def test_a_failed_render_takes_its_frame_job_off_the_loop():
    """_giveUp leaves _job set to the dead job, so kick() returns early and a
    later re-enable never schedules a frame."""
    giveup = _body('  _giveUp(why) {', '  _teardown() {')
    assert 'this.stop();' in giveup


def test_off_disposes_the_renderer_it_holds():
    set_tier = _body('  setTier(tier) {', '    document.documentElement.classList.remove')
    assert 'this._ren.dispose()' in set_tier


def test_a_new_composer_disposes_the_one_it_replaces():
    mk = _body('  _mkPost() {', '    const strength')
    assert 'this._post.dispose()' in mk


def test_a_skin_with_new_bloom_on_the_same_scene_rebuilds_the_composer():
    skin = _body('  setSkin(name, skin) {', '  setTier(tier) {')
    early = skin.index('if (next === this.scene && this.ok)')
    assert '_mkPost' in skin[early:]


def test_resize_passes_the_pixel_ratio_to_the_composer():
    rs = _body('  resize() {', '\n};')
    assert rs.index('this._post.setPixelRatio(') < rs.index('this._post.setSize(')


def test_pixel_ratio_setter_exists_in_the_vendored_composer():
    comp = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             'claude_sessions', 'web', 'vendor', 'postprocessing',
                             'EffectComposer.js'), encoding='utf-8').read()
    assert re.search(r'setPixelRatio\(\s*pixelRatio\s*\)', comp)
