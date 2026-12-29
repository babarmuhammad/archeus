"""Pins for the two Qwen rows on the V2 research tools (card fyq1480). Fake registry and fake archives only: no network."""
import base64
import hashlib
import importlib
import io
import json
import pathlib
import sys
import tarfile

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tools" / "v2_research" / "a0c_run"
sys.path.insert(0, str(RUN))

REGISTRY = "https://registry.npmjs.org/"
VAD = "@ricky0123/vad-web"


def _tgz(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, body in files.items():
            data = body.encode()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _fake_registry(monkeypatch, fetch, version, tarball_url, data):
    digest = base64.b64encode(hashlib.sha512(data).digest()).decode()
    meta = json.dumps({"dist": {"tarball": tarball_url, "integrity": "sha512-" + digest}}).encode()
    calls = []

    def fake_get(url):
        calls.append(url)
        if url == REGISTRY + VAD + "/" + version:
            return meta
        if url == tarball_url:
            return data
        raise AssertionError("unexpected fetch: " + url)

    monkeypatch.setattr(fetch, "get", fake_get)
    return calls


# fyq1480 F8: a registry version with path parts, and a tarball on another host, are refused before any fetch or write.
@pytest.mark.parametrize("version", ["1.0.0/../../escape", "..", "1.0.0\\..\\escape", "1.0.0-../x"])
def test_fyq1480_f8_refuses_version_with_path_parts(monkeypatch, tmp_path, version):
    fetch = importlib.import_module("q2_fetch")
    data = _tgz({"package/package.json": "{}"})
    calls = _fake_registry(monkeypatch, fetch, version, REGISTRY + "x.tgz", data)
    with pytest.raises(SystemExit, match="unsafe version"):
        fetch.fetch_pkg(VAD, version, str(tmp_path), {})
    assert calls == []


def test_fyq1480_f8_refuses_tarball_on_other_host(monkeypatch, tmp_path):
    fetch = importlib.import_module("q2_fetch")
    data = _tgz({"package/package.json": "{}"})
    calls = _fake_registry(monkeypatch, fetch, "1.2.3", "https://evil.example/vad.tgz", data)
    with pytest.raises(SystemExit, match="tarball URL outside the registry"):
        fetch.fetch_pkg(VAD, "1.2.3", str(tmp_path), {})
    assert "https://evil.example/vad.tgz" not in calls


def test_fyq1480_f8_accepts_prerelease_version_from_registry(monkeypatch, tmp_path):
    fetch = importlib.import_module("q2_fetch")
    data = _tgz({"package/package.json": json.dumps({"license": "MIT"})})
    _fake_registry(monkeypatch, fetch, "1.2.3-rc.1", REGISTRY + "vad-web/-/vad-web-1.2.3-rc.1.tgz", data)
    lock = {}
    fetch.fetch_pkg(VAD, "1.2.3-rc.1", str(tmp_path), lock)
    assert lock[VAD + "@1.2.3-rc.1"]["spdx_license"] == "MIT"


# fyq1480 F1: the observed median decides FAIL; INCONCLUSIVE only when under the limit and runs are missing.
def test_fyq1480_f1_fail_when_observed_median_over_limit():
    judge = importlib.import_module("q5_measure").judge
    runs = [{"first_paint_s": 4.0}, {"first_paint_s": 4.0}, {"first_paint_s": 4.0}]
    assert judge(100.0, runs)[1].startswith("FAIL")


def test_fyq1480_f1_inconclusive_when_missing_runs_under_limit():
    judge = importlib.import_module("q5_measure").judge
    runs = [{"first_paint_s": 1.0}, {"first_paint_s": 1.5}, {"error": 1}]
    assert judge(100.0, runs)[1].startswith("INCONCLUSIVE")
