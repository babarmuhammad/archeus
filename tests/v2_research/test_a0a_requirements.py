"""tools/v2_research/requirements-a0a.txt: every pin is a version the repo names; every unpinned line says UNKNOWN."""
import pathlib

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_REQ = _ROOT / "tools" / "v2_research" / "requirements-a0a.txt"
_NAMED = ("docs/research/2026-12-v2-a0a-survey.md", "docs/research/2026-12-v2-licence-register.md")


def _lines():
    return [ln.strip() for ln in _REQ.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]


def test_every_pin_is_a_version_named_in_the_repo():
    named = "\n".join((_ROOT / f).read_text(encoding="utf-8") for f in _NAMED)
    pins = [ln for ln in _lines() if "==" in ln]
    assert {p.split("==")[0] for p in pins} == {"faster-whisper", "ctranslate2"}
    for ln in pins:
        version = ln.split("==")[1].split()[0]
        assert version in named, ln


def test_every_unpinned_line_says_unknown():
    for ln in _lines():
        if "==" not in ln:
            assert "UNKNOWN" in ln, ln
