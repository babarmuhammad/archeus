"""T-3413 (T-2717 F8, r71): cite_check must cap the size of a target file it reads.

A tracked file of about 5 MiB under the repository root, cited as `pkg/big.txt:12`, must not be read
in full and kept in the run cache. `target_lines` returns (None, None, reason) with a reason that
names the byte limit, and the resolved path never enters the cache. A file at or below
`MAX_TARGET_BYTES` still returns its lines and is cached. The cap is taken from `stat().st_size`
before the read, so an oversized file is never read at all: the spy test below fails if the size
check is removed, or if it is moved to after the read.
"""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "qwen3413_cite_check", ROOT / "tools" / "v2_research" / "cite_check.py")
cite_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cite_check)

LIMIT = 4 * 1024 * 1024
LINE = b"y = 0\n"


def _repo(tmp_path, rel, data):
    root = tmp_path / "repo"
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return root


def _match(rel, first=12):
    text = "The helper `make_thing()` at %s:%d builds it.\n" % (rel, first)
    match = cite_check.CITE.search(text)
    assert match is not None, "the cite itself must parse"
    assert match.group("path") == rel
    return match


def _spy(monkeypatch):
    reads = []
    real = pathlib.Path.open

    # fyq1582: the target is read through a bounded open (MAX+1 bytes), not read_bytes
    def recording(self, *a, **k):
        reads.append(str(self))
        return real(self, *a, **k)

    monkeypatch.setattr(pathlib.Path, "open", recording)
    return reads


def test_limit_is_a_module_constant_of_four_mebibytes():
    assert cite_check.MAX_TARGET_BYTES == LIMIT


def test_oversized_target_is_refused_with_the_limit_in_the_reason(tmp_path):
    root = _repo(tmp_path, "pkg/big.txt", LINE * (5 * 1024 * 1024 // len(LINE)))
    assert (root / "pkg/big.txt").stat().st_size > LIMIT
    cache = {}
    lines, via, reason = cite_check.target_lines(root, _match("pkg/big.txt"), cache)
    assert lines is None and via is None
    assert reason is not None and str(cite_check.MAX_TARGET_BYTES) in reason
    assert cache == {}
    assert str((root / "pkg/big.txt").resolve()) not in cache


def test_target_one_byte_over_the_cap_is_refused(tmp_path):
    root = _repo(tmp_path, "pkg/edge.txt", b"a" * LIMIT + b"\n")
    cache = {}
    lines, via, reason = cite_check.target_lines(root, _match("pkg/edge.txt"), cache)
    assert lines is None and via is None
    assert str(cite_check.MAX_TARGET_BYTES) in reason
    assert cache == {}


def test_target_exactly_at_the_cap_is_still_read(tmp_path):
    root = _repo(tmp_path, "pkg/edge.txt", b"a" * (LIMIT - 1) + b"\n")
    assert (root / "pkg/edge.txt").stat().st_size == LIMIT
    cache = {}
    lines, via, reason = cite_check.target_lines(root, _match("pkg/edge.txt"), cache)
    assert via is None and reason is None
    assert lines == ["a" * (LIMIT - 1)]


def test_small_target_still_returns_its_lines_and_is_cached(tmp_path, monkeypatch):
    root = _repo(tmp_path, "pkg/small.txt", LINE * 20)
    reads = _spy(monkeypatch)
    cache = {}
    lines, via, reason = cite_check.target_lines(root, _match("pkg/small.txt"), cache)
    assert via is None and reason is None
    assert len(lines) == 20 and lines[11] == "y = 0"
    assert reads == [str(root / "pkg/small.txt")]
    assert cache[str((root / "pkg/small.txt").resolve())] == lines


def test_oversized_target_is_measured_by_stat_and_never_read(tmp_path, monkeypatch):
    root = _repo(tmp_path, "pkg/big.txt", b"a" * (LIMIT + 1024))
    reads = _spy(monkeypatch)
    lines, via, reason = cite_check.target_lines(root, _match("pkg/big.txt"), {})
    assert lines is None and via is None and reason is not None
    assert reads == []


def test_check_notes_reports_an_oversized_cite_as_unresolved(tmp_path):
    root = _repo(tmp_path, "pkg/big.txt", LINE * (5 * 1024 * 1024 // len(LINE)))
    note = tmp_path / "note.md"
    note.write_text("The helper `make_thing()` at pkg/big.txt:12 builds it.\n", encoding="utf-8")
    rows = cite_check.check_notes(root, [note])
    assert [row["cls"] for row in rows] == ["UNRESOLVED"]
    assert str(cite_check.MAX_TARGET_BYTES) in rows[0]["detail"]
