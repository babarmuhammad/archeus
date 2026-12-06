import pytest

from claude_sessions import brief, memory


@pytest.mark.parametrize('save', [
    lambda: brief.save_scan('p', 'f', [{'text': 'x'}]),
    lambda: brief.dismiss_scan_item('p', 'f', 'x'),
])
def test_a_scan_or_dismissal_that_is_not_saved_raises(monkeypatch, save):
    monkeypatch.setattr(memory, 'load_memory', lambda p, f: {})
    monkeypatch.setattr(memory, 'save_memory', lambda p, f, m: False)
    with pytest.raises(RuntimeError, match='not saved'):
        save()
