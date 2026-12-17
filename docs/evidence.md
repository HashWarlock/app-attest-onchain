# The App Attest evidence of one notarized build, field by field

Apple's leaf certificate signs a nonce over authData, authData names the CDHash, and the CDHash is the hash of a CodeDirectory whose code-page hashes the registry compares with the approved build. This page follows one real capture through each structure and names the function that checks each field.

The capture is the App Attest key `4695a024…` that the notarized Developer ID copy of the v5 build (`release/CheckIn-macos-arm64.zip`, CDHash `6ca9a2b1…7cc8e501`) made on the Mac mini on 15 Dec 2026. The key enrolled by proof in issue #4 and checked in again in issue #5. The values come from three fixtures in `contracts/test/fixtures/`:

- `v5-capture.json`: the leaf certificate, authData, clientData, intermediate and key id.
- `v5-assertion.json`: the assertion from the blob of issue #5, and the check-in hash it signs, recomputed from the blob's fields with `MacCheckIn.checkinContext`.
- `v5-notarized.json`: the CodeDirectory, page 0, entitlements and bundle-file templates. `tools/cd_args.py` gives the same bytes from the release zip.

`python3 tools/anatomy.py` prints every value below and asserts the links between the structures: the nonce, the key id, the App ID hash, the CDHash in both authData blobs, and the assertion signature under the leaf key. Long hex is shortened to its first and last four bytes.

<img src="evidence.svg" width="100%" alt="Apple's root signs CA 1, which signs a three-day leaf. The leaf's nonce covers authData, whose CDHash is the SHA-256 of the CodeDirectory; the CodeDirectory holds the special-slot and code-page hashes the registry pins, templates or leaves free.">

Two code paths enroll a key. `enroll` checks the leaf in Solidity (`AppleLeaf.parse`, then `AppleAuthData.check` and a P-384 signature check). `enrollLeafProof` takes a proof from the Noir circuit (`circuit/core/src/certificate.nr` and `auth.nr`, called from `leaf_only.nr`) that makes the same checks, and compares the proof's public values with on-chain state in `AppleAttestZK._proofInputs`. Both then call `admit`, which in the deployed verifier (`AppleAttestAnyBuildV1`) requires `CDRegistry.rpOf(cdhash)` to equal the authData's rpIdHash and the CDHash's build to be approved.

## Apple's root signs its intermediate CA, which signs a three-day leaf for the key

The root certificate is not sent. Its P-384 public key is a constant in `AppleEndorsements._rootKey`, and `AppleAttest` refuses enrollments and assertions after `ROOT_NOT_AFTER` (15 Mar 2045). `AppleEndorsements.endorseIntermediate` checks the intermediate, Apple App Attestation CA 1, against that key once; on Base Sepolia it is endorsed under id `0xb4fb4205…8d90`. The capture's intermediate is byte-equal to `circuit/apple-app-attestation-ca1.der`.

| CA 1 field (DER offset) | Value | Checked by |
|---|---|---|
| Subject (159) | CN=Apple App Attestation CA 1, O=Apple Inc., ST=California | `AppleIntermediate.parse` stores sha256 of it; a leaf's issuer must equal it |
| Issuer (43) | CN=Apple App Attestation Root CA | not read; the root signature is what binds it |
| Validity (127) | 18 Mar 2020 18:39:55 to 13 Mar 2030 00:00:00 UTC | `endorseIntermediate` stores both; `enroll` and `enrollLeafProof` require the block time inside |
| Public key (240) | P-384 | `AppleIntermediate.parse` (SPKI bytes fixed) |
| 2.5.29.19 basic constraints (364) | critical, `30060101ff020100` (CA, path length 0) | exact bytes |
| 2.5.29.15 key usage (448) | critical, `03020106` | exact bytes |
| 2.5.29.35, 2.5.29.14 key identifiers | `30168014…e5e58aa1`, `04143ee3…5772e39b` | not read (non-critical) |
| Signature (464) | ecdsa-with-SHA384 | `P384.verify384` under the root key |

The leaf is 1,039 bytes. `AppleLeaf.parse` and `certificate.nr` read it in the same order, reject any critical extension they do not know and ignore unknown non-critical ones.

| Leaf field (DER offset) | Value | Checked by |
|---|---|---|
| Version (8), signature algorithm (21) | v3, ecdsa-with-SHA256 | exact bytes |
| Serial (13) | `01a2806d82ac` | length at most 20 bytes, nothing else |
| Issuer (33) | CN=Apple App Attestation CA 1 | `enroll`: sha256 equals the endorsed subject hash. Proof: public values 22–23, compared with it |
| Validity (114) | 15 Dec 2026 19:56:30 to 18 Dec 2026 19:56:30 UTC | block time inside, at enrollment only. `_storeKey` records CA 1's notAfter (13 Mar 2030) as the key's expiry, so assertions are accepted after the leaf expires |
| Subject (146) | CN=`4695a024…6eb30fef` (the key id), OU=AAA Certification | not read |
| Public key (294) | P-256, x `8089c083…2b1a3939`, y `be94826c…7eb7ede0` | must equal the COSE key in authData; the key id is sha256(04 ‖ x ‖ y) |
| 2.5.29.19 basic constraints (393) | critical, `3000` (not a CA) | exact bytes |
| 2.5.29.15 key usage (407) | critical, `030204f0` | exact bytes |
| 2.5.29.37 extended key usage (423) | 1.2.840.113635.100.4.24 | exact bytes |
| 1.2.840.113635.100.8.5 (445) | tag [1204] `DC9JH5DRMY.dev.dsmack.provider` (the App ID); [4] 13; [1206] 4; [1200]–[1203], [1207], [1209]–[1211], [10] all 0 | not read |
| 1.2.840.113635.100.8.7 (571) | [1400], [1404], [1405] `27.0`; [1403] `26A428`, the build number of macOS 27.0 on the Mac mini; [1401] `1.0.272`; [1418]–[1420] `26.1.428.0.0,0`; [1104] 2; [1406]–[1413] 0; [1026] `macosx` | not read |
| 1.2.840.113635.100.8.2 nonce (781) | `3024a1220420` ‖ `d84e2dc7…63f73bd9` | the 32 bytes must equal sha256(authData ‖ sha256(clientData)) |
| 1.2.840.113635.100.8.6 key ACL (834) | 72 bytes, `3046a344…03020101` | `enroll`: equal to the macOS ACL constant in `AppleAttest`. Proof: its sha256 is public values 14–15, compared with `keyACLSHA256` |
| Signature (921) | ECDSA P-384 over sha256 of the to-be-signed part | `P384.verify` under CA 1's key; in the circuit, `verify` in `leaf_only.nr` |

The CDHash and the validation category are not in the certificate. They are in authData, and the certificate covers authData only through the nonce.

## authData binds the key to the App ID and names the CDHash

At enrollment authData is 280 bytes. `AppleAuthData.check(…, enrollment = true)` and `auth.nr` parse it with the same rules.

| Offset | Field | Value | Checked by |
|---|---|---|---|
| 0 | rpIdHash | `90a07dc6…9157fff6` = sha256(`DC9JH5DRMY.dev.dsmack.provider`) | `admit`: equal to the rpIdHash `CDRegistry` recorded for the CDHash from the copy's `com.apple.application-identifier` entitlement |
| 32 | flags | `0xc0` | bits `0x3e` clear and `0x80` (extensions present) set; at enrollment `0x40` (credential data present) set |
| 33 | counter | 0 | 0 at enrollment |
| 37 | AAGUID | `appattest` followed by seven zero bytes | equal to the verifier's `aaguid`, deployed as `"appattest"` |
| 53 | credential id length | 32 | exact |
| 55 | credential id | `4695a024…6eb30fef` | sha256(04 ‖ x ‖ y) of the leaf key; it is the key id the verifier stores |
| 87 | COSE key, 77 bytes | {1: 2, 3: −7, −1: 1, −2: x, −3: y}: an EC2 key for ES256 on P-256 | byte-equal to `a5010203262001215820 ‖ x ‖ 225820 ‖ y` with the leaf's x and y |
| 164 | extensions, CBOR map of 3 | | unknown keys, duplicates and trailing bytes refused |
| | `apple_cd_hash_hash_01` | `6ca9a2b1…7cc8e501`, 32 bytes | must be 32 bytes; passed to `admit` |
| | `apple_cd_hash_type_01` | `02` | must be 2 (SHA-256) |
| | `apple_validation_category_01` | `06000000`, 6 little-endian | equal to the verifier's category, deployed as 6, or the alternative `AppleAttestRegistryV1` allows on macOS, 3. This Developer ID copy reports 6; the v1 capture, from an Apple Development copy, reports 3 |

clientData is the 32 bytes `503e282a…cf503a05`, which the app chose when it made the key. The nonce in the leaf is sha256(authData ‖ sha256(clientData)) = `d84e2dc7…63f73bd9`.

## Every assertion names the CDHash again

After enrollment the app signs each check-in with an assertion, a CBOR map of `signature` and `authenticatorData`. The one in issue #5 has a 153-byte authData with no credential data, and `AppleAttest.verify` checks it with `AppleAuthData.check(…, enrollment = false)`.

| Offset | Field | Value | Checked by |
|---|---|---|---|
| 0 | rpIdHash | `90a07dc6…9157fff6` | `admit`, as at enrollment |
| 32 | flags | `0xc0` | bits `0x3e` clear, `0x80` set. The `0x40` bit is set although no credential data follows; the assertion path does not read it |
| 33 | counter | 4 | above the counter stored for the key, then stored (`assertion replay` otherwise) |
| 37 | extensions | the same three entries, CDHash `6ca9a2b1…7cc8e501`, category 6 | `admit`; then `MacCheckIn.checkIn` requires `CDRegistry.buildOf(cdhash)` to be the build it pinned and still approved |
| | signature | 71-byte DER ECDSA | P-256 over sha256(authData ‖ context), checked with the precompile at `0x100` against the enrolled key |

The context is `310dde91…c17eee75`, the hash `MacCheckIn.checkinContext` computes from the chain, the contract, the recipient, the chip fields, the device hash and the graffiti. Because the CDHash travels in every assertion, a different program that uses the same key on the same Mac is refused at its next check-in ([threat model](threat-model.md#a-replaced-program-on-the-same-mac-is-caught-at-the-next-assertion)).

## The CDHash is the full SHA-256 of the 703-byte CodeDirectory

The CDHash is sha256 of the CodeDirectory blob, `6ca9a2b1489cb4ec22dcef7c91c08157578c383111abfae637a5872e7cc8e501`. Apple's CDHash lists use its first 20 bytes, `6ca9a2b1489cb4ec22dcef7c91c08157578c3831`. Nothing here truncates: the authData extension carries 32 bytes, `CDRegistry.registerBuild` records the copy under `sha256(cd)`, and the verifier compares the two.

`CDRegistry.measure` reads the header below. "Pinned" means a copy must have the approved build's value; "free" means each signer's copy has its own.

| Offset | Field | Value | Registry |
|---|---|---|---|
| 0x00 | magic | `0xfade0c02` | required |
| 0x04 | length | 0x2bf (703) | must equal the blob length |
| 0x08 | version | 0x20500 | pinned |
| 0x0c | flags | 0x10000 (hardened runtime) | pinned |
| 0x10 | hashOffset | 0x15f | free; locates the slots |
| 0x14 | identOffset | 0x60, identifier `dev.dsmack.provider` | free |
| 0x18 | nSpecialSlots | 7 | at least 7, otherwise free |
| 0x1c | nCodeSlots | 11 | pinned through the code-page hashes |
| 0x20 | codeLimit | 0x2b5c0 (177,600) | pinned |
| 0x24 | hashSize | 32 | must be 32; pinned |
| 0x25 | hashType | 2 (SHA-256) | must be 2; pinned |
| 0x26 | platform | 0 | pinned |
| 0x27 | pageSize | 14 (16,384-byte pages) | must be 14; pinned |
| 0x28, 0x2c | spare2, scatterOffset | 0, 0 | pinned |
| 0x30 | teamOffset | 0x74, team `DC9JH5DRMY` | free |
| 0x34 | spare3 | 0 | pinned |
| 0x38 | codeLimit64 | 0 | pinned |
| 0x40, 0x48, 0x50 | execSegBase, execSegLimit, execSegFlags | 0, 0x14000, 0x1 | pinned |
| 0x58 | runtime | 0x1b0200 (27.2.0, the SDK version) | pinned |
| 0x5c | preEncryptOffset | 0 | pinned (version 0x20500 and up) |

The pinned header fields are the bytes 0x08–0x10, 0x24–0x30 and 0x34–0x60 that `CDRegistry.header` hashes; `compare.py` hashes the same ranges.

## The special slots and code pages are where the registry compares the copy

The hashes start at hashOffset; special slot −n sits n × 32 bytes before it and code page n at n × 32 after it.

| Slot | Hash of | Value | Registry |
|---|---|---|---|
| −1 | `Contents/Info.plist` | `e06ec229…50104d17` | template: sha256(infoPrefix ‖ bundle ID ‖ infoSuffix), bundle ID `dev.dsmack.provider` (268 + 300 bytes around it) |
| −2 | requirements, including the designated requirement that names the signer | `f6e01c96…25053494` | free |
| −3 | `_CodeSignature/CodeResources`, the resource seal: a plist with the hashes of the bundle's sealed files and the rules that say which files are sealed | `3b1f8f43…c41677d8` | template: sha256(resPrefix ‖ base64(profileHash) ‖ resSuffix). Here it lists one file, `embedded.provisionprofile`, profile hash `781cffef…b7bc81b5`. The stapled notarization ticket, `Contents/CodeResources`, is not sealed |
| −4 | application-specific | zero (unused) | not read |
| −5 | XML entitlements | `0e9f6ab9…64905507` | free (slot −7 carries the same entitlements) |
| −6 | | zero (unused) | not read |
| −7 | DER entitlements | `f1294271…516c62ec` | sha256 of the entitlements blob must match; keys, order and values pinned, except the values of the three identity keys |
| 0 | page 0, 16,384 bytes | `6a89a89f…81124999` | sha256(page0) must match; page 0 compared with three fields masked |
| 1–10 | pages 1 to 10; page 10 is the last 13,760 bytes before codeLimit | `0c329249…e35f402d` to `2edb7358…f0237c33` | pinned (keccak of slots 1–10) |

Page 0 holds the Mach-O header and load commands. The three masked fields grow with the signature: the `__LINKEDIT` segment command at offset 0xa00 has vmsize 0x18000 and filesize 0x14300, and `LC_CODE_SIGNATURE` at 0x1390 has datasize 0x4d40. Its dataoff, 0x2b5c0, equals codeLimit and stays pinned.

The DER entitlements have four keys:

| Key | Value | Registry |
|---|---|---|
| `com.apple.application-identifier` | `DC9JH5DRMY.dev.dsmack.provider` | value free; its sha256 is recorded as the copy's rpIdHash, and its bundle part must equal the Info.plist bundle ID |
| `com.apple.developer.devicecheck.app-attest-opt-in` | [`CDhash`] | pinned; this is what puts the CDHash in authData |
| `com.apple.developer.team-identifier` | `DC9JH5DRMY` | value free (10 characters A–Z, 0–9) |
| `keychain-access-groups` | [`DC9JH5DRMY.*`] | value free |

The registry reads slots −1, −3 and −7 and the code pages. It does not read slots −2, −4, −5 and −6, or any slot below −7, which a copy with more than seven special slots would have. [build-rule.md](build-rule.md) gives the reasons for leaving −2 and −5 free.
