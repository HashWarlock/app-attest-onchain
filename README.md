# App Attest on chain: a contract accepts any signer's copy of one public build

A contract accepts an App Attest key only if Apple's evidence names a copy of one public, approved build, and it accepts that build whichever Apple developer team signed the copy. On macOS 27 and iOS 27 Apple's attestation can cover the CDHash, the CodeDirectory hash of the running app, and the build registry here (`CDRegistry`) says which CDHashes are copies of the approved build. The example is `CheckIn.app`: it signs a GitHub handle with its App Attest key, and the check-in contract (`MacCheckIn`) on Base Sepolia accepts the signature only from such a copy.

<img src="docs/how-it-works.svg" width="100%" alt="One public build is approved in the registry, any developer registers a re-signed copy, and a Mac running a copy checks in on Base Sepolia with a key that Apple attests together with the copy's CDHash.">

## Running the app needs an Apple-silicon Mac on macOS 27 with Full Security

Rebuilding also needs Xcode 27.2 (Swift 6.4.2, macOS SDK 27.2) at `/Applications/Xcode.app`. Signing your own copy also needs a paid Apple developer account, [Foundry](https://getfoundry.sh) and a funded Base Sepolia account in its keystore (`me` below). `tools/blob.py` and the tests need `pip install cbor2 eth-abi eth-utils "eth-hash[pycryptodome]" cryptography pytest`.

## The notarized app checks in a Mac through a GitHub issue

1. Download [`release/CheckIn-macos-arm64.zip`](release/CheckIn-macos-arm64.zip), unzip it and open `CheckIn.app` from Finder or with `open`. Started from a shell, App Attest reports itself unsupported.
2. Type your GitHub handle and, if you want the token, an address. Click **Check in**. The app makes an App Attest key if it has none or its 3-day certificate is about to expire, and signs the check-in (and the claim).
3. The app copies the blob to the clipboard and opens a prefilled issue in this repository. Submit it from the account whose handle you typed; the Action refuses any other author.
4. A GitHub Action checks the blob, simulates and sends enroll, check-in and claim from a relayer key, comments the transactions and adds your Mac to the [check-in page](https://safehivemind.github.io/app-attest-onchain/).

On Base Sepolia on 14 Dec 2026, from a Mac mini (M4 Pro), `enroll` used 14,286,315 gas and `checkIn` 259,087 gas (issue #1).

## A build from source matches the release without an Apple account

```sh
./compile.sh
python3 compare.py build/CheckIn.app/Contents/MacOS/checkin release/CheckIn-macos-arm64.zip
```

`compare.py` compares what the registry compares that a build can control: the code pages, the code limit and page 0. The compile must write to that exact path, because the linker derives the binary's UUID from the output path. Two clean builds on the Mac mini were bit-identical and match the notarized release.

## A copy signed under your own Apple team registers without the deployer

Create an App ID with the App Attest capability and a provisioning profile for it, then re-sign the approved executable unchanged and register the copy:

```sh
./build.sh "Apple Development: You (XXXXXXXXXX)" you.provisionprofile TEAMID com.you.checkin release/approved-checkin
(cd contracts && CDS=0xBD3A3A51c17A9685C5c74756481147f7B92Cc901 COPY=../build/cd-args.json forge script script/Register.s.sol --rpc-url https://sepolia.base.org --account me --broadcast)
open build/CheckIn.app
```

`build.sh` replaces `build/`. `registerBuild` admits the copy because its code, entitlement keys, CodeDirectory flags and bundle files match the approved build; your team and bundle ID are recorded against its CDHash. Check in from your copy as above. To submit yourself instead of through the issue:

```sh
open -n -W build/CheckIn.app --args --out "$PWD/blob.txt" HANDLE [ADDRESS]
python3 tools/blob.py blob.txt 0xb4fb420570c9ae811939c8953a785ed10beeca40453a89404f36e87a12b88d90
```

This prints the calldata for `cast send`: `enroll` goes to the verifier, `checkIn` and `claim` to `MacCheckIn`.

## A claim mints one non-transferable token per chip

<img src="docs/token-example.svg" width="160" align="right" alt="A chip die with some cores lit, labelled Apple M4 Pro">

The token ID is the device hash, so one chip holds one token however many App Attest keys it makes. `MacCheckIn.tokenURI` draws the art on chain: a chip die whose lit cores come from the device hash, with the chip name the app read from macOS printed under it. Shown is the token a Mac mini (Apple M4 Pro) claimed on the first deployment. Blockscout shows the image ([that token](https://base-sepolia.blockscout.com/token/0x2bcC9fD3b0BC2F04712b7f1319A7cb9C28AEA844/instance/98776308518767570042137291427771821782614494274784552367436969965355185007381)); BaseScan's Base Sepolia site lists the name and attributes but shows no NFT images, in any metadata format.

<br clear="right">

## The app signs two kinds of message and nothing else

- check-in: `sha256("app-attest-onchain/checkin/1" ‖ chainid ‖ contract ‖ handle ‖ chip ‖ chipId ‖ device)`, repeatable, emits `CheckIn`;
- claim: `sha256("app-attest-onchain/claim/1" ‖ chainid ‖ contract ‖ to ‖ chip ‖ chipId ‖ device)`, one non-transferable token per device.

`device = sha256("app-attest-onchain/device/1" ‖ contract ‖ ECID)`; the ECID never leaves the app. The verifier enforces the assertion counter, so each assertion is used once.

## The build registry pins a copy's code, entitlements and bundle files, and leaves the signer free

`setBuild` measures the approved build. `registerBuild` admits any copy with the same measurement and records its CDHash, its App ID hash (the App Attest RP ID), team and bundle ID. Pinned:

- code pages, the code limit, and page 0 with the three signature-size fields masked;
- the CodeDirectory header fields that change execution (version, flags, hash and page parameters, exec segment, runtime version);
- the DER entitlements, key for key, except the values of application-identifier, team-identifier and keychain-access-groups;
- Info.plist (slot -1) as `infoPrefix ‖ bundleId ‖ infoSuffix`, where the bundle ID must be `[A-Za-z0-9.-]+` and equal the bundle part of the application-identifier;
- `_CodeSignature/CodeResources` (slot -3) as `resPrefix ‖ base64(sha256(embedded.provisionprofile)) ‖ resSuffix`.

The two templates exist because neither file is the same across signers. In the v1 copies, CodeResources differs between the Apple Development and Developer ID copies in one field, the `hash2` of `embedded.provisionprofile`, and an ad hoc re-sign with the same profile reproduces the Apple Development bytes exactly. With the profile hash left open, the rest of the file (the rules, and the absence of any other sealed file) is pinned. Info.plist is written by `build.sh` in plutil's own serialization (sorted keys, tab-indented), so a re-signer who sets the bundle ID with `plutil -replace` and one who substitutes the text get the same bytes.

Free: the CD identifier and team ID, slot -5 (XML entitlements), the profile's contents, the CMS signature, and slot -2 (requirements). The designated requirement names the signer, so it differs between any two copies; the v1 copies show three values under one team and one bundle ID: Apple Development `4738569a…`, Developer ID before export `49aa7302…`, notarized `f6e01c96…`.

## The registry's owner can revoke the build but cannot make the check-in contract accept other code

`setBuild` approves a new build and makes it the current one; earlier approved builds stay approved. `revokeBuild` withdraws an approved build, for one later found unsafe: copies of it can no longer register, the verifier refuses to enroll their keys, and `MacCheckIn` refuses their check-ins and claims. The owner can approve the same build again with `setBuild`. `MacCheckIn` has no owner and pins one build ID at deployment, so the owner can stop it from accepting anything, but cannot make it accept code other than that build.

## Trust rests on Apple and the registry's owner, and on no signer's team

- Apple: its App Attestation CA 1, endorsed in `AppleEndorsements`, and macOS.
- The registry's owner, to approve and revoke builds as above.
- Signers' teams are trusted for nothing: any team's copy of the approved code counts.

## The repository holds the app, the contracts and the checking tools

- `App.swift` is the app. `compile.sh` compiles it to `build/CheckIn.app/Contents/MacOS/checkin`, `build.sh` signs, and `notarize.sh` has Apple notarize a Developer ID copy.
- `compare.py MINE RELEASE_ZIP` applies the registry's rule in Python: an unsigned or ad hoc build is compared on its code, and a signed copy with a profile on every field.
- `contracts/` is a Foundry project: `CDRegistry`, the verifier (`AppleAttestAnyBuildV1`), `MacCheckIn`, `script/Deploy.s.sol` and `script/Register.s.sol`. Tests use the real v1 copies and a real v1 key from the mini. The contracts come from dsmack at commit `3d5a11a` (`contracts/src/CDRegistry.sol`, `AppleAttestRegistryV1.sol`, and `app-attest/contracts/src` as `contracts/src/attest/`), with two CDRegistry changes: the bundle-file templates and `revokeBuild`.
- `tools/cd_args.py APP` prints `setBuild`/`registerBuild` arguments for a signed .app; `tools/blob.py` turns the app's blob into calls; `tools/issueops.py` is what the Action runs.
- `.github/` holds the issue form and the workflow, which also rebuilds the check-in page from chain state.
- `./test.sh` runs the forge tests, the IssueOps tests on anvil, and `compare.py` on `release/approved-checkin` against the notarized release.

## The contracts were deployed on Base Sepolia on 2026-12-14

Approved build: the Apple Development copy of `release/approved-checkin`, CDHash `0x42d0468685549363bc348e9fe7a2ca25de62483065f8a270ce90001b55a95ff8`, build id `0xeab70f88999af389dc82713f2d42e36434f83480ee3e90dd126ccf31dd706912`. The notarized Developer ID copy in `release/` (CDHash `0x14d0a217ceabd8a63c7ebc47b95b5dd12d750f057d2f77c37b897d2130ba9936`, ticket stapled) is registered as a copy of it. Both were built on a Mac mini (M4 Pro) with Xcode 27.2, and a clean `./compile.sh` in another directory matches the release under `compare.py`.

| Contract or step | Address | Tx |
|---|---|---|
| CDRegistry | `0xBD3A3A51c17A9685C5c74756481147f7B92Cc901` | `0xc8ea5397484d2467967c8b084d0cb77d49630d334124f9c9eedb03e8348b89e6` |
| `setBuild` (approved build) | | `0x4654060aec5ffc25790baba3cce857e0a65961b05f76021e2e56b48524ec8b1c` |
| `registerBuild` (approved copy) | | `0xa05171e5d59ac379e4320e2af59ea34d1c510c3b03efc65dcb4d61f305e56d57` |
| `registerBuild` (notarized copy) | | `0xc02507ee2717ec9ea99a472e90eaa759bdec9c24ac719de9978fe007c916fb87` |
| AppleAttestAnyBuildV1 (`registry` = MacCheckIn) | `0x05139f4Bb2e24Ea4f98B9C7BaC032D9aEa1Af784` | `0x9c39312ad337f0efe59422d78dbe1d5d2c09a12fe1f6e0cc9305d52378bb0405` |
| MacCheckIn | `0x66e93cA017D15502127070A35d895FA97FC17A72` | `0xfa6557328e44740c5708cd8c9f39e1207460611ff63265f4f462c4146c54af6b` |

The verifier uses the existing AppleEndorsements `0xb3263f9B42F42d0F8cCABB7014b2EE189580dd81` and its endorsement of Apple's App Attestation CA 1 (`0xb4fb4205…8d90`). The Action's relayer is `0xD7dC459Efa83D24900f21cB1d69FD743Ba71eC4e`.

Earlier deployments, no longer used: a build that read its deployment file from safehivemind/no-oem-experiments, approved in the same CDRegistry (build id `0x5a74d63a…1b12`, MacCheckIn `0x4Fd29e3d07A1A21F41602d333BD347A85A05687A`); and the first version without `revokeBuild`, under the name Guestbook (CDRegistry `0x7E033A054E02eB1393EBC83ADa9698d8232A38E1`, Guestbook `0x2bcC9fD3b0BC2F04712b7f1319A7cb9C28AEA844`).
