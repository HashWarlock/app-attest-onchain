# A Noir proof of the App Attest certificate checks cuts enrollment from 14.5M to 4.5M gas

Enrolling a key in Solidity costs about 14.5M gas, most of it the P-384 signature on Apple's leaf certificate. `attest_leaf` proves the same leaf checks off chain: the leaf's SHA-256/P-384 signature under Apple's intermediate, strict DER and the extension policy, the nonce, and the enrollment authData. The verifier's `enrollLeafProof` checks the proof with the leaf circuit's Honk verifier, then applies the same checks as `enroll` to the 24 public values: the intermediate is one endorsed in `AppleEndorsements`, the certificate is in its validity window, the CDHash is registered under an approved build with the App ID the registry recorded, and the key is new. Assertions after enrollment are checked directly with Base's P-256 precompile either way.

```sh
./prove.sh fixture.json out/     # out/proof, out/public_inputs
```

`fixture.json` holds hex `cert`, `auth` (authData), `clientData` and `intermediate` (`apple-app-attestation-ca1.der`); `tools/blob.py` makes it from the app's blob (`leaf_input`). Proving needs nargo 1.0.0-beta.17 and bb 3.0.3; other versions give another verification key, which the deployed verifier refuses. It took 59 s and 3 GB on a 12-core Linux machine once the Noir dependencies were fetched. The check-in Action installs both (pinned by sha256) and proves in a step that does not hold the relayer key; on GitHub's runner that step took 2 min 14 s, fetching the dependencies and bb's reference string included (issue #4).

The circuit is from dsmack (`app-attest/circuit`, commit `db73b95`) and uses zkPassport's `noir-ecdsa` and `noir-bignum`. `verifier/HonkVerifierLeaf.sol` is the Solidity verifier bb generated for its key; compiled with solc 0.8.27 (optimizer runs 1) and linked to its `ZKTranscriptLib`, it is deployed on Base Sepolia at `0x33c3B28E4E6cD8252aB109285ED63506cd0b4751` (library `0x36C670e2388F97DB69D682dC9032D4bF174DC159`), and the contract tests run that deployed code. The proof system uses Aztec's universal setup (the Ignition ceremony), which is trusted to have destroyed its secret.

| Public values | |
|---|---|
| 0–1 | App ID hash (rpIdHash) |
| 2–3 | CDHash |
| 4–5 | SHA-256 of clientData |
| 6–9 | The new key's P-256 x and y |
| 10–11 | Leaf notBefore and notAfter |
| 12 | AAGUID |
| 13 | Validation category (signing kind) |
| 14–15 | SHA-256 of the key-ACL extension |
| 16–21 | Intermediate P-384 key |
| 22–23 | SHA-256 of the issuer name |
