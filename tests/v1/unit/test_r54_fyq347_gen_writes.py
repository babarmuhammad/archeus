"""Guard for gen_tour writes (triage r54 T-9068 F8): a failed write never truncates the
generated tour. The tour is written through a temp file and os.replace. The target is a
temp file and the failure is injected (a non-string body makes write raise)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))), 'tools'))
import gen_tour  # noqa: E402


def test_a_failed_tour_write_leaves_the_old_tour_intact(tmp_path, monkeypatch):
    target = tmp_path / 'tour.ts'
    target.write_text('old\n', encoding='utf-8')
    monkeypatch.setattr(gen_tour, 'OUT', str(target))
    monkeypatch.setattr(gen_tour, 'render', lambda: 123)

    with pytest.raises(TypeError):
        gen_tour.main([])
    assert target.read_text(encoding='utf-8') == 'old\n'
    assert not [p for p in os.listdir(tmp_path) if p.endswith('.tmp')]
