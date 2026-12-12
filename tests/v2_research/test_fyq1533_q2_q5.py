"""Pins for the two V2 research rows of card fyq1533: q5 timing judge order (F1) and q2 SemVer check (F3). Fake registry and judge() only: no network."""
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


# fyq1533 F1 was INCONCLUSIVE here (count before median). fyq1587 F5 reverses it: the median at or over the limit is FAIL
# even beside errored runs. Owner question on a one-sample FAIL is parked in the fyq1587 triage.
def test_fyq1533_f1_one_slow_paint_with_two_errors_is_fail_fyq1587_f5():
    judge = importlib.import_module("q5_measure").judge
    assert judge(100.0, [{"first_paint_s": 4.0}, {"error": 1}, {"error": 1}])[1].startswith("FAIL")


# fyq1533 F1 keeps the FAIL pin: with enough painted runs the slow median still fails.
def test_fyq1533_f1_enough_slow_paints_still_fail():
    judge = importlib.import_module("q5_measure").judge
    assert judge(100.0, [{"first_paint_s": 4.0}] * 3)[1].startswith("FAIL")


# fyq1533 F3: SemVer 2.0.0 versions with build metadata or hyphens in pre-release identifiers are fetched.
@pytest.mark.parametrize("version", ["1.2.3+build.5", "1.2.3-beta-2", "1.2.3-rc.1+exp.sha.5114f85", "0.0.0-0A.is.legal"])
def test_fyq1533_f3_accepts_semver_2_0_0_version(monkeypatch, tmp_path, version):
    fetch = importlib.import_module("q2_fetch")
    data = _tgz({"package/package.json": json.dumps({"license": "MIT"})})
    _fake_registry(monkeypatch, fetch, version, REGISTRY + "vad-web/-/vad-web.tgz", data)
    lock = {}
    fetch.fetch_pkg(VAD, version, str(tmp_path), lock)
    assert lock[VAD + "@" + version]["spdx_license"] == "MIT"


# fyq1533 F3: path separators, empty identifiers, leading zeros and non-ASCII digits are still refused before any fetch.
@pytest.mark.parametrize("version", [
    "1.2.3/../x", "..", "1.2.3+a/../b", "1.2.3-a/b", "1.2.3\\x", "1.2.3+a\\b",
    "1.2.3-a..b", "1.2.3+a..b", "01.2.3", "1.2", "1.2.3٤",
])
def test_fyq1533_f3_still_refuses_unsafe_or_invalid_version(monkeypatch, tmp_path, version):
    fetch = importlib.import_module("q2_fetch")
    calls = []

    def fake_get(url):
        calls.append(url)
        raise AssertionError("fetched " + url)

    monkeypatch.setattr(fetch, "get", fake_get)
    with pytest.raises(SystemExit, match="unsafe version"):
        fetch.fetch_pkg(VAD, version, str(tmp_path), {})
    assert calls == []
