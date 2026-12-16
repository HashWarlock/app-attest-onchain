"""The app's blob and the contract calls it makes.

blob = "attest-checkin/2:" + base64(JSON) with keys chainid, contract, to (zero address if none), graffiti, chip,
chipId, device, keyId, and base64 fields cert (the attestation's leaf certificate), authData and clientData (what
enroll checks; the intermediate is endorsed on chain and the receipt is not sent) and checkin (CBOR assertion).

python3 tools/blob.py BLOB_FILE INTERMEDIATE_ID   ->  JSON {blob fields..., enroll, checkIn} as 0x calldata
"""
import base64, json, sys

import cbor2
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from eth_abi import encode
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


if __name__ == "__main__":
    b = parse(open(sys.argv[1]).read())
    json.dump({**{k: b[k] for k in ("chainid", "contract", "to", "graffiti")},
               **calls(b, bytes.fromhex(sys.argv[2].removeprefix("0x")))}, sys.stdout, indent=1)
