# What each party can do to the check-in

The check-in is small on purpose, so that everything anyone can do to it can be listed. A Mac runs `CheckIn.app`, the app signs one message with its App Attest key, and `MacCheckIn` on Base Sepolia either accepts it or reverts. This page goes through the parties one at a time: what each controls, what it can do with that, and what the contracts stop it from doing. The rule for re-signed copies is in [build-rule.md](build-rule.md).

## The signed message names the Mac, the contract and nothing the user cannot see

The app signs

```
sha256("app-attest-onchain/checkin/2" ‖ chainid ‖ MacCheckIn address ‖ to ‖ chip ‖ chipId ‖ device ‖ graffiti)
```

with its App Attest key. `chip` is the CPU name macOS reports (`machdep.cpu.brand_string`), `chipId` is the `chip-id` property of `IODeviceTree:/chosen`, and `device` is `sha256("app-attest-onchain/device/1" ‖ MacCheckIn address ‖ ECID)`, where the ECID is the chip's unique ID (`unique-chip-id`). The app sends the hash, not the ECID, and because the contract address is hashed in, two contracts see different device values for the same Mac. The hash does not keep the ECID secret. The salt is public and the ECID is short (the Mac mini's has 52 significant bits, and chip IDs commonly encode lot, wafer and die position), so a GPU search recovers the ECID behind every token in a contract, and anyone who knows a Mac's ECID, which Apple and repair and device-management records hold, can confirm its token with one hash. Treat `device` as public. A secret salt would need a key service that verifies the App Attest assertion before computing the ID; the check-in does not use one. `to` is the address that should receive the Mac's token, or zero, and `graffiti` is up to 64 bytes of text the user typed.

Apple's assertion signs this hash together with authenticator data that carries the running copy's CDHash and a counter. The verifier checks the signature against a key it enrolled from Apple's attestation, requires the counter to increase, and reports the CDHash. `MacCheckIn` requires that CDHash to be registered under the one build it pinned at deployment, and that build to still be approved.

## A user needs no wallet, and no key is made for one

A check-in with `to` = 0 records the Mac and its graffiti in a `CheckIn` event and in the contract, whose `tokenURI` draws the Mac's image from them, and mints nothing. Neither the app nor the relay creates a wallet key for the user; the only key in the flow is the app's App Attest key, which lives in the Secure Enclave, can sign only through `DCAppAttestService`, and holds nothing on chain. The first check-in from that Mac that names a nonzero `to` mints the Mac's token to it, with the graffiti of that check-in. Later check-ins naming an address are recorded and mint nothing.

So the right to claim a Mac's token belongs to whoever can run a copy of the approved build on that Mac, until someone does. A Mac sold before its owner claims carries the unclaimed token with it, and anyone with a login on the Mac can claim first. That is the identity the token stands for: a chip running the approved code, not a person.

## Apple is trusted for everything the attestation says

Apple's App Attestation root is compiled into the verifier, and `AppleEndorsements` holds its intermediate, which anyone can submit and the contract checks against the root. Apple signs every copy of the app (Apple Development, Developer ID or another team's), runs the Secure Enclave and macOS, and decides when a Mac can use its key: only under Full Security with System Integrity Protection on, booting a macOS that Apple currently signs. The chip facts come from the macOS kernel. If Apple's attestation lies, nothing here catches it.

Apple does not decide which build counts. The contracts would accept a copy of the approved build signed by any team Apple has issued a certificate to.

## The proof path adds the circuit and its setup to what is trusted

The relay enrolls new keys with `enrollLeafProof`, which accepts a Noir proof of the leaf certificate checks instead of running them in Solidity ([circuit/](../circuit/)). A key enrolled that way is trusted only as far as the circuit checks what `enroll` checks, the Honk verifier at `0x33c3B28E4E6cD8252aB109285ED63506cd0b4751` is the one generated for that circuit, and Aztec's universal setup (the Ignition ceremony) destroyed its secret. `ZkEnrollTest` enrolls the same real key both ways and gets the same key ID, and edited proofs or public values are refused, but the circuit has not been audited. The Solidity `enroll` stays on the same verifier for anyone who would rather pay the gas than trust the circuit.

## The registry's owner can switch the check-in off but cannot change what it accepts

`CDRegistry` has one owner key, ours. It can call `setBuild` to approve another build and `revokeBuild` to withdraw one. `MacCheckIn` has no owner, no admin function and no upgrade path, and pins one build ID in its constructor. A new `setBuild` does not move it: copies of the pinned build still register and still check in. `revokeBuild` on the pinned build stops new copies registering, stops the verifier enrolling their keys and makes `MacCheckIn` refuse their check-ins, so the owner can switch the check-in off. There is no build for it to fall back to, so revoking cannot make it accept other code.

The owner also chose the approved build in the first place. That choice can be checked without trusting it: `compile.sh` builds the executable without an Apple account and `compare.py` compares the result with the release on the fields the registry pins.

## The relay can refuse or delay a check-in, and cannot forge one

The GitHub issue and Action exist for users without a wallet or testnet ETH. The Action parses the blob, proves the certificate checks for a key the verifier has not enrolled, simulates `enrollLeafProof` and `checkIn`, and sends them from a relayer key. Since the contract checks Apple's evidence itself, the relay cannot change the graffiti, redirect the token to another address or check in a Mac that did not sign: any edit breaks the assertion. It can drop or delay an issue, and it learns what the issue shows, which is the blob, published in the issue anyway. Anyone can skip it and submit the same blob from their own account with `tools/blob.py` and `cast send`; the contract does not care who sends the transaction.

The Action does not check the GitHub account that opened the issue. Nothing in the message refers to GitHub.

## A replayed or edited blob is refused

Each assertion carries Apple's counter and the verifier requires it to increase per key, so a blob submitted twice fails the second time (`assertion replay`). The hash includes the chain ID and the contract address, so a blob made for one deployment is refused by any other. Changing `to`, `graffiti`, `chip`, `chipId` or `device` changes the hash and fails the signature. These cases are tested in `contracts/test/MacCheckIn.t.sol` and, through the Action's own code path, in `tests/test_issueops.py`.

## The app trusts our repository for which contract to sign for

Each run, the app fetches `contracts/deployments/base-sepolia.json` from this repository's main branch and signs for the `checkin` address in it. Whoever controls the repository can point new check-ins at a different contract. That cannot make an existing contract accept anything, because the contract address is in the signed hash, but it decides where new check-ins go. The app also reads `https://sepolia.base.org` to learn whether its key is already enrolled; a wrong answer makes it either keep a key whose 3-day certificate has expired, so the relay's `enrollLeafProof` fails, or make a new key it did not need. Neither lets anything through the contract.

## A replaced program on the same Mac is caught at the next assertion

The App Attest key belongs to the app ID on that Mac, not to one executable. A different program signed under the same app ID can use the key, but its assertions carry its own CDHash, which the registry does not map to the approved build. This was tested on a Mac and an iPhone: the replacement produced a valid assertion under the old key, and the assertion named the new code ([Mac results](https://github.com/safehivemind/no-oem-experiments/tree/main/attestation-browsers/macos-app-attest), [iPhone results](https://github.com/safehivemind/no-oem-experiments/tree/main/data/ios)). So `MacCheckIn` checks the CDHash on every assertion, not only at enrollment.

For the same reason the App Attest key is never handed to anything that trusts a key after one check. Whoever signs a copy controls its app ID, so they could run the approved build once, then swap in their own program and keep using the key. `AppAttestIVerifier` returns instead the key the app made in memory at launch and signed in an assertion naming the approved build. A swapped program cannot read the old process's memory, and a key it makes is signed in an assertion with its own CDHash. The launch key dies with the process: the app does not store it, because a Keychain item is readable by any program in the signer's access group.

## What the attestation does not cover

- macOS itself. App Attest names the OS version and build in Apple's certificate and, on a Mac, ties the key to Full Security and SIP; it does not measure the kernel. With root on the Mac, SIP and the hardened runtime are what keep a debugger out of the app.
- Memory encryption. An app's memory on a Mac is not encrypted. Apple silicon puts the memory inside the chip's package, so the bus interposers that have broken TDX and SEV-SNP have nothing to clip onto, but no attestation states this.
- Anything outside the main executable's CodeDirectory and the bundle files the registry pins. The check-in app downloads no code; an app that loads models, plugins or scripts has to enforce its own policy on them.
