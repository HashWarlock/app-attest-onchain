"""Reuse only the outputs of an offline Forge build, before adding any evidence."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import zipfile


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build_key(root, env):
    # The caller has staged only the Solidity sources, libraries and foundry.toml.
    inputs = {str(p.relative_to(root)): digest(p) for p in root.rglob("*") if p.is_file()}
    tools = [digest(Path(shutil.which("forge", path=env["PATH"]))), digest(Path(env["FOUNDRY_SOLC"]))]
    return hashlib.sha256(json.dumps([inputs, tools, env["FOUNDRY_HARDFORK"]], sort_keys=True).encode()).hexdigest()


def restore(cache, root, key):
    try:
        with zipfile.ZipFile(cache) as archive:
            if archive.comment != key.encode():
                return False
            for name in archive.namelist():
                path = Path(name)
                if not name.startswith(("out/", "cache/")) or ".." in path.parts or path.suffix != ".json":
                    return False
            # Verify all CRCs before extracting anything into the new project.
            if not archive.namelist() or archive.testzip() is not None:
                return False
            archive.extractall(root)
    except (FileNotFoundError, zipfile.BadZipFile):
        return False
    return True


def warm_build(root, env, cache):
    key = build_key(root, env)
    if restore(cache, root, key):
        return
    subprocess.run(["forge", "build", "--offline"], cwd=root, env=env, check=True, capture_output=True)
    cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Publish atomically. No verifier process ever runs in or writes back to this cache.
    with TemporaryDirectory(dir=cache.parent) as tmp:
        artifact = Path(tmp) / "build.zip"
        with zipfile.ZipFile(artifact, "w") as archive:
            archive.comment = key.encode()
            for directory in ("out", "cache"):
                for path in (root / directory).rglob("*.json"):
                    archive.write(path, path.relative_to(root))
        artifact.replace(cache)
