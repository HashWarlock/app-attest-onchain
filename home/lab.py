"""Run the Apple home lab. Only setup and attest need external services."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".home"
PYTHON = STATE / "venv/bin/python3"
RELEASE = Path("release/CheckIn-macos-arm64.zip")
FIXTURES = Path("contracts/test/fixtures")


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def check_pins():
    pins = json.loads(Path("product.json").read_text())["technology"]
    by_file = {p["pinFile"]: p for p in pins}
    for path in ("mise.toml", "home/requirements.lock", "home/toolchain.py", str(RELEASE),
                 "release/approved-checkin", "App.swift", "compile.sh", "contracts/deployments/base-sepolia.json"):
        require(path in by_file, f"Missing Hashstack pin for {path}")
    for path, pin in by_file.items():
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        require(pin["pinHash"] == "sha256:" + digest, f"Hashstack pin mismatch for {path}")
    version = by_file["mise.toml"]["version"]
    require(platform.python_version() == version, f"Use Python {version} via mise install and mise run.")
    print(f"Verified {len(pins)} Hashstack pins", flush=True)


def check_release():
    # Use the actual notarized bundle, including its CodeResources and profile.
    sys.path.insert(0, str(ROOT / "tools"))
    import cd_args
    with TemporaryDirectory() as d:
        with zipfile.ZipFile(RELEASE) as archive:
            archive.extractall(d)
        require(cd_args.args(Path(d) / "CheckIn.app") == json.loads((FIXTURES / "v6-notarized.json").read_text()),
                "Notarized release differs from the v6 registry fixture")
    dev = json.loads((FIXTURES / "v6-dev.json").read_text())
    cd, page, ent = cd_args.macho(Path("release/approved-checkin").read_bytes())
    require(all("0x" + value.hex() == dev[key] for key, value in (("cd", cd), ("page0", page), ("ent", ent))),
            "Approved executable differs from v6-dev")
    print("v6 development and notarized registry inputs match", flush=True)


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def setup():
    run(sys.executable, "home/toolchain.py")
    run(sys.executable, "-m", "venv", STATE / "venv")
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--require-hashes",
        "--only-binary=:all:", "-r", "home/requirements.lock")
    run(PYTHON, "-m", "pip", "check")


def local_env():
    # No ambient RPC, wallet, relayer, proxy, pytest or Foundry settings.
    return {
        "HOME": str(STATE), "PATH": f"{STATE}/bin:{PYTHON.parent}:/usr/bin:/bin:/usr/sbin:/sbin",
        "FOUNDRY_SOLC": str(STATE / "bin/solc"), "FOUNDRY_OFFLINE": "true",
        # Forge fixtures install their own P-256 code at 0x100. Osaka reserves it.
        "FOUNDRY_HARDFORK": "prague", "NO_PROXY": "127.0.0.1,localhost",
    }


def mac():
    require(platform.system() == "Darwin" and platform.machine() == "arm64",
            "Use a native arm64 terminal on an Apple silicon Mac.")
    version = subprocess.check_output(["/usr/bin/sw_vers", "-productVersion"], text=True).strip()
    require(version.split(".")[0] == "27", f"This lab targets macOS 27, found {version}")


def rebuild():
    mac()
    env = dict(os.environ, DEVELOPER_DIR="/Applications/Xcode.app/Contents/Developer")
    for command, expected in [
        (["xcodebuild", "-version"], "Xcode 27.2"),
        (["xcrun", "swiftc", "--version"], "Apple Swift version 6.4.2"),
        (["xcrun", "--sdk", "macosx", "--show-sdk-version"], "27.2"),
    ]:
        actual = subprocess.check_output(command, env=env, text=True).strip()
        require(any(line == expected or line.startswith(expected + " (") for line in actual.splitlines()),
                f"Expected {expected}, got {actual}")
    digests = []
    # Preserve compile.sh's relative output path and leave any signed build/ alone.
    for _ in range(2):
        with TemporaryDirectory() as d:
            for name in ("App.swift", "compile.sh"):
                shutil.copy(ROOT / name, d)
            run("/bin/bash", "./compile.sh", cwd=d, env=env)
            binary = Path(d) / "build/CheckIn.app/Contents/MacOS/checkin"
            run(sys.executable, "compare.py", binary, RELEASE)
            digests.append(hashlib.sha256(binary.read_bytes()).hexdigest())
    require(digests[0] == digests[1], "Clean rebuilds differ byte for byte")
    print("Identical local rebuilds, SHA-256", digests[0])


def verify(path, challenge=None):
    extra = ["--challenge", challenge] if challenge else []
    run(PYTHON, "tools/verify_local.py", path, *extra, env=local_env())


def attest():
    sip = subprocess.check_output(["/usr/bin/csrutil", "status"], text=True)
    require("status: enabled." in sip, "Check SIP and Full Security before attesting.")
    print("Online capture uses Apple, GitHub and possibly Base RPC. Leave the app UI untouched.", flush=True)
    with TemporaryDirectory() as d:
        app = Path(d) / "CheckIn.app"
        evidence = Path(d) / "capture.txt"
        run("/usr/bin/ditto", "-x", "-k", RELEASE, d)
        run("/usr/bin/codesign", "--verify", "--strict", "--verbose=2", app)
        run("/usr/sbin/spctl", "--assess", "--type", "execute", app)
        challenge = secrets.token_hex(16)
        run("/usr/bin/open", "-n", "-W", app, "--args", "--out", evidence, challenge)
        require(evidence.is_file() and evidence.read_bytes().startswith(b"attest-checkin/2:"),
                "Capture failed. Check Full Security, App Attest support and connectivity.")
        verify(evidence, challenge)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["setup", "test", "rebuild", "attest", "verify"])
    parser.add_argument("file", type=Path, nargs="?", help="existing --out capture for verify")
    args = parser.parse_args()
    if (args.action == "verify") != (args.file is not None):
        parser.error("only verify takes a file and it requires one")
    path = args.file.resolve() if args.file else None
    os.umask(0o077)
    os.chdir(ROOT)
    require(__debug__, "Disable optimized Python for the lab.")
    check_pins()
    check_release()
    if args.action == "setup":
        return setup()
    if args.action == "rebuild":
        return rebuild()
    if args.action == "attest":
        mac()
    require(PYTHON.exists(), "Run mise run setup first.")
    run(sys.executable, "home/toolchain.py", "--check")
    if args.action == "test":
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(("127.0.0.1", 18547))
        run("./test.sh", env=local_env())
    elif args.action == "attest":
        attest()
    else:
        verify(path)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except OSError as error:
        sys.exit(str(error))
