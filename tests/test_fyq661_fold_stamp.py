"""fold_hits must stamp the fold file fresh after the rename too, not only before it
(T-2440 F6): when the pre-rename stamp fails, a concurrent fold would take it as an orphan."""
import os
import time

from claude_sessions import recall


def _ent(name):
    return {'name': name, 'summary': name, 'repo': 'r', 'module': 'm', 'type': 'fact', 'valid': True}


def test_fold_file_is_stamped_again_after_the_rename(monkeypatch, tmp_path):
    side = tmp_path / 'hits.log'
    side.write_text('alpha\n', encoding='utf-8')
    old = time.time() - 7200
    os.utime(side, (old, old))
    monkeypatch.setattr(recall, 'hits_log_path', lambda *_a: str(side))

    real_utime = os.utime
    real_replace = os.replace
    events = []

    def utime_fails_on_sidecar(path, *a, **k):
        events.append(('utime', os.fspath(path)))
        if os.fspath(path) == str(side):
            raise PermissionError('read-only sidecar')
        return real_utime(path, *a, **k)

    def spy_replace(src, dst):
        events.append(('replace', os.fspath(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(recall.os, 'utime', utime_fails_on_sidecar)
    monkeypatch.setattr(recall.os, 'replace', spy_replace)
    recall.fold_hits('p', None, {'entities': [_ent('alpha')]})

    renamed_to = [dst for kind, dst in events if kind == 'replace']
    assert renamed_to, 'the sidecar must be renamed to a fold file'
    after = events[events.index(('replace', renamed_to[0])) + 1:]
    assert ('utime', renamed_to[0]) in after, 'the fold file needs a stamp after the rename'
