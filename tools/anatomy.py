"""Print the v5 notarized build's App Attest evidence (docs/evidence.md) from contracts/test/fixtures/v5-*.json, asserting each link."""
import cbor2, hashlib, io, json
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

F = Path(__file__).resolve().parents[1] / "contracts/test/fixtures"
cap, asr, nb = ({k: bytes.fromhex(v[2:]) if v.startswith("0x") else v for k, v in json.loads((F / f"v5-{n}.json").read_text()).items()} for n in ("capture", "assertion", "notarized"))
sha = lambda b: hashlib.sha256(b).digest()
ab = lambda b: b.hex() if len(b) <= 8 else f"{b[:4].hex()}…{b[-4:].hex()} ({len(b)} B)"
be = lambda b, o, n=4: int.from_bytes(b[o:o + n], "big")
fmt = lambda d: {k: ab(v) if isinstance(v, bytes) else v for k, v in d.items()}
def der(b, i):  # tag number, contents start, end
    t, i = b[i] & 0x1f, i + 1
    if t == 0x1f:
        t = 0
        while b[i] & 0x80: t, i = t << 7 | b[i] & 0x7f, i + 1
        t, i = t << 7 | b[i], i + 1
    n, i = b[i], i + 1
    if n & 0x80: n, i = be(b, i, n & 0x7f), i + (n & 0x7f)
    return t, i, i + n
def tagged(b):  # Apple's 1.2.840.113635.100.8.5 and 8.7: SEQUENCE of [tag] EXPLICIT (INTEGER | OCTET STRING)
    _, i, end, out = *der(b, 0), {}
    while i < end: t, s, i = der(b, i); _, vs, ve = der(b, s); out[t] = b[vs:ve].decode() if b[s] == 4 else be(b, vs, ve - vs)
    return out
def auth(a, enroll):
    dec = cbor2.CBORDecoder(io.BytesIO(a[87 if enroll else 37:]))
    print(f"rpIdHash {ab(a[:32])}  flags {a[32]:#04x}  counter {be(a, 33)}" + (f"\nAAGUID {a[37:53]!r}  credIdLen {be(a, 53, 2)}  credId {ab(a[55:87])}  COSE {fmt(dec.decode())}" if enroll else ""))
    ext = dec.decode(); print("extensions", fmt(ext)); return ext
leaf, ca = (x509.load_der_x509_certificate(cap[k]) for k in ("cert", "intermediate"))
ext = {e.oid.dotted_string: e for e in leaf.extensions}
for c in (ca, leaf):
    print(c.subject.rfc4514_string(), "| issuer", c.issuer.rfc4514_string(), "|", c.not_valid_before_utc, "->", c.not_valid_after_utc)
    for e in c.extensions:
        v = e.value.value if isinstance(e.value, x509.UnrecognizedExtension) else e.value.public_bytes()
        print(f"  {e.oid.dotted_string:24} {'critical ' if e.critical else ''}{tagged(v) if e.oid.dotted_string[-2:] in ('.5', '.7') else ab(v)}")
p, nonce = leaf.public_key().public_numbers(), sha(cap["auth"] + sha(cap["clientData"]))
assert ext["1.2.840.113635.100.8.2"].value.value[6:] == nonce and sha(b"\4" + p.x.to_bytes(32, "big") + p.y.to_bytes(32, "big")) == cap["kid"]
assert sha(tagged(ext["1.2.840.113635.100.8.5"].value.value)[1204].encode()) == cap["auth"][:32]
print(f"leaf key x {p.x:064x} y {p.y:064x}\nnonce = sha256(authData || sha256(clientData)) = {nonce.hex()}\n\n# authData (enrollment)"); e1 = auth(cap["auth"], True)
m = cbor2.loads(asr["assertion"]); print(f"\n# assertion: signature {len(m['signature'])} B, context {asr['context'].hex()}"); e2 = auth(m["authenticatorData"], False)
leaf.public_key().verify(m["signature"], sha(m["authenticatorData"] + asr["context"]), ec.ECDSA(hashes.SHA256()))
cd = nb["cd"]; ho, ns, nc = be(cd, 0x10), be(cd, 0x18), be(cd, 0x1c); s0 = lambda o: cd[be(cd, o):].split(b"\0")[0].decode()
assert sha(cd) == nb["cdhash"] == e1["apple_cd_hash_hash_01"] == e2["apple_cd_hash_hash_01"]
print(f"\n# CodeDirectory {len(cd)} B, sha256 {sha(cd).hex()}, first 20 B {sha(cd)[:20].hex()}\nidentifier {s0(0x14)}, team {s0(0x30)}, last page {be(cd, 0x20) - (nc - 1) * (1 << cd[0x27])} B")
for o, n, k in [(0, 4, "magic"), (4, 4, "length"), (8, 4, "version"), (12, 4, "flags"), (16, 4, "hashOffset"), (20, 4, "identOffset"), (24, 4, "nSpecialSlots"), (28, 4, "nCodeSlots"), (32, 4, "codeLimit"), (36, 1, "hashSize"), (37, 1, "hashType"), (38, 1, "platform"), (39, 1, "pageSize (log2)"), (40, 4, "spare2"), (44, 4, "scatterOffset"), (48, 4, "teamOffset"), (52, 4, "spare3"), (56, 8, "codeLimit64"), (64, 8, "execSegBase"), (72, 8, "execSegLimit"), (80, 8, "execSegFlags"), (88, 4, "runtime"), (92, 4, "preEncryptOffset")]:
    print(f"  {o:#04x} {k:16} {be(cd, o, n):#x}")
for i in range(-ns, nc): print(f"  slot {i:3} {ab(cd[ho + 32 * i:ho + 32 * i + 32])}")
pg = nb["page0"]; le = lambda o, n: int.from_bytes(pg[o:o + n], "little"); o, cmds = 32, {}
for _ in range(le(16, 4)): cmds[(le(o, 4), pg[o + 8:o + 18])] = o; o += le(o + 4, 4)
lk, cs = cmds[(0x19, b"__LINKEDIT")], next(v for (c, _), v in cmds.items() if c == 0x1d)
print(f"page 0 masked: __LINKEDIT@{lk:#x} vmsize {le(lk + 32, 8):#x} filesize {le(lk + 48, 8):#x}; LC_CODE_SIGNATURE@{cs:#x} dataoff {le(cs + 8, 4):#x} datasize {le(cs + 12, 4):#x}")
