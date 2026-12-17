"""Exercise the Mac launcher boundaries without claiming to run DeviceCheck."""
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "home"))
import lab


def test_local_env_isolated(monkeypatch):
    for name in ("ETH_RPC_URL", "RELAYER_KEY", "FOUNDRY_FORK_URL", "PYTHONPATH"):
        monkeypatch.setenv(name, "private")
    env = lab.local_env()
    assert "private" not in env.values()
    assert env["FOUNDRY_OFFLINE"] == "true"


@pytest.mark.parametrize("out", ["error: private diagnostic", "attest-checkin/2:dummy"])
def test_capture_is_temporary_and_gated(monkeypatch, out, capsys):
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: "System Integrity Protection status: enabled.")
    commands = []
    capture = None
    challenge = None

    def record(*args, **kw):
        nonlocal capture, challenge
        commands.append(str(args[0]))
        if args[0] == "/usr/bin/open":
            assert args[1:3] == ("-n", "-W") and args[4:6] == ("--args", "--out")
            capture, challenge = args[6:]
            assert len(challenge) == 32 and not capture.exists()
            capture.write_text(out)
        if args[0] == lab.PYTHON:
            assert args[1:] == ("tools/verify_local.py", capture, "--challenge", challenge)
            assert capture.is_file() and kw["env"] == lab.local_env()

    monkeypatch.setattr(lab, "run", record)
    if out.startswith("error"):
        with pytest.raises(SystemExit, match="Capture failed"):
            lab.attest()
        assert len(commands) == 4
    else:
        lab.attest()
        assert commands[4:] == [str(lab.PYTHON)]
    assert commands[:4] == ["/usr/bin/ditto", "/usr/bin/codesign", "/usr/sbin/spctl", "/usr/bin/open"]
    assert not capture.parent.exists()
    assert "private diagnostic" not in str(capsys.readouterr())


def test_release_pin_drift_stops_before_extraction(monkeypatch):
    original = Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda p: b"drift" if p == lab.RELEASE else original(p))
    monkeypatch.chdir(lab.ROOT)
    with pytest.raises(SystemExit, match="pin mismatch for release/CheckIn"):
        lab.check_pins()
