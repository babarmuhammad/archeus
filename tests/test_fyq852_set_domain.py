import importlib
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
SD = importlib.import_module('set_domain')


def test_rewrite_never_opens_a_tracked_file_for_writing_in_place(monkeypatch, tmp_path):
    (tmp_path / 'a.txt').write_bytes(b'see old.host\n')
    monkeypatch.setattr(SD, 'ROOT', str(tmp_path))
    monkeypatch.setattr(SD, 'SKIP', set())
    monkeypatch.setattr(SD, 'tracked_text_files', lambda: ['a.txt'])
    opened = []
    real_open = io.open

    def spy(file, mode='r', *a, **k):
        opened.append((file, mode))
        return real_open(file, mode, *a, **k)

    monkeypatch.setattr(SD.io, 'open', spy)
    assert SD.rewrite('new.example', old_host='old.host') == ['a.txt']
    assert (tmp_path / 'a.txt').read_bytes() == b'see new.example\n'
    target = os.path.abspath(str(tmp_path / 'a.txt'))
    assert not [m for f, m in opened
                if 'w' in m and isinstance(f, str) and os.path.abspath(f) == target]
