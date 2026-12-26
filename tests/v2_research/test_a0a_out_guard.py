"""a0a_bench.py refuses to replace an existing --out / --endpoint-out file without --overwrite. Temp files only."""
import importlib.util
import pathlib

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench_out_guard", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)


@pytest.mark.parametrize("flag", ["--out", "--endpoint-out"])
def test_existing_out_file_is_refused_without_overwrite(tmp_path, flag):
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("", encoding="utf-8")
    out = tmp_path / "out.jsonl"
    out.write_text("PREVIOUS RUN\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        bench.main(["--manifest", str(manifest), "--engine", "faster-whisper", flag, str(out)])
    assert out.read_text(encoding="utf-8") == "PREVIOUS RUN\n"


def test_existing_out_file_is_replaced_with_overwrite(tmp_path):
    manifest = tmp_path / "m.jsonl"
    manifest.write_text("", encoding="utf-8")
    out = tmp_path / "out.jsonl"
    out.write_text("PREVIOUS RUN\n", encoding="utf-8")
    assert bench.main(["--manifest", str(manifest), "--engine", "faster-whisper", "--out", str(out), "--overwrite"]) == 0
    assert "PREVIOUS RUN" not in out.read_text(encoding="utf-8")
