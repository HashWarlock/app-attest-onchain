"""The app's blob and the contract calls it makes.

blob = "attest-checkin/2:" + base64(JSON) with keys chainid, contract, to (zero address if none), graffiti, chip,
chipId, device, keyId, memberKey (this launch's in-memory P-256 key, 0x04 || x || y), and base64 fields cert (the attestation's leaf certificate), authData and clientData (what
enroll checks; the intermediate is endorsed on chain and the receipt is not sent), checkin and member (CBOR assertions; member signs sha256("app-attest-onchain/member/1" || chainid || memberKey)).

python3 tools/blob.py BLOB_FILE INTERMEDIATE_ID   ->  JSON {blob fields..., enroll, checkIn} as 0x calldata
enroll checks Apple's certificates in Solidity; enroll_leaf_proof takes a proof of the same checks from circuit/prove.sh.
"""
import base64, json, sys
from pathlib import Path

import cbor2
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from eth_abi import decode, encode
from eth_utils import keccak

PREFIX = "attest-checkin/2:"


def call(sig, types, values):
    return "0x" + (keccak(text=sig)[:4] + encode(types, values)).hex()


def parse(text):
    text = text.strip()
    assert text.startswith(PREFIX), "not an attest-checkin/2 blob"
    return json.loads(base64.b64decode(text[len(PREFIX):], validate=True))


def proof(key_id, assertion):
    m = cbor2.loads(assertion)
    r, s = decode_dss_signature(m["signature"])
    return encode(["bytes32", "bytes", "uint256", "uint256"], [key_id, m["authenticatorData"], r, s])


def calls(b, intermediate_id):
    d = lambda k: base64.b64decode(b[k], validate=True)
    x = lambda k: bytes.fromhex(b[k].removeprefix("0x"))
    kid = d("keyId")
    out = {"keyId": "0x" + kid.hex(),
           "enroll": call("enroll(bytes,bytes,bytes,bytes32)", ["bytes", "bytes", "bytes", "bytes32"],
                          [d("cert"), d("authData"), d("clientData"), intermediate_id]),
           "checkIn": call("checkIn(address,bytes32,uint32,bytes32,string,bytes)", ["address", "bytes32", "uint32", "bytes32", "string", "bytes"],
                           [b["to"], x("chip"), int(b["chipId"], 16), x("device"), b["graffiti"], proof(kid, d("checkin"))])}
    return out


def member_proof(b):
    """AppAttestIVerifier's proof: the member assertion with the key it signs."""
    return "0x" + encode(["bytes32", "bytes", "uint256", "uint256", "bytes"], list(decode(["bytes32", "bytes", "uint256", "uint256"],
        proof(base64.b64decode(b["keyId"]), base64.b64decode(b["member"])))) + [bytes.fromhex(b["memberKey"][2:])]).hex()


def leaf_input(b):
    """The fixture circuit/prove.sh takes: the attestation's leaf, authData and clientData, and Apple's intermediate."""
    h = lambda k: base64.b64decode(b[k], validate=True).hex()
    ca = (Path(__file__).resolve().parents[1] / "circuit/apple-app-attestation-ca1.der").read_bytes().hex()
    return {"cert": h("cert"), "auth": h("authData"), "clientData": h("clientData"), "intermediate": ca}


def enroll_leaf_proof(b, proof_dir, intermediate_id):
    proof, raw = (Path(proof_dir) / "proof").read_bytes(), (Path(proof_dir) / "public_inputs").read_bytes()
    w = [int.from_bytes(raw[i:i + 32], "big") for i in range(0, 768, 32)]
    j = lambda i: (w[i] << 128 | w[i + 1]).to_bytes(32, "big")
    p = (j(0), j(2), j(4), w[6] << 128 | w[7], w[8] << 128 | w[9], w[10], w[11], w[12].to_bytes(16, "big"), w[13], j(14))
    return call("enrollLeafProof(bytes,bytes,(bytes32,bytes32,bytes32,uint256,uint256,uint64,uint64,bytes16,uint32,bytes32),uint128[6],bytes32)",
                ["bytes", "bytes", "(bytes32,bytes32,bytes32,uint256,uint256,uint64,uint64,bytes16,uint32,bytes32)", "uint128[6]", "bytes32"],
                [proof, base64.b64decode(b["clientData"], validate=True), p, w[16:22], intermediate_id])


if __name__ == "__main__":
    b = parse(open(sys.argv[1]).read())
    json.dump({**{k: b[k] for k in ("chainid", "contract", "to", "graffiti")},
               **calls(b, bytes.fromhex(sys.argv[2].removeprefix("0x")))}, sys.stdout, indent=1)
