import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    'mutate_p11', os.path.join(ROOT, 'tools', 'mutate_p11.py'))
mutate_p11 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mutate_p11)


def test_recover_keeps_a_torn_journal_instead_of_dying(tmp_path, monkeypatch):
    monkeypatch.setattr(mutate_p11, 'ROOT', str(tmp_path))
    journal = tmp_path / mutate_p11.JOURNAL
    journal.write_text('{"a.py": "orig', encoding='utf-8')
    mutate_p11._recover()
    assert journal.exists()
