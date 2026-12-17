"""IssueOps on anvil: deploy with the v1 approved build, then feed issue bodies to tools/issueops.py.

Real keys from the Mac mini (2026-11-24), as enroll arguments only: the live v1 key (contracts/test/fixtures/v1-capture.json)
enrolls through Apple's chain on anvil; its only assertion is over a v1 context, so its check-in is refused.
Successful check-ins use a software P-256 key set with TestAttest.setKey, asserting with the real v1 authenticator
data (approved CDHash, counter rewritten), so the CDHash, counter and signature checks are the real verifier's."""
import base64, hashlib, json, os, subprocess, time
from pathlib import Path

import cbor2, pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from eth_abi import decode

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import issueops, blob
import runpy

RPC = "http://127.0.0.1:18547"
HONK, TRANSCRIPT = "0x33c3B28E4E6cD8252aB109285ED63506cd0b4751", "0x36C670e2388F97DB69D682dC9032D4bF174DC159"
KEY = "0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80"  # anvil account 0
FIX = ROOT / "tests" / "fixtures"
CHIP, CHIP_ID, DEVICE = b"Apple M4 Pro".ljust(32, b"\0"), 0x6040, hashlib.sha256(b"test device").digest()
APPROVED = bytes.fromhex("b24b66b469072ab69ded9094e26c032c71535b0eae8c726bf31ea11d271d00b8")
LIVE = json.loads((ROOT / "contracts/test/fixtures/v1-capture.json").read_text())
_, LIVE_AUTH, r, s = decode(["bytes32", "bytes", "uint256", "uint256"], bytes.fromhex(LIVE["proof"][2:]))
LIVE_ASSERTION = cbor2.dumps({"signature": encode_dss_signature(r, s), "authenticatorData": LIVE_AUTH})


def wait_for_anvil(anvil, timeout=10):
    """Require a responsive local chain before installing code or broadcasting fixtures."""
    deadline = time.monotonic() + timeout
    while anvil.poll() is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            pytest.fail(f"Anvil did not respond at {RPC} within {timeout}s.")
        try:
            chain = subprocess.check_output(
                ["cast", "chain-id", "--rpc-url", RPC], text=True, stderr=subprocess.DEVNULL,
                timeout=min(1, remaining),
            ).strip()
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            time.sleep(max(0, min(0.05, deadline - time.monotonic())))
            continue
        if chain != "31337":
            pytest.fail(f"Expected Anvil chain 31337 at {RPC}, got {chain!r}.")
        if anvil.poll() is None:
            return
    pytest.fail(f"Anvil exited with status {anvil.returncode}. Check that {RPC} is free.")


@pytest.fixture(scope="module")
def d():
    anvil = subprocess.Popen(["anvil", "--host", "127.0.0.1", "--port", "18547", "--timestamp", str(LIVE["at"]), "--disable-code-size-limit", "--gas-limit", "100000000", "--hardfork", "osaka"],
                             stdout=subprocess.DEVNULL)
    try:
        wait_for_anvil(anvil)
        c = ROOT / "contracts"
        # Base has the P-256 precompile (RIP-7212) at 0x100; anvil gets the same verifier the forge tests etch there.
        code = subprocess.run(["forge", "inspect", "P256Verifier", "deployedBytecode"], cwd=c, check=True, capture_output=True, text=True).stdout.strip()
        issueops.cast("rpc", "--rpc-url", RPC, "anvil_setCode", "0x0000000000000000000000000000000000000100", code)
        # The leaf circuit's Honk verifier and its library, at their Base Sepolia addresses (contracts/test/ZkFixture.sol).
        for addr, f in ((HONK, "zk-honk-runtime.hex"), (TRANSCRIPT, "zk-transcriptlib-runtime.hex")):
            issueops.cast("rpc", "--rpc-url", RPC, "anvil_setCode", addr, (ROOT / "contracts/test/fixtures" / f).read_text())
        cds = json.loads(subprocess.run(["forge", "create", "src/CDRegistry.sol:CDRegistry", "--rpc-url", RPC, "--private-key", KEY, "--broadcast", "--json"],
                                        cwd=c, check=True, capture_output=True, text=True).stdout)["deployedTo"]
        subprocess.run(["forge", "script", "script/Deploy.s.sol", "--rpc-url", RPC, "--private-key", KEY, "--broadcast", "--slow"], cwd=c, check=True,
                       stdout=subprocess.DEVNULL, env={**os.environ, "CDS": cds, "BUILD": "test/fixtures/v1-dev.json", "LOCAL_INTERMEDIATE": LIVE["intermediate"], "LEAF": HONK, "OUT": "deployments/anvil.json"})
        yield json.loads((c / "deployments/anvil.json").read_text())
    finally:
        anvil.terminate()
        anvil.wait(timeout=10)


ZERO = "0x" + "00" * 20
ALICE = "0x97883cb4B2f21530277F86490d8881654E36E6aA"


def context(d, to, graffiti):
    return hashlib.sha256(b"app-attest-onchain/checkin/2" + d["chainid"].to_bytes(32, "big") + bytes.fromhex(d["checkin"][2:])
                          + bytes.fromhex(to[2:]) + CHIP + CHIP_ID.to_bytes(4, "big") + DEVICE + graffiti.encode()).digest()


class SoftKey:
    def __init__(self, d, cdhash=APPROVED):
        self.k = ec.generate_private_key(ec.SECP256R1())
        n = self.k.public_key().public_numbers()
        self.kid = hashlib.sha256(n.x.to_bytes(32, "big") + n.y.to_bytes(32, "big")).digest()
        issueops.send(RPC, KEY, d["verifier"], issueops.cast("calldata", "setKey(bytes32,uint256,uint256)", "0x" + self.kid.hex(), str(n.x), str(n.y)))
        self.auth = LIVE_AUTH.replace(APPROVED, cdhash)
        self.counter = 0

    def assert_(self, ctx):
        self.counter += 1
        auth = self.auth[:33] + self.counter.to_bytes(4, "big") + self.auth[37:]
        return cbor2.dumps({"signature": self.k.sign(hashlib.sha256(auth + ctx).digest(), ec.ECDSA(hashes.SHA256())), "authenticatorData": auth})


def make_blob(d, key=LIVE, soft=None, graffiti="hello", to=ZERO, sign_to=None):
    b64 = lambda x: base64.b64encode(x).decode()
    h = lambda k: b64(bytes.fromhex(key[k][2:]))
    b = {"chainid": str(d["chainid"]), "contract": d["checkin"], "to": to, "graffiti": graffiti, "chip": "0x" + CHIP.hex(), "chipId": hex(CHIP_ID),
         "device": "0x" + DEVICE.hex(), "cert": h("cert"), "authData": h("auth"), "clientData": h("clientData"), "keyId": h("kid"), "checkin": b64(LIVE_ASSERTION)}
    if soft:
        b["keyId"] = b64(soft.kid)
        b["checkin"] = b64(soft.assert_(context(d, sign_to or to, graffiti)))
    return "### Blob\n\n" + blob_text(b) + "\n"


def blob_text(b):
    return "attest-checkin/2:" + base64.b64encode(json.dumps(b).encode()).decode()


def run(d, body, proof_dir=None):
    return issueops.process(body, d, RPC, KEY, proof_dir)


def token(d):
    raw = issueops.cast("call", "--rpc-url", RPC, d["checkin"], "tokenURI(uint256)", str(int.from_bytes(DEVICE, "big")))
    return json.loads(decode(["string"], bytes.fromhex(raw[2:]))[0].split(",", 1)[1])


def test_context_matches_contract(d):
    got = issueops.cast("call", "--rpc-url", RPC, d["checkin"], "checkinContext(address,bytes32,uint32,bytes32,string)(bytes32)",
                        ALICE, "0x" + CHIP.hex(), str(CHIP_ID), "0x" + DEVICE.hex(), "gm")
    assert got == "0x" + context(d, ALICE, "gm").hex()


def test_leaf_input_gives_the_committed_proofs_public_inputs(d):
    """blob.leaf_input feeds circuit/prepare-leaf.py the same public inputs the committed v1 proof has."""
    b = blob.parse(make_blob(d).split("\n")[2])
    pub = runpy.run_path(str(ROOT / "circuit/prepare-leaf.py"))["prepare"](blob.leaf_input(b))["public"]
    raw = (ROOT / "contracts/test/fixtures/zk-v1/public_inputs").read_bytes()
    assert [int(v) for v in pub] == [int.from_bytes(raw[i:i + 32], "big") for i in range(0, 768, 32)]


def test_unenrolled_key_needs_a_proof(d):
    with pytest.raises(AssertionError, match="no proof"):
        run(d, make_blob(d))


def test_real_key_enrolls_with_proof_then_v1_assertion_refused(d):
    with pytest.raises(RuntimeError, match="assertion signature"):
        run(d, make_blob(d), ROOT / "contracts/test/fixtures/zk-v1")
    assert issueops.cast("call", "--rpc-url", RPC, d["verifier"], "keys(bytes32)(uint256,uint256,uint64,uint32,bool)", LIVE["kid"]).split()[-1] == "true"


def test_tag_then_claim(d):
    k = SoftKey(d)
    assert set(run(d, make_blob(d, soft=k, graffiti="<b>gm</b>"))) == {"checkIn"}
    t = token(d)
    assert "Apple M4 Pro" in t["name"] and t["image"].startswith("data:image/svg+xml;base64,")
    with pytest.raises(RuntimeError, match="no token"):
        issueops.cast("call", "--rpc-url", RPC, d["checkin"], "ownerOf(uint256)(address)", str(int.from_bytes(DEVICE, "big")))
    run(d, make_blob(d, soft=k, graffiti="mine", to=ALICE))
    assert issueops.cast("call", "--rpc-url", RPC, d["checkin"], "ownerOf(uint256)(address)", str(int.from_bytes(DEVICE, "big"))) == ALICE


def test_edited_address_refused(d):
    with pytest.raises(RuntimeError, match="assertion signature"):
        run(d, make_blob(d, soft=SoftKey(d), to="0x000000000000000000000000000000000000bad1", sign_to=ALICE))


def test_replay_refused(d):
    body = make_blob(d, soft=SoftKey(d))
    run(d, body)
    with pytest.raises(RuntimeError, match="assertion replay"):
        run(d, body)


def test_wrong_cdhash_refused(d):
    with pytest.raises(RuntimeError, match="build not admitted"):
        run(d, make_blob(d, soft=SoftKey(d, cdhash=hashlib.sha256(b"another build").digest())))


def test_workflow_commands(d, tmp_path):
    """The workflow's shell steps, with the issue-form body and the deployment file."""
    dep = tmp_path / "deployment.json"
    dep.write_text(json.dumps(d))
    body = make_blob(d, soft=SoftKey(d)).replace("### Blob\n\n", "### Blob\n\n```text\n") + "```\n"
    out = subprocess.run(["python3", str(ROOT / "tools/issueops.py"), "process", str(dep), RPC], input=body, capture_output=True, text=True, check=True,
                         env={**os.environ, "RELAYER_KEY": KEY}).stdout
    (tmp_path / "txs.json").write_text(out)
    comment = subprocess.run(["jq", "-r", "--arg", "e", "https://x", '"Checked on chain:\\n" + ([to_entries[] | "- \\(.key): \\($e)/tx/\\(.value)"] | join("\\n"))',
                              str(tmp_path / "txs.json")], capture_output=True, text=True, check=True).stdout
    assert comment.startswith("Checked on chain:\n- checkIn: https://x/tx/0x")
