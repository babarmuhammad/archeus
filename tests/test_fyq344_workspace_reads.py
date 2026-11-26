from claude_sessions import workspace


class _TrackedFile:
    def __init__(self, text):
        self.text = text
        self.closed = False

    def read(self):
        return self.text

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.closed = True


def test_gather_live_closes_the_global_memory_files(monkeypatch, tmp_path):
    md = tmp_path / 'global.md'
    md.write_text('memory', encoding='utf-8')
    files = []

    def fake_open(path, *args, **kwargs):
        f = _TrackedFile('memory')
        files.append(f)
        return f

    monkeypatch.setattr(workspace, '_global_md_paths', lambda: [('global', str(md))])
    monkeypatch.setattr(workspace, 'open', fake_open, raising=False)

    workspace._gather_live(str(tmp_path), str(tmp_path))

    assert files and all(f.closed for f in files)
