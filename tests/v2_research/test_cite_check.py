"""Tests for tools/v2_research/cite_check.py: one per class, on tiny notes and sources in tmp_path."""
import importlib.util
import pathlib

_TOOL = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "cite_check.py"
_spec = importlib.util.spec_from_file_location("cite_check", _TOOL)
cite_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cite_check)


def _repo(tmp_path, files):
    root = tmp_path / "repo"
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _check(tmp_path, files, note_text):
    root = _repo(tmp_path, files)
    note = tmp_path / "note.md"
    note.write_text(note_text, encoding="utf-8")
    return cite_check.check_notes(root, [note])


def test_ok_identifier_on_cited_line(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\ndef make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n")
    assert [r["cls"] for r in rows] == ["OK"]


def test_moved_definition_elsewhere_in_file(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n")
    assert [r["cls"] for r in rows] == ["MOVED"]
    assert "-> 30" in rows[0]["detail"]


def test_gone_identifier_absent_from_file(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The helper `vanish_fn()` at pkg/a.py:1 builds it.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_weak_plain_word_has_no_signal(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The `readme` file at pkg/a.py:1 is plain.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_weak_identifier_present_but_not_definition(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "value = call_it(3)\n" + "\n" * 40 + "x = 2\n"},
                  "The call `call_it()` at pkg/a.py:40 runs late.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_unresolved_when_path_does_not_exist(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The helper `thing()` at pkg/missing.py:3 is gone.\n")
    assert [r["cls"] for r in rows] == ["UNRESOLVED"]


def test_staging_case_takes_the_span_on_the_line(tmp_path):
    # Nearest backticked span (scrub_text) is absent from the file; the one on the line must win.
    staging = "\n" * 313 + "    return mxc_pins.artifact\n"
    rows = _check(tmp_path, {"pkg/staging.py": staging},
                  "The pin `mxc_pins.artifact` (old `scrub_text()` step) at pkg/staging.py:314 holds.\n")
    assert [r["cls"] for r in rows] == ["OK"]


def test_range_cite_ok_and_moved(tmp_path):
    source = "\n" * 9 + "x = 1\ndef widget_size():\n    pass\n"
    rows = _check(tmp_path, {"pkg/a.py": source},
                  "Sized by `widget_size()` at pkg/a.py:10-12 here.\n")
    assert [r["cls"] for r in rows] == ["OK"]
    rows = _check(tmp_path, {"pkg/a.py": source + "\n" * 40},
                  "Sized by `widget_size()` at pkg/a.py:40-42 here.\n")
    assert [r["cls"] for r in rows] == ["MOVED"]
    assert "-> 11" in rows[0]["detail"]


def test_main_prints_rows_and_totals_line(tmp_path, capsys):
    root = _repo(tmp_path, {"pkg/a.py": "def make_thing():\n    pass\n"})
    note = tmp_path / "note.md"
    note.write_text("`make_thing()` at pkg/a.py:1.\n`vanish_fn()` at pkg/a.py:1.\n", encoding="utf-8")
    assert cite_check.main(["--root", str(root), str(note)]) == 0
    totals = capsys.readouterr().out.strip().splitlines()[-1]
    assert "total 2" in totals
    assert "OK 1" in totals
    assert "GONE 1" in totals
    assert "UNRESOLVED 0" in totals
