"""Guard the private capture boundary without requiring live Apple evidence."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import verify_local


@pytest.mark.parametrize("raw", [
    "error: sensitive diagnostic",
    "attest-checkin/2:" + base64.b64encode(b'{"chainid":"1","graffiti":"sensitive"}').decode(),
])
def test_invalid_capture_is_refused_without_echoing_it(tmp_path, raw):
    capture = tmp_path / "blob.txt"
    capture.write_text(raw)
    result = subprocess.run([sys.executable, TOOLS / "verify_local.py", capture], text=True, capture_output=True)
    assert result.returncode != 0
    assert not result.stdout and "sensitive" not in result.stderr
    assert "Traceback" not in result.stderr


def test_skipped_forge_test_never_counts_as_verification(monkeypatch):
    marker = b"sensitive"
    project = None

    def skipped(args, *, cwd, env, capture_output):
        nonlocal project
        project = cwd
        assert capture_output and "--offline" in args and "--broadcast" not in args
        assert "sensitive" not in str((args, env))
        assert "ETH_RPC_URL" not in env
        assert (cwd / "test/fixtures/private.bin").read_bytes() == marker
        tests = {"test_privateCapture()": {"status": "Skipped"}}
        report = {"test/LocalRelease.t.sol:LocalReleaseTest": {"test_results": tests}}
        return subprocess.CompletedProcess(args, 0, json.dumps(report))

    monkeypatch.delenv("FOUNDRY_SOLC", raising=False)
    monkeypatch.setenv("ETH_RPC_URL", "https://example.invalid")
    monkeypatch.setattr(subprocess, "run", skipped)
    with pytest.raises(SystemExit, match="verification failed"):
        verify_local.verify(marker)
    assert not project.exists()


@pytest.mark.parametrize("graffiti,recipient", [("old", "00"), ("fresh", "ff")])
def test_live_capture_requires_current_challenge_and_no_recipient(tmp_path, graffiti, recipient):
    deployment = json.loads((verify_local.CONTRACTS / verify_local.DEPLOYMENT).read_text())
    content = {"chainid": str(deployment["chainid"]), "contract": deployment["checkin"],
               "graffiti": graffiti, "to": "0x" + recipient * 20}
    capture = tmp_path / "capture"
    capture.write_text("attest-checkin/2:" + base64.b64encode(json.dumps(content).encode()).decode())
    with pytest.raises(SystemExit, match="challenge and zero recipient"):
        verify_local.prepare(capture, "fresh")


@pytest.fixture
def cached_verifier(tmp_path, monkeypatch):
    for tool in ("forge", "solc"):
        (tmp_path / tool).write_bytes(b"test binary")
        (tmp_path / tool).chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("FOUNDRY_SOLC", str(tmp_path / "solc"))
    monkeypatch.setattr(verify_local, "CACHE", tmp_path / "build.zip")
    projects = []
    builds = []

    def forge(args, *, cwd, env, capture_output, check=False):
        assert args[0] == "forge" and "--offline" in args and capture_output
        assert env["HOME"] == str(cwd)
        artifact = cwd / "out/verifier.json"
        if args[1] == "build":
            assert check and not (cwd / "test/fixtures").exists()
            assert not (cwd / "deployments").exists()
            builds.append(cwd)
            artifact.parent.mkdir()
            artifact.write_bytes(b"compiled")
            return subprocess.CompletedProcess(args, 0)
        assert args[1] == "test" and artifact.read_bytes() == b"compiled"
        projects.append(cwd)
        capture = (cwd / "test/fixtures/private.bin").read_bytes()
        # Even a verifier write to an output file must not reach the shared cache.
        artifact.write_bytes(capture)
        status = "Success" if capture == b"valid capture" else "Failure"
        tests = {"test_privateCapture()": {"status": status}}
        report = {"test/LocalRelease.t.sol:LocalReleaseTest": {"test_results": tests}}
        return subprocess.CompletedProcess(args, 0, json.dumps(report))

    monkeypatch.setattr(subprocess, "run", forge)
    return builds, projects


def test_reuse_build_but_verify_each_capture_separately(cached_verifier):
    builds, projects = cached_verifier
    verify_local.verify(b"valid capture")
    with pytest.raises(SystemExit, match="verification failed"):
        verify_local.verify(b"tampered capture")
    assert len(builds) == 1 and len(set(projects)) == 2
    assert all(not root.exists() for root in projects)
    with zipfile.ZipFile(verify_local.CACHE) as archive:
        assert archive.namelist() == ["out/verifier.json"]
        assert archive.read("out/verifier.json") == b"compiled"


def test_cache_rebuilds_when_tools_change_or_archive_breaks(cached_verifier, tmp_path):
    builds, _ = cached_verifier
    verify_local.verify(b"valid capture")
    for path in (tmp_path / "solc", tmp_path / "forge", verify_local.CACHE):
        path.write_bytes(b"changed")
        verify_local.verify(b"valid capture")
    assert len(builds) == 4


def test_cache_key_covers_source_and_config(cached_verifier, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    env = {"FOUNDRY_SOLC": str(tmp_path / "solc"), "PATH": str(tmp_path), "FOUNDRY_HARDFORK": "prague"}
    source, config = root / "Contract.sol", root / "foundry.toml"
    source.write_text("contract C {}")
    config.write_text("optimizer = true")
    key = verify_local.forge_cache.build_key(root, env)
    source.write_text("contract D {}")
    assert verify_local.forge_cache.build_key(root, env) != key
    source.write_text("contract C {}")
    config.write_text("optimizer = false")
    assert verify_local.forge_cache.build_key(root, env) != key


def test_cache_never_overwrites_inputs(cached_verifier):
    builds, _ = cached_verifier
    verify_local.verify(b"valid capture")
    with zipfile.ZipFile(verify_local.CACHE, "a") as archive:
        archive.writestr("out/../deployments/base-sepolia.json", "{}")
    verify_local.verify(b"valid capture")
    assert len(builds) == 2
