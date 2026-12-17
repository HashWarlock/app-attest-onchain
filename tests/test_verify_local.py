"""Guard the private capture boundary without requiring live Apple evidence."""
import base64
import json
from pathlib import Path
import subprocess
import sys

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
