"""Tests for tools/v2_research/cite_check.py: one per class, on tiny notes and sources in tmp_path."""
import importlib.util
import pathlib
import subprocess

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


def test_dated_paragraph_echo_is_not_checked(tmp_path):
    # Real pattern: a "Re-anchored <date>" paragraph quotes the old GONE cite as a bullet.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "Re-anchored 2026-12-08 (fyq1174), on base `51da536e`.\n"
                  "- MOVED: `vanish_fn()` at pkg/a.py:1 was re-anchored.\n"
                  "\n"
                  "Live `vanish_fn()` at pkg/a.py:1 stays.\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(4, "GONE")]


def test_history_cite_is_read_from_the_commit(tmp_path):
    # Real pattern (doc-audit-r69:789): `<sha>^:path:line` names a commit, not the working tree.
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                               "-c", "commit.gpgsign=false", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    (repo / "pkg").mkdir()
    (repo / "pkg" / "a.py").write_text("def make_thing():\n    pass\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "add")
    sha_add = git("rev-parse", "HEAD")
    (repo / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("commit", "-q", "-am", "drop")
    sha_drop = git("rev-parse", "HEAD")
    note = tmp_path / "note.md"
    note.write_text("Was `make_thing()` at %s:pkg/a.py:1 before.\n"
                    "Was `make_thing()` at %s^:pkg/a.py:1 before.\n" % (sha_add, sha_drop), encoding="utf-8")
    rows = cite_check.check_notes(repo, [note])
    assert [r["cls"] for r in rows] == ["OK", "OK"]


def test_negative_claim_identifier_is_not_checked(tmp_path):
    # Real pattern (pv8-skill-trust-design-note:37): a negative claim names an identifier that is absent.
    rows = _check(tmp_path, {"pkg/p.py": "def install_skill():\n    pass\n"},
                  "Neither file calls `review_gate` at pkg/p.py:1 here.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_proposed_name_is_not_checked(tmp_path):
    # Real pattern (owner-decisions-index:411 and pv2 test names): a name the note proposes is never written.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "Proposed test `test_csp_unchanged_option` at pkg/a.py:1 is not written.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_reanchored_moved_cite_becomes_reanchored(tmp_path):
    # Real pattern (pv17 and fyq1193 bullets): the old cite stays in the body, a dated paragraph names the new one.
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/a.py:2` (`make_thing`): now `pkg/a.py:30` (`def make_thing`).\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]
    assert "pkg/a.py:30" in rows[0]["detail"]


def test_reanchored_cite_with_stale_new_anchor_reports_its_class(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/a.py:2` (`make_thing`): now `pkg/a.py:5`.\n")
    assert [r["cls"] for r in rows] == ["MOVED"]
    assert "-> 30" in rows[0]["detail"]


def test_cite_the_dated_paragraphs_do_not_mention_keeps_its_class(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n",
                             "pkg/b.py": "\n" * 11 + "def other_fn():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/b.py:2` (`other_fn`): now `pkg/b.py:12`.\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "MOVED")]


def test_reanchored_cite_written_as_was_clause_becomes_reanchored(tmp_path):
    # Real pattern (pv21 and pv24 notes): the new cite is followed by "(was :<old lines>)", same file implied.
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below. "
                  "MOVED-CONFIRMED: `make_thing` at `pkg/a.py:30` (was :2).\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]


def test_negation_ends_at_a_comma(tmp_path):
    # Real probe (fyq1197 item 1): a comma closes the negated clause, the live cite after it is checked.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The old loop does not run, `vanish_fn()` at pkg/a.py:1 is live.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_negation_ends_at_so(tmp_path):
    # Real probe (fyq1197 item 1): "so" closes the negated clause.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The old loop is not in use, so `vanish_fn()` at pkg/a.py:1 is the live one.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_dated_paragraph_ends_at_a_later_bullet(tmp_path):
    # Real probe (fyq1197 item 2): a prose bullet after a dated line is a new item, not an echo.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "- Re-checked 2026-12-01: fine.\n"
                  "- The helper `vanish_fn()` moved, see pkg/a.py:1\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(2, "GONE")]


def test_ordinary_citation_check_sentence_is_checked(tmp_path):
    # Real probe (fyq1197 item 3): a dated header needs a date or a card name after its first words.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "Citation check found `vanish_fn()` at pkg/a.py:1 is gone.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_sha_cite_without_git_on_path_is_unresolved(tmp_path, monkeypatch):
    # Real probe (fyq1197 item 4): no git on PATH must give UNRESOLVED, not a FileNotFoundError.
    root = _repo(tmp_path, {"pkg/a.py": "x = 1\n"})
    note = tmp_path / "note.md"
    note.write_text("Was `make_thing()` at 1234567:pkg/a.py:1 before.\n", encoding="utf-8")
    monkeypatch.setenv("PATH", str(tmp_path))
    rows = cite_check.check_notes(root, [note])
    assert [(r["cls"], r["detail"]) for r in rows] == [("UNRESOLVED", "git not available")]


def test_to_add_does_not_hide_a_gone_name(tmp_path):
    # Residual fyq1198 item 1: "to add" marks no proposed name in the real notes, so the live cite is checked.
    rows = _check(tmp_path, {"target.py": "x = 1\n"},
                  "The way to add `gone_fn` is shown at target.py:2.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_negation_before_semicolon_does_not_cover_the_cite_after_it(tmp_path):
    # Residual fyq1198 item 2: ";" ends the negated clause, the cite in the next clause is a live claim.
    rows = _check(tmp_path, {"target.py": "x = 1\n"},
                  "Callers never pass `gone_fn`; it lives at target.py:2.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_name_in_a_closed_parenthetical_is_not_attached_to_the_next_cite(tmp_path):
    # Real pattern (owner-decisions-index:631): the ")" closing "(... no `ResourcePolicy`)" ends the name's reach.
    rows = _check(tmp_path, {"archeus/core/application/commands.py": "x = 1\n"},
                  "The range `archeus/core/execution/pressure.py:115-120` (the file has no `ResourcePolicy`); "
                  "`archeus/core/application/commands.py:1` (checked).\n")
    assert rows[-1]["cls"] == "WEAK"


def test_name_after_a_sentence_end_is_not_attached_to_the_earlier_cite(tmp_path):
    # Real pattern (pv27-resource-gate-adr-draft:58): "Guards fail closed (`pressure.py:115-120`). Per-account policy is `ResourcePolicy`".
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The helper is quoted at `pkg/a.py:1`. The call `vanish_fn()` runs late.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_name_after_a_closed_parenthetical_is_not_attached_to_the_earlier_cite(tmp_path):
    # Real pattern (pv13-readiness-checklist:15): "(quoted in `path:11`)." closes the cite's parenthetical.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "Quoted in full (see `pkg/a.py:1`). The proof uses `vanish_fn()` here.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_name_before_a_semicolon_and_another_cite_is_not_attached_to_the_later_cite(tmp_path):
    # Real pattern (pv23-state-vocabulary-design-note:181): a bare `:1188` cite owns the name, the path cite is next.
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The digest `vanish_fn()` (`:1188`); the body is at `pkg/a.py:1`.\n")
    assert [r["cls"] for r in rows] == ["WEAK"]


def test_name_before_another_cite_is_not_attached_to_the_later_cite(tmp_path):
    # Real pattern (v2-a1-microphone-adr0051-paste:26): the name owns the parenthetical cite before the next cite.
    rows = _check(tmp_path, {"pkg/intent.py": "x = 1\n", "pkg/staging.py": "x = 1\n"},
                  "The pins `scrub_text` (`pkg/intent.py:1`) and launcher pins (`pkg/staging.py:1`).\n")
    assert [r["cls"] for r in rows] == ["GONE", "WEAK"]


def test_name_across_a_clause_still_confirms_ok(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "def make_thing():\n    pass\n"},
                  "The call `make_thing()` is set. The body is at `pkg/a.py:1`.\n")
    assert [r["cls"] for r in rows] == ["OK"]


def test_gone_name_inside_the_cites_own_parenthetical_stays_gone(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The body is at `pkg/a.py:1` (named `vanish_fn()`, a comma and more).\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_gone_name_across_a_comma_stays_gone(tmp_path):
    rows = _check(tmp_path, {"pkg/a.py": "x = 1\n"},
                  "The helper `vanish_fn()`, at `pkg/a.py:1`, builds it.\n")
    assert [r["cls"] for r in rows] == ["GONE"]


def test_form_feed_is_not_a_line_break(tmp_path):
    # Real pattern (r74 section 6): grep and editors count only "\n"; str.splitlines() also breaks on form feed.
    source = "\x0c\n" * 20 + "def make_thing():\n    pass\n"
    rows = _check(tmp_path, {"pkg/a.py": source},
                  "The helper `make_thing()` at pkg/a.py:21 builds it.\n")
    assert [r["cls"] for r in rows] == ["OK"]


def test_partial_path_resolves_only_when_the_suffix_is_unique(tmp_path):
    # Real pattern (r72 section 1): a cite relative to archeus/core/ or a bare basename, resolved over git ls-files.
    root = _repo(tmp_path, {"archeus/core/application/resources.py": "\n" * 689 + "def make_thing():\n    pass\n",
                            "x/util.py": "y = 1\n", "z/util.py": "y = 2\n"})
    subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(root), "add", "."], check=True)
    note = tmp_path / "note.md"
    note.write_text("The helper `make_thing()` at application/resources.py:690 builds it.\n"
                    "The helper `thing()` at util.py:1 is shared.\n", encoding="utf-8")
    rows = cite_check.check_notes(root, [note])
    assert [r["cls"] for r in rows] == ["OK", "UNRESOLVED"]


def test_backtick_before_colon_cite_is_checked(tmp_path):
    # Real pattern (fq1466-1): a cite written `path`:N has a closing backtick between the path and the colon.
    source = "\n" * 29 + "def make_thing():\n    pass\n"
    rows = _check(tmp_path, {"pkg/a.py": source},
                  "The helper `make_thing()` at `pkg/a.py`:2 builds it.\n")
    assert [r["cls"] for r in rows] == ["MOVED"]
    assert "-> 30" in rows[0]["detail"]
    rows = _check(tmp_path, {"pkg/a.py": source},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n")
    assert [r["cls"] for r in rows] == ["MOVED"]


def test_backtick_before_colon_cite_is_reanchored(tmp_path):
    # Real pattern (fyq1467 hand-back): the body cite `path`:N must match a dated "path:N" re-anchor line.
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at `pkg/a.py`:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/a.py:2` (`make_thing`): now `pkg/a.py:30` (`def make_thing`).\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]
    assert "pkg/a.py:30" in rows[0]["detail"]


def test_span_key_reads_leading_zeros_as_the_same_line(tmp_path):
    # Real pattern (F10): a body cite written `pkg/a.py:02` must meet the dated re-anchor `pkg/a.py:2`.
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:02 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/a.py:2` now `pkg/a.py:30`.\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]


def test_line_with_now_pair_and_was_clause_keeps_both(tmp_path):
    # Real pattern (F11): one dated line holds a "now" pair and a "(was :N)" clause; the pair must still count.
    rows = _check(tmp_path, {"pkg/a.py": "\n" * 29 + "def make_thing():\n    pass\n",
                             "pkg/b.py": "\n" * 8 + "def other_fn():\n    pass\n"},
                  "The helper `make_thing()` at pkg/a.py:2 builds it.\n"
                  "\n"
                  "Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. Old text kept below.\n"
                  "- MOVED: `pkg/a.py:2` now `pkg/a.py:30`; `pkg/b.py:9` (was :5).\n")
    assert [(r["line"], r["cls"]) for r in rows] == [(1, "REANCHORED")]


def test_history_git_show_is_bounded_by_a_timeout(tmp_path, monkeypatch):
    # Real pattern (X1): a hung `git show` must give UNRESOLVED within GIT_TIMEOUT_S, not block the run.
    root = _repo(tmp_path, {"pkg/a.py": "x = 1\n"})
    note = tmp_path / "note.md"
    note.write_text("Was `make_thing()` at abc1234:pkg/a.py:1 before.\n", encoding="utf-8")
    real_run = subprocess.run

    def hung_git(argv, **kwargs):
        if "show" not in argv:
            return real_run(argv, **kwargs)
        assert kwargs.get("timeout") is not None, "git show must have a timeout"
        raise subprocess.TimeoutExpired(argv, kwargs["timeout"])

    monkeypatch.setattr(cite_check.subprocess, "run", hung_git)
    rows = cite_check.check_notes(root, [note])
    assert [r["cls"] for r in rows] == ["UNRESOLVED"]


def test_sha_pinned_and_sha_less_was_keys_stay_apart(tmp_path):
    # Owner Q313 (F1/F2, card fyq1578): a sha-pinned and a sha-less re-anchor of the same span keep
    # different keys, and the later one does not shadow the earlier one. Pin only: no code change.
    lines = ["Re-anchored 2026-12-08 (fyq1197), on base `abc1234`. MOVED-CONFIRMED: `abc1234:pkg/a.py:30` (was :2).",
             "Re-anchored 2026-12-09 (fyq1198). MOVED-CONFIRMED: `pkg/a.py:40` (was :2)."]
    found = cite_check.reanchors(lines, {1, 2})
    assert set(found) == {"abc1234:pkg/a.py:2", "pkg/a.py:2"}
    assert found["abc1234:pkg/a.py:2"].group("sha") == "abc1234"
    assert found["abc1234:pkg/a.py:2"].group("first") == "30"
    assert found["pkg/a.py:2"].group("sha") is None
    assert found["pkg/a.py:2"].group("first") == "40"
