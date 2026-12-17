"""The check-in IssueOps steps, run by .github/workflows/checkin.yml and by tests/test_issueops.py on anvil.

issueops.py prove DEPLOYMENT RPC DIR   issue body on stdin; for a key the verifier has not enrolled, proves the leaf checks
                                       into DIR with circuit/prove.sh (no relayer key in this step)
issueops.py process DEPLOYMENT RPC [DIR]   issue body on stdin, RELAYER_KEY in the env; enrolls with DIR's proof, then
                                       checks in; prints the txs
Every call is simulated (cast call) before it is sent; a revert stops the run with the contract's reason."""
import base64, json, os, re, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blob


def cast(*a):
    p = subprocess.run(["cast", *a], capture_output=True, text=True)
    if p.returncode: raise RuntimeError(p.stderr.strip())
    return p.stdout.strip()


def send(rpc, key, to, data):
    cast("call", "--rpc-url", rpc, "--from", cast("wallet", "address", "--private-key", key), to, data)
    r = json.loads(cast("send", "--rpc-url", rpc, "--private-key", key, "--json", to, data))
    assert r["status"] == "0x1", f"transaction {r['transactionHash']} failed"
    return r["transactionHash"]


def parse(body, d):
    m = re.search(r"attest-checkin/2:[A-Za-z0-9+/=]+", body)
    assert m, "no attest-checkin/2 blob in the issue"
    b = blob.parse(m.group(0))
    assert int(b["chainid"]) == d["chainid"] and b["contract"].lower() == d["checkin"].lower(), "the blob is for another deployment"
    return b


def enrolled(d, rpc, b):
    kid = "0x" + base64.b64decode(b["keyId"]).hex()
    return cast("call", "--rpc-url", rpc, d["verifier"], "keys(bytes32)(uint256,uint256,uint64,uint32,bool)", kid).split()[-1] == "true"


def prove(body, d, rpc, out):
    b = parse(body, d)
    if enrolled(d, rpc, b): return
    fixture = Path(out).with_suffix(".json")
    fixture.write_text(json.dumps(blob.leaf_input(b)))
    subprocess.run([str(Path(__file__).resolve().parents[1] / "circuit/prove.sh"), str(fixture), str(out)], check=True, stdout=sys.stderr)


def process(body, d, rpc, key, proof_dir=None):
    b = parse(body, d)
    txs = {}
    if not enrolled(d, rpc, b):
        assert proof_dir and (Path(proof_dir) / "proof").exists(), "the key is not enrolled and there is no proof"
        txs["enrollLeafProof"] = send(rpc, key, d["verifier"], blob.enroll_leaf_proof(b, proof_dir, bytes.fromhex(d["intermediate"][2:])))
    txs["checkIn"] = send(rpc, key, d["checkin"], blob.calls(b, bytes.fromhex(d["intermediate"][2:]))["checkIn"])
    return txs


if __name__ == "__main__":
    d = json.loads(Path(sys.argv[2]).read_text())
    if sys.argv[1] == "prove":
        prove(sys.stdin.read(), d, sys.argv[3], sys.argv[4])
    else:
        assert sys.argv[1] == "process", sys.argv[1]
        print(json.dumps(process(sys.stdin.read(), d, sys.argv[3], os.environ["RELAYER_KEY"], sys.argv[4] if len(sys.argv) > 4 else None)))
