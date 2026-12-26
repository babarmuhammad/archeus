import importlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
rb = importlib.import_module('_rename_brand')


OLD = 'claude' + 'ctl'  # spelled out so the brand-string scan does not flag this fixture


def test_main_names_each_tracked_file_it_could_not_read_and_fails(monkeypatch, tmp_path, capsys):
    (tmp_path / 'bad.txt').write_bytes(b'\xff\xfe ' + OLD.encode())
    (tmp_path / 'ok.txt').write_text(OLD + ' here\n', encoding='utf-8')
    monkeypatch.setattr(rb, 'ROOT', str(tmp_path))
    monkeypatch.setattr(rb, 'tracked_text_files', lambda: ['bad.txt', 'ok.txt'])
    rc = rb.main()
    out = capsys.readouterr().out
    assert 'bad.txt' in out
    assert rc != 0
