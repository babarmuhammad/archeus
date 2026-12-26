from claude_sessions import versions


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


def test_clone_head_closes_the_head_file(monkeypatch, tmp_path):
    files = []

    def fake_open(path, *args, **kwargs):
        f = _TrackedFile('a' * 40 + '\n')
        files.append(f)
        return f

    monkeypatch.setattr(versions, 'open', fake_open, raising=False)

    assert versions._clone_head(str(tmp_path)) == 'a' * 12
    head_reads = [f for f in files]
    assert head_reads and all(f.closed for f in head_reads)
