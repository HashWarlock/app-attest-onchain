"""Check one notarized CheckIn.app --out file using an offline, disposable Forge EVM."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from eth_abi import encode

import blob
import forge_cache

CONTRACTS = Path(__file__).resolve().parents[1] / "contracts"
DEPLOYMENT = Path("deployments/base-sepolia.json")
CACHE = CONTRACTS.parent / ".home/verifier-build.zip"
FIXTURES = ("v5-capture.json", "v5-dev.json", "v5-notarized.json", "v6-dev.json", "v6-notarized.json",
            "zk-honk-runtime.hex", "zk-transcriptlib-runtime.hex")


def prepare(path, challenge=None):
    with path.open("rb") as source:
        raw = source.read(65537)
    if len(raw) > 65536 or not raw.startswith(blob.PREFIX.encode()):
        raise ValueError("expected a CheckIn.app capture")
    b = blob.parse(raw.decode("ascii"))
    d = json.loads((CONTRACTS / DEPLOYMENT).read_text())
    if b["chainid"] != str(d["chainid"]) or b["contract"].lower() != d["checkin"].lower():
        raise SystemExit("The app signed a different deployment. Check the pinned deployment file.")
    if challenge is not None and (b["graffiti"] != challenge or b["to"] != "0x" + "00" * 20):
        raise SystemExit("Capture does not match this run's challenge and zero recipient.")
    calls = blob.calls(b, bytes.fromhex(d["intermediate"][2:]))
    parts = (calls["keyId"], calls["enroll"], calls["checkIn"], blob.member_proof(b))
    return encode(["bytes32", "bytes", "bytes", "bytes"], [bytes.fromhex(x[2:]) for x in parts])


def verify(data):
    # Keep evidence out of the checkout, command line, environment and logs. The
    # temporary project also excludes .env, existing deployments and Forge caches.
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for directory in ("src", "lib/forge-std/src"):
            shutil.copytree(CONTRACTS / directory, root / directory)
        (root / "test").mkdir()
        for name in ("foundry.toml", "test/ZkFixture.sol", "test/P256Verifier.sol", "test/LocalRelease.t.sol"):
            shutil.copyfile(CONTRACTS / name, root / name)
        env = {k: os.environ[k] for k in ("HOME", "PATH", "FOUNDRY_SOLC") if k in os.environ}
        env["FOUNDRY_HARDFORK"] = "prague"
        # The home launcher supplies the verified compiler. Standalone invocations
        # with auto-detected solc retain the uncached path.
        if env.get("FOUNDRY_SOLC"):
            env["HOME"] = str(root)
            forge_cache.warm_build(root, env, CACHE)

        (root / "deployments").mkdir()
        shutil.copyfile(CONTRACTS / DEPLOYMENT, root / DEPLOYMENT)
        fixtures = root / "test/fixtures"
        fixtures.mkdir()
        for name in FIXTURES:
            shutil.copyfile(CONTRACTS / "test/fixtures" / name, fixtures / name)
        (fixtures / "private.bin").write_bytes(data)
        run = subprocess.run(
            ["forge", "test", "--offline", "--json", "--match-test", "test_privateCapture"],
            cwd=root, env=env, capture_output=True,
        )
    # Forge can exit successfully for skipped tests or an empty selection.
    suite = json.loads(run.stdout)["test/LocalRelease.t.sol:LocalReleaseTest"]
    result = suite["test_results"]["test_privateCapture()"]
    if result.get("reason") == "enrollment":
        raise SystemExit("Enrollment refused. Check the clock, leaf expiry and notarized build.")
    if run.returncode or result["status"] != "Success":
        raise SystemExit("Local check-in, member-key or replay verification failed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--challenge", help="require this signed graffiti and a zero recipient")
    args = parser.parse_args()
    try:
        data = prepare(args.capture, args.challenge)
    except Exception:
        sys.exit("Unreadable or invalid CheckIn.app capture.")
    try:
        verify(data)
    except Exception:
        sys.exit("Cannot run the offline verifier. Check the toolchain with the local test suite.")
    print("Verified locally: Apple enrollment, v6 notarized check-in, launch key and replay rejection.")
