"""Install the local test tools, or check the installed bytes without downloading."""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / ".home" / "bin"
FOUNDRY = ("forge", "cast", "anvil")

# Foundry release asset digests and hashes of the three files inside each archive.
# solc hashes come from binaries.soliditylang.org/<platform>/list.json, jq from
# the jq-1.8.1 release's sha256sum.txt. Solidity 0.8.21 needs Rosetta on Apple silicon.
PINS = {
    ("Darwin", "arm64"): {
        "platforms": ("darwin_arm64", "macosx-amd64", "macos-arm64"),
        "archive": "e87056580e00d4d1ba92b86e3f1b5020046fb8c88af9e5259e0f7b2594516b1a",
        "forge": "4428297a9915c9ea5ef369a80ca364b153a1e6fcdaf36c2f00929f48309c1ff9",
        "cast": "a022fed9dad377fb1504b573b6604b41a75c81f8eb1a51589bf8af227b2308c4",
        "anvil": "3c6a5e0ba8543c93224ee6117d952872b7ea102e1fec59bf37d53d178e9dfa20",
        "solc": "19d065749fb08cbff4f7b45284ac55853063865f6ae8621e4defa5d938b9a502",
        "jq": "a9fe3ea2f86dfc72f6728417521ec9067b343277152b114f4e98d8cb0e263603",
    },
    ("Linux", "x86_64"): {
        "platforms": ("linux_amd64", "linux-amd64", "linux-amd64"),
        "archive": "efd0d8fedb6d8d07c33a66ce3743fe146b63d5f7f673f3e5b77538a0e9088b99",
        "forge": "58d1f651dd8cbb4c12b304d2eb763666d18d29c495582928250f0bf252e2fe78",
        "cast": "02b2019fab6b0c4d19d76a13af5ced7cb0f7e93049c9b79a31ab97ab98dd2efd",
        "anvil": "5740ddc7d7c1399926b0d6ef0622eb9aa27cc2091164f879cce521a27a333f2d",
        "solc": "f2857a898be15c69e8de5598dcd3f3e169e94964a0ce9a0bbb1b111f145a81df",
        "jq": "020468de7539ce70ef1bceaf7cde2e8c4f2ca6c3afb84642aabc5c97d9fc2a0d",
    },
}


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as data:
        for block in iter(lambda: data.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise SystemExit(f"SHA-256 mismatch for {path.name}")


def download(url, path, expected):
    print(f"Downloading {path.name}", flush=True)
    request = urllib.request.Request(url, headers={"User-Agent": "app-attest-onchain/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response, path.open("wb") as file:
            shutil.copyfileobj(response, file)
    except (urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f"Could not download {url} ({error})") from None
    verify(path, expected)


def install(tmp, pins, missing):
    foundry, solc, jq = pins["platforms"]
    if missing.intersection(FOUNDRY):
        archive = tmp / "foundry.tar.gz"
        download("https://github.com/foundry-rs/foundry/releases/download/v1.11.0/"
                 f"foundry_v1.11.0_{foundry}.tar.gz", archive, pins["archive"])
        with tarfile.open(archive) as tar:
            for member in tar:
                if member.name in FOUNDRY and member.name in missing and member.isfile():
                    with tar.extractfile(member) as data, (tmp / member.name).open("wb") as out:
                        shutil.copyfileobj(data, out)
                    verify(tmp / member.name, pins[member.name])
    if "solc" in missing:
        download(f"https://binaries.soliditylang.org/{solc}/solc-{solc}-v0.8.21+commit.d9974bed",
                 tmp / "solc", pins["solc"])
    if "jq" in missing:
        download(f"https://github.com/jqlang/jq/releases/download/jq-1.8.1/jq-{jq}",
                 tmp / "jq", pins["jq"])
    for name in missing:
        (tmp / name).chmod(0o700)
        (tmp / name).replace(BIN / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="offline verification only")
    args = parser.parse_args()
    pins = PINS.get((platform.system(), platform.machine()))
    if not pins:
        raise SystemExit("Use native arm64 Python on macOS or x86_64 Python on Linux.")
    tools = (*FOUNDRY, "solc", "jq")
    missing = {name for name in tools if not (BIN / name).is_file()}
    if missing:
        if args.check:
            raise SystemExit("Missing tools: " + ", ".join(sorted(missing)))
        BIN.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=BIN) as tmp:
            install(Path(tmp), pins, missing)
    for name in tools:
        verify(BIN / name, pins[name])
        if not os.access(BIN / name, os.X_OK):
            raise SystemExit(f"{name} is not executable")
    try:
        subprocess.run([BIN / "solc", "--version"], check=True, stdout=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Cannot run solc ({error}). Apple silicon requires Rosetta.")
    print("Verified Foundry 1.11.0, solc 0.8.21 and jq 1.8.1")


if __name__ == "__main__":
    main()
