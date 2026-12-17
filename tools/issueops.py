"""The check-in IssueOps steps, run by .github/workflows/checkin.yml and by tests/test_issueops.py on anvil.

issueops.py prove DEPLOYMENT RPC DIR   issue body on stdin; for a key the verifier has not enrolled, proves the leaf checks
                                       into DIR with circuit/prove.sh (no relayer key in this step)
issueops.py process DEPLOYMENT RPC [DIR]   issue body on stdin, RELAYER_KEY in the env; enrolls with DIR's proof, then
                                       checks in; prints the txs
issueops.py render DEPLOYMENT RPC EXPLORER NFT_EXPLORER > index.html     the page, from chain events only
Every call is simulated (cast call) before it is sent; a revert stops the run with the contract's reason."""
import base64, html, json, os, re, subprocess, sys
from pathlib import Path

from eth_abi import decode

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


def view(d, rpc, sig, *a):
    return cast("call", "--rpc-url", rpc, d["checkin"], sig, *a).split()[0]


def render(d, rpc, explorer, nft_explorer):
    n = int(view(d, rpc, "checkInCount()(uint256)"))
    blocks = sorted({view(d, rpc, "checkInBlocks(uint256)(uint256)", str(i)) for i in range(n)}, key=int)
    logs = [l for blk in blocks for l in json.loads(cast("logs", "--rpc-url", rpc, "--json", "--from-block", blk, "--to-block", blk,
                                                         "--address", d["checkin"], "CheckIn(bytes32,address,bytes32,uint32,bytes32,string)"))]
    assert len(logs) == n, f"{n} check-ins on chain, {len(logs)} logs found"
    rows = []
    for l in logs:
        to, chip, chip_id, cdhash, graffiti = decode(["address", "bytes32", "uint32", "bytes32", "string"], bytes.fromhex(l["data"][2:]))
        device, tx = l["topics"][1], l["transactionHash"]
        owner = view(d, rpc, "owners(uint256)(address)", str(int(device, 16)))
        uri = decode(["string"], bytes.fromhex(cast("call", "--rpc-url", rpc, d["checkin"], "tokenURI(uint256)", str(int(device, 16)))[2:]))[0]
        img = json.loads(uri.split(",", 1)[1])["image"]
        token = "" if int(owner, 16) == 0 else f'<a href="{nft_explorer}/token/{d["checkin"]}/instance/{int(device, 16)}">{owner[:8]}…</a>'
        rows.append(f'<tr><td><img src="{img}" width="80" alt=""></td><td><code>{device[:10]}</code></td><td>{html.escape(chip.rstrip(bytes(1)).decode("ascii", "replace"))}</td>'
                    f'<td>{html.escape(graffiti)}</td><td>{token}</td><td><code>0x{cdhash.hex()[:8]}</code></td>'
                    f'<td><a href="{explorer}/tx/{tx}">{tx[:10]}</a></td></tr>')
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>Attested Mac check-ins</title></head><body>"
            f"<h1>Macs that checked in through the attested app</h1><p>MacCheckIn contract <a href=\"{explorer}/address/{d['checkin']}\">{d['checkin']}</a>. "
            "Each row is a CheckIn event: an App Attest assertion from a copy of the approved build, checked on chain. "
            "Device is a hash of the chip's unique ID; Image is the Mac's token image from tokenURI, claimed or not; Token shows who holds the token, if it was claimed.</p>"
            "<table><tr><th>Image</th><th>Device</th><th>Chip</th><th>Graffiti</th><th>Token</th><th>App CDHash</th><th>Tx</th></tr>"
            + "".join(reversed(rows)) + "</table></body></html>\n")


if __name__ == "__main__":
    d = json.loads(Path(sys.argv[2]).read_text())
    if sys.argv[1] == "prove":
        prove(sys.stdin.read(), d, sys.argv[3], sys.argv[4])
    elif sys.argv[1] == "process":
        print(json.dumps(process(sys.stdin.read(), d, sys.argv[3], os.environ["RELAYER_KEY"], sys.argv[4] if len(sys.argv) > 4 else None)))
    else:
        sys.stdout.write(render(d, sys.argv[3], sys.argv[4], sys.argv[5]))
