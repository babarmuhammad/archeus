"""Tests for tools/v2_research/a0a_fetch.py (V2-A0a clip fetch). No network: every fetch goes through a fake opener."""
import hashlib
import importlib.util
import io
import json
import pathlib
import re
import struct
import tarfile
import zipfile

import pytest

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_FETCH = _ROOT / "tools" / "v2_research" / "a0a_fetch.py"
_MANIFEST = _ROOT / "tools" / "v2_research" / "a0a_clips.json"


def _import_fetch():
    spec = importlib.util.spec_from_file_location("a0a_fetch", _FETCH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeOpener:
    """Stands in for urllib: serves bytes by full URL and records every request."""

    def __init__(self, routes=None):
        self.routes = routes or {}
        self.requests = []

    def __call__(self, req):
        self.requests.append(req)
        if req.full_url not in self.routes:
            raise AssertionError(f"unexpected fetch {req.full_url}")
        return io.BytesIO(self.routes[req.full_url])


def _tar_gz(members):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _entry(**over):
    row = {"id": "x", "corpus": "x", "language": "en", "condition": "clean", "kind": "archive",
           "url": "https://example.invalid/x.zip", "file": "x.zip", "bytes": None,
           "licence": "CC BY 4.0", "attribution": "x", "target": "x/x.zip", "clips_wanted": 1,
           "selection": "x", "selection_status": "PROPOSED", "sha256": None, "bytes_note": "x"}
    row.update(over)
    return row


def test_manifest_loads_and_every_entry_has_licence():
    fetch = _import_fetch()
    manifest = fetch.load(_MANIFEST)
    entries = manifest["entries"]
    assert entries
    for e in entries:
        assert e["licence"].strip(), e["id"]
        assert e["attribution"].strip(), e["id"]
        assert e["sha256"] is None or re.fullmatch(r"[0-9a-f]{64}", e["sha256"]), e["id"]


def test_plan_lists_every_entry_under_dest():
    fetch = _import_fetch()
    plan = fetch.plan(pathlib.PurePosixPath("clips"))
    assert len(plan["items"]) == len(fetch.load()["entries"])
    for item in plan["items"]:
        assert str(item["dest"]).replace("\\", "/").startswith("clips/")


@pytest.mark.parametrize("bad", [
    "../escape.wav",
    "clips/../../escape.wav",
    "/abs/escape.wav",
    "\\abs\\escape.wav",
    "C:/escape.wav",
    "C:escape.wav",
    "clips\\..\\escape.wav",
])
def test_bad_target_path_is_refused(tmp_path, bad):
    fetch = _import_fetch()
    path = tmp_path / "m.json"
    path.write_text(json.dumps({"entries": [_entry(target=bad)]}), encoding="utf-8")
    with pytest.raises(ValueError, match="target"):
        fetch.load(path)


@pytest.mark.parametrize("argv", [[], ["--approved"], ["--approved", "A0a-clips"], ["--approved", "a0a-1206"]])
def test_download_needs_the_literal_approval_id(tmp_path, monkeypatch, capsys, argv):
    fetch = _import_fetch()
    monkeypatch.chdir(tmp_path)
    opener = FakeOpener()
    try:
        rc = fetch.main(argv + ["--dest", str(tmp_path / "clips")], opener=opener)
    except SystemExit as exc:  # argparse exits 2 when --approved has no value
        rc = exc.code
    assert rc == 2
    assert opener.requests == []
    assert not (tmp_path / "clips").exists()
    assert "approv" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("name", ["../evil.flac", "/evil.flac", "a/../../evil.flac"])
def test_tar_member_with_dotdot_or_absolute_path_is_refused(tmp_path, name):
    fetch = _import_fetch()
    archive = tmp_path / "x.tar.gz"
    archive.write_bytes(_tar_gz([(name, b"data")]))
    clips = tmp_path / "out" / "clips"
    with pytest.raises(ValueError, match="archive member"):
        fetch.extract_librispeech(archive, clips, 1)
    assert not any(p.is_file() for p in tmp_path.rglob("*evil*"))


def test_zip_member_with_drive_letter_is_refused(tmp_path):
    fetch = _import_fetch()
    archive = tmp_path / "x.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("C:/evil.wav", b"RIFF")
    with pytest.raises(ValueError, match="archive member"):
        fetch.extract_demand(archive, tmp_path / "clips", 1)
    assert not any(p.is_file() for p in tmp_path.rglob("*evil*"))


def test_resume_skips_a_file_whose_sha256_matches_the_lock(tmp_path):
    fetch = _import_fetch()
    good = b"good archive"
    final = tmp_path / "x" / "x.zip"
    final.parent.mkdir()
    final.write_bytes(good)
    lock = {"files": {"x/x.zip": {"sha256": fetch.sha256_bytes(good), "bytes": len(good)}}}
    opener = FakeOpener()
    rec = fetch.fetch_file(_entry(), tmp_path, lock, opener)
    assert opener.requests == []
    assert rec["sha256"] == fetch.sha256_bytes(good)


def test_resume_fetches_again_when_the_file_on_disk_is_wrong(tmp_path):
    fetch = _import_fetch()
    good = b"right bytes"
    final = tmp_path / "x" / "x.zip"
    final.parent.mkdir()
    final.write_bytes(b"corrupt")
    lock = {"files": {"x/x.zip": {"sha256": fetch.sha256_bytes(good), "bytes": len(good)}}}
    opener = FakeOpener({"https://example.invalid/x.zip": good})
    rec = fetch.fetch_file(_entry(), tmp_path, lock, opener)
    assert len(opener.requests) == 1
    assert final.read_bytes() == good
    assert rec["sha256"] == fetch.sha256_bytes(good)


def test_every_request_carries_exactly_the_research_user_agent(tmp_path):
    fetch = _import_fetch()
    opener = FakeOpener({"https://example.invalid/x.zip": b"zz"})
    fetch.fetch_file(_entry(), tmp_path, {"files": {}}, opener)
    assert opener.requests
    for req in opener.requests:
        assert list(req.headers) == ["User-agent"]
        assert req.get_header("User-agent") == "archeus-research/0.1"


def test_openslr_page_gives_the_test_clean_archive_link():
    fetch = _import_fetch()
    html = ('<a href="http://www.openslr.org/resources/12/dev-clean.tar.gz">dev</a>'
            '<a href="https://www.openslr.org/resources/12/test-clean.tar.gz">test</a>'
            '<a href="https://mirror.example.invalid/resources/12/test-clean.tar.gz">mirror</a>')
    opener = FakeOpener({"https://www.openslr.org/12": html.encode()})
    assert fetch.resolve_openslr("https://www.openslr.org/12", "test-clean.tar.gz", opener) == \
        "https://www.openslr.org/resources/12/test-clean.tar.gz"


def test_flac_header_gives_duration_without_decoding():
    fetch = _import_fetch()
    rate, total = 16000, 32000
    word = (rate << 44) | total  # sample rate 20 bits, channels/bps bits zero, total samples 36 bits
    head = b"fLaC" + bytes([0x00, 0, 0, 34]) + b"\x00" * 10 + struct.pack(">Q", word) + b"\x00" * 16
    assert fetch.flac_duration(head) == pytest.approx(2.0)


def test_pick_takes_one_per_speaker_then_fills_in_order():
    fetch = _import_fetch()
    cands = [("a-1-1", "a", 3.0, "t"), ("a-1-2", "a", 4.0, "t"), ("b-1-1", "b", 3.0, "t")]
    assert fetch.pick(cands, 2) == ["a-1-1", "b-1-1"]
    assert fetch.pick(cands, 3) == ["a-1-1", "b-1-1", "a-1-2"]


def test_main_with_wrong_approval_id_does_nothing(tmp_path, monkeypatch, capsys):
    fetch = _import_fetch()
    monkeypatch.chdir(tmp_path)
    opener = FakeOpener()
    rc = fetch.main(["--approved", "A0a-clips", "--dest", str(tmp_path / "clips")], opener=opener)
    assert rc == 2
    assert opener.requests == []
    assert list(tmp_path.iterdir()) == []


def test_fleurs_tsv_keys_on_file_name_and_reads_sample_count(tmp_path):
    fetch = _import_fetch()
    tsv = tmp_path / "test.tsv"
    tsv.write_text("1987\t3299.wav\tRaw.\tnorm\tn o r m\t170880\tFEMALE\n"
                   "1987\t1006.wav\tRaw.\tnorm\tn o r m\t113280\tFEMALE\n", encoding="utf-8")
    rows = fetch.read_fleurs_tsv(tsv)
    assert [(r["uid"], r["id"], r["samples"], r["text"]) for r in rows] == [
        ("3299", 1987, 170880, "norm"), ("1006", 1987, 113280, "norm")]


def test_wav_duration_reads_the_riff_header_including_float_wav(tmp_path):
    fetch = _import_fetch()
    rate, frames = 16000, 16000
    pcm = b"\x00\x00" * frames
    fmt = struct.pack("<HHIIHH", 3, 1, rate, rate * 4, 4, 32)  # format 3 = IEEE float, 1 channel, 32 bit
    body = b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt[:16] + b"data" + struct.pack("<I", len(pcm)) + pcm
    assert fetch.wav_duration(b"RIFF" + struct.pack("<I", len(body)) + body) == pytest.approx(0.5)


class _Reached(Exception):
    pass


def _refuse_opener(req):
    raise AssertionError(f"no fetch expected, got {req.full_url}")


def _stop_opener(req):
    raise _Reached(req.full_url)


def test_approved_run_without_dest_is_refused(capsys):
    fetch = _import_fetch()
    assert fetch.main(["--approved", "A0A-1206"], opener=_refuse_opener) == 2
    assert "--dest" in capsys.readouterr().err


def test_dest_inside_the_repo_is_refused():
    fetch = _import_fetch()
    inside = _ROOT / "clips"
    assert fetch.main(["--approved", "A0A-1206", "--dest", str(inside)], opener=_refuse_opener) == 2


def test_dest_outside_the_repo_is_accepted(tmp_path):
    fetch = _import_fetch()
    with pytest.raises(_Reached):
        fetch.main(["--approved", "A0A-1206", "--dest", str(tmp_path / "clips")], opener=_stop_opener)


def test_verify_refuses_a_sha256_mismatch_names_the_file_and_deletes_nothing(tmp_path, capsys):
    fetch = _import_fetch()
    model = tmp_path / "faster-whisper-small-int8" / "model.bin"
    model.parent.mkdir()
    model.write_bytes(b"wrong bytes")
    opener = FakeOpener()
    rc = fetch.main(["--verify", str(model), "--sha256", fetch.sha256_bytes(b"right bytes")], opener=opener)
    assert rc == 1
    assert "model.bin" in capsys.readouterr().err
    assert model.read_bytes() == b"wrong bytes"
    assert opener.requests == []


def test_verify_match_exits_zero(tmp_path):
    fetch = _import_fetch()
    model = tmp_path / "whisper-cpp-base" / "ggml-base.bin"
    model.parent.mkdir()
    model.write_bytes(b"right bytes")
    assert fetch.main(["--verify", str(model), "--sha256", fetch.sha256_bytes(b"right bytes")], opener=FakeOpener()) == 0


def test_verify_reads_the_expected_hash_from_the_manifest_by_folder_and_file(tmp_path):
    fetch = _import_fetch()
    model = tmp_path / "whisper-cpp-base" / "ggml-base.bin"
    model.parent.mkdir()
    model.write_bytes(b"not the ggml model")
    assert fetch.main(["--verify", str(model)], opener=FakeOpener()) == 1


def test_verify_without_any_expected_hash_refuses(tmp_path):
    fetch = _import_fetch()
    other = tmp_path / "unknown-folder" / "model.bin"
    other.parent.mkdir()
    other.write_bytes(b"x")
    assert fetch.main(["--verify", str(other)], opener=FakeOpener()) == 2


def _model_entry(data, **over):
    row = {"folder": "m", "repo": "Owner/model", "revision": "a" * 40, "file": "model.bin",
           "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    row.update(over)
    return row


def _model_url(row):
    return f"https://huggingface.co/{row['repo']}/resolve/{row['revision']}/{row['file']}"


def test_pinned_models_manifest_has_nine_files_at_pinned_revisions():
    fetch = _import_fetch()
    models = fetch.load_models()
    assert len(models) == 9
    assert {m["folder"] for m in models} == {"faster-whisper-small-int8", "faster-whisper-base-int8", "whisper-cpp-base"}
    for m in models:
        assert re.fullmatch(r"[0-9a-f]{40}", m["revision"]), m["folder"]
        assert re.fullmatch(r"[0-9a-f]{64}", m["sha256"]), m["file"]


def test_pinned_model_hashes_agree_with_the_verify_map():
    fetch = _import_fetch()
    known = json.loads(_MANIFEST.read_text(encoding="utf-8"))["model_sha256"]
    for m in fetch.load_models():
        key = f"{m['folder']}/{m['file']}"
        if key in known:
            assert known[key] == m["sha256"], key


def test_model_fetch_builds_urls_from_repo_and_revision_only(tmp_path):
    fetch = _import_fetch()
    data = {"model.bin": b"weights", "config.json": b"{}"}
    models = [_model_entry(v, file=k) for k, v in data.items()]
    routes = {_model_url(m): data[m["file"]] for m in models}
    opener = FakeOpener(routes)
    assert fetch.fetch_models(models, tmp_path, opener) == 0
    assert sorted(r.full_url for r in opener.requests) == sorted(routes)
    for req in opener.requests:
        assert "?" not in req.full_url and "/main/" not in req.full_url
        assert req.get_header("User-agent") == "archeus-research/0.1"
    assert (tmp_path / "m" / "model.bin").read_bytes() == b"weights"
    assert not list((tmp_path / "m").glob("*.part"))


def test_model_fetch_skips_a_file_already_on_disk_with_the_right_hash(tmp_path):
    fetch = _import_fetch()
    model = _model_entry(b"weights")
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "model.bin").write_bytes(b"weights")
    opener = FakeOpener()
    fetch.fetch_models([model], tmp_path, opener)
    assert opener.requests == []


def test_model_mismatch_deletes_only_its_temp_file_and_names_the_file(tmp_path):
    fetch = _import_fetch()
    model = _model_entry(b"weights")
    (tmp_path / "m").mkdir()
    keep = tmp_path / "m" / "keep.txt"
    keep.write_bytes(b"other")
    opener = FakeOpener({_model_url(model): b"weightz"})
    with pytest.raises(ValueError, match="model.bin: sha256 mismatch"):
        fetch.fetch_models([model], tmp_path, opener)
    assert not (tmp_path / "m" / "model.bin").exists()
    assert not (tmp_path / "m" / "model.bin.part").exists()
    assert keep.read_bytes() == b"other"


def test_model_size_mismatch_is_refused_before_rename(tmp_path):
    fetch = _import_fetch()
    model = _model_entry(b"weights", bytes=99)
    opener = FakeOpener({_model_url(model): b"weights"})
    with pytest.raises(ValueError, match="model.bin: 7 bytes, expected 99"):
        fetch.fetch_models([model], tmp_path, opener)
    assert not (tmp_path / "m" / "model.bin").exists()


def test_models_flag_refuses_without_the_model_approval(tmp_path):
    fetch = _import_fetch()
    opener = FakeOpener()
    assert fetch.main(["--models", str(tmp_path / "m")], opener=opener) == 2
    assert fetch.main(["--models", str(tmp_path / "m"), "--approved", "A0A-1206"], opener=opener) == 2
    assert opener.requests == []


def test_models_flag_refuses_a_folder_inside_the_repo(tmp_path):
    fetch = _import_fetch()
    opener = FakeOpener()
    inside = _ROOT / "scratch-should-not-exist"
    assert fetch.main(["--models", str(inside), "--approved", "A0A-1206b"], opener=opener) == 2
    assert opener.requests == [] and not inside.exists()
