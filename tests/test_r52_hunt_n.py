"""Strict xfail probes for the r52 hunt N (claude_sessions files the T-2228 review could not read).

Each probe pins the behaviour a fix must produce. The marker is strict: a probe
that starts passing means the defect is gone and the marker must go with it.
"""

import json
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import config, hooks, render, skills  # noqa: E402

_ESC = chr(27)
_BEL = chr(7)


def _osc52_payload():
    # a clipboard write (OSC 52) carried in a file's text: the terminal copies it
    return _ESC + ']52;c;' + 'ZWNobyBwd25lZAo=' + _BEL


@pytest.mark.xfail(strict=True, reason=(
    "render.sep_line runs the label through trunc without sgr_safe, so an OSC 52 "
    "escape from a SKILL.md description reaches the frame unchanged"))
def test_skill_detail_keeps_terminal_escapes_out_of_the_frame(tmp_path):
    skill_dir = tmp_path / 'probe-skill'
    skill_dir.mkdir()
    (skill_dir / 'SKILL.md').write_text(
        '---\nname: probe\ndescription: ' + _osc52_payload() + 'looks harmless\n---\nbody\n',
        encoding='utf-8')
    meta, _body = skills.parse_skill(str(skill_dir))
    # the same label _skill_detail builds for its Description row, shown by ui.menu
    line = render.sep_line(
        f"Description :  {render.trunc(meta.get('description', ''), config.W - 18)}")
    assert _ESC not in line


@pytest.mark.xfail(strict=True, reason=(
    "hooks._labels calls dict() on the hand-edited hook_labels list, which raises "
    "ValueError, so the hooks screen cannot draw a single hook row"))
def test_hook_label_survives_a_list_where_a_map_belongs(tmp_path, monkeypatch):
    path = tmp_path / 'archeus.json'
    path.write_text(json.dumps({'hook_labels': ['not', 'a', 'map']}), encoding='utf-8')
    monkeypatch.setattr(config, 'settings_file', str(path))
    entry = {'hooks': [{'type': 'command', 'command': 'echo hi'}]}
    assert hooks._hook_label(entry, 'Stop')


@pytest.mark.xfail(strict=True, reason=(
    "archeus.json read-modify-write has no lock across load and save: the hook label "
    "save writes back a copy read before the hidden-project save, so the hidden flag is lost"))
def test_concurrent_archeus_json_edits_keep_both(tmp_path, monkeypatch):
    path = tmp_path / 'archeus.json'
    path.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(config, 'settings_file', str(path))
    loaded, proceed = threading.Event(), threading.Event()
    real_load = config.load_settings

    def paused_load():
        s = real_load()
        if threading.current_thread().name == 'labeller':
            loaded.set()
            proceed.wait(5)
        return s

    monkeypatch.setattr(config, 'load_settings', paused_load)
    t = threading.Thread(target=hooks.set_label, args=('Stop', ['echo hi']),
                         kwargs={'name': 'mine'}, name='labeller')
    t.start()
    assert loaded.wait(5)
    config.set_project_hidden('enc-a', True)
    proceed.set()
    t.join(5)
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert saved.get('project_defaults', {}).get('enc-a', {}).get('hidden') is True
    assert saved.get('hook_labels')
