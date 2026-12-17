# App Attest on chain: a contract accepts any signer's copy of one public build

A contract accepts an App Attest key only if Apple's evidence names a copy of one public, approved build, and it accepts that build whichever Apple developer team signed the copy. On macOS 27 and iOS 27 Apple's attestation can cover the CDHash, the CodeDirectory hash of the running app, and the build registry here (`CDRegistry`) says which CDHashes are copies of the approved build. The example is `CheckIn.app`: it signs a check-in for the Mac it runs on with its App Attest key, and the check-in contract (`MacCheckIn`) on Base Sepolia accepts the signature only from such a copy.

App Attest ordinarily names an app by its App ID, the signing team's ID followed by a bundle ID. A contract that accepts an App ID accepts whichever program that team signs under it next, and a second program signed under the same App ID can use the first one's key on the same Mac ([tested on a Mac and an iPhone](docs/threat-model.md#a-replaced-program-on-the-same-mac-is-caught-at-the-next-assertion)). A list of accepted CDHashes fixes the program, but the CodeDirectory also carries the signer's identity, so re-signing the same code gives a different CDHash and the list admits only the copies its owner added. `CDRegistry` compares the parts of a copy that signing leaves alone, so any developer can sign the approved executable under their own Apple team and register that copy without the registry's owner. [docs/erc733.md](docs/erc733.md) maps the repository onto [ERC-733](https://draft.erc733.org) as an attestation-layer instance.

<img src="docs/how-it-works.svg" width="100%" alt="One public build is approved in the registry, any developer registers a re-signed copy, and a Mac running a copy checks in on Base Sepolia with a key that Apple attests together with the copy's CDHash.">

## The notarized app checks in a Mac through a GitHub issue

The app runs on an Apple-silicon Mac on macOS 27 with Full Security.

1. Download [`release/CheckIn-macos-arm64.zip`](release/CheckIn-macos-arm64.zip), unzip it and open `CheckIn.app` from Finder or with `open`. Started from a shell, App Attest reports itself unsupported.
2. Optionally type graffiti (up to 64 bytes) and an address for your Mac's token, and click **Check in**. The app reads the chip's name, its chip-id and a hash of its unique chip ID (ECID) from macOS, and signs them with your graffiti and address. It keeps its App Attest key once the verifier has enrolled it, and makes a new one only when it has none, or when one the verifier has not enrolled has under an hour left on its 3-day certificate.
3. The app copies the blob to the clipboard and opens a prefilled issue in this repository. Submit it from any GitHub account.

A GitHub Action then checks the blob. For a key the verifier has not enrolled, it proves Apple's certificate checks with the Noir circuit in [`circuit/`](circuit/) and sends `enrollLeafProof`; then it simulates and sends `checkIn` from a relayer key, comments the transactions and adds your Mac to the [check-in page](https://safehivemind.github.io/app-attest-onchain/). You need no wallet to check in. If you leave the address empty, the check-in only records your Mac and graffiti; check in again later with an address to claim the token.

On Base Sepolia on 16 Dec 2026, on the deployment before the current one, a Mac mini (M4 Pro) checked in without an address (issue #4: `enrollLeafProof` 4,507,317 gas, `checkIn` 256,062 gas; proving took 2 min 14 s on the Action's runner), then again with one, reusing its enrolled key (issue #5: `checkIn` with the mint, 323,105 gas). On the deployment before that, the same key enrolled in Solidity with `enroll` used 14,520,888 gas (issue #2). [circuit/README.md](circuit/README.md) says what the proof covers and what proving needs.

## Rebuilding needs Xcode 27.2, and signing a copy needs a paid Apple developer account

Rebuilding needs Xcode 27.2 (Swift 6.4.2, macOS SDK 27.2) at `/Applications/Xcode.app`. Signing your own copy also needs a paid Apple developer account, [Foundry](https://getfoundry.sh) and a funded Base Sepolia account in its keystore (`me` below). `tools/blob.py` and `./test.sh` need `pip install cbor2 eth-abi eth-utils "eth-hash[pycryptodome]" cryptography pytest`, and `./test.sh` also needs Foundry; neither needs a Mac.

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
open -n -W build/CheckIn.app --args --out "$PWD/blob.txt" [GRAFFITI [ADDRESS]]
python3 tools/blob.py blob.txt 0xb4fb420570c9ae811939c8953a785ed10beeca40453a89404f36e87a12b88d90
```

This prints the calldata for `cast send`: `enroll` goes to the verifier and `checkIn` to `MacCheckIn`. `enroll` checks Apple's certificates in Solidity; to enroll with a proof instead, run `circuit/prove.sh` on `blob.leaf_input(...)` and send `blob.enroll_leaf_proof(...)`, as `tools/issueops.py` does.

## Every chip that checks in gets a token image, and its first check-in with an address mints its one token

<img src="docs/token-example.svg" width="160" align="right" alt="A chip die with some cores lit, labelled Apple M4 Pro">

Until a chip's token is minted, each of its check-ins stores the chip, the app's CDHash and the graffiti, so `tokenURI` draws the chip's image from the latest of them as soon as the chip has checked in once, with or without an address. The first check-in that names an address mints the token to it, and from then on the stored values no longer change; later check-ins for the same chip are recorded and mint nothing. The token ID is the device hash, so one chip holds one token however many App Attest keys it makes. `MacCheckIn.tokenURI` draws the art on chain: a chip die whose lit cores come from the device hash, with the chip name the app read from macOS and the stored graffiti printed under it. The image keeps only letters, digits, spaces and plain punctuation; the event and the check-in page carry the graffiti as signed. Shown is the Mac mini's token from issue #5, on the earlier deployment. Blockscout shows the image ([that token](https://base-sepolia.blockscout.com/token/0xEa8EF2a4F6d8901B0d0404cF4f4179d203640682/instance/81753473834469629717406114286749412378479804700231818833753914473816966533160)); BaseScan's Base Sepolia site lists the name and attributes but shows no NFT images, in any metadata format.

<br clear="right">

## The registry pins the code and entitlements of a copy and leaves the signer free

`setBuild` measures the approved build and `registerBuild` admits any copy with the same code pages, masked page zero, execution-relevant CodeDirectory header and entitlements, and with Info.plist and the resource seal equal to the approved ones except for the signer's bundle ID and profile hash. `MacCheckIn` has no owner and pins one build ID; the registry's owner can revoke that build, which switches the check-in off, but cannot make it accept other code. Apple is trusted for the attestation, and signers' teams are trusted for nothing. A key enrolled with `enrollLeafProof` also depends on the Noir circuit and the proof system's setup ([threat model](docs/threat-model.md#the-proof-path-adds-the-circuit-and-its-setup-to-what-is-trusted)).

- [docs/build-rule.md](docs/build-rule.md): the fields the registry pins and leaves free, and the evidence that re-signing changes only the free ones.
- [docs/evidence.md](docs/evidence.md): one real capture taken apart, from Apple's certificates through authData and an assertion to the CodeDirectory, with the function that checks each field.
- [docs/threat-model.md](docs/threat-model.md): what Apple, the registry's owner, the relay, a re-signer and whoever holds the Mac can each do to a check-in.
- [docs/erc733.md](docs/erc733.md): this repository as an [ERC-733](https://draft.erc733.org) attestation-layer instance for Apple App Attest, with the Stage 1 requirements one at a time.

## The repository holds the app, the contracts and the checking tools

- `App.swift` is the app. `compile.sh` compiles it to `build/CheckIn.app/Contents/MacOS/checkin`, `build.sh` signs, and `notarize.sh` has Apple notarize a Developer ID copy.
- `compare.py MINE RELEASE_ZIP` applies the registry's rule in Python: an unsigned or ad hoc build is compared on its code, and a signed copy with a profile on every field.
- `contracts/` is a Foundry project: `CDRegistry`, the verifier (`AppleAttestAnyBuildV1`), `MacCheckIn`, `script/Deploy.s.sol` and `script/Register.s.sol`. Tests use real signed copies and real App Attest keys from the Mac mini (the v1 and v5 builds). The contracts come from dsmack at commit `3d5a11a` (`contracts/src/CDRegistry.sol`, `AppleAttestRegistryV1.sol`, and `app-attest/contracts/src` as `contracts/src/attest/`), with two CDRegistry changes, the bundle-file templates and `revokeBuild`, and `AppleAttestZK.sol` accepting either signing category on the proof path.
- `circuit/` is the Noir leaf circuit, from dsmack `app-attest/circuit`: `prove.sh` proves Apple's certificate checks for one attestation, and the verifier's `enrollLeafProof` checks the proof. Its README has the gas, the public values and what it trusts.
- `tools/cd_args.py APP` prints `setBuild`/`registerBuild` arguments for a signed .app; `tools/blob.py` turns the app's blob into calls; `tools/issueops.py` is what the Action runs.
- `.github/` holds the issue form and the workflow, which also rebuilds the check-in page from chain state.
- `./test.sh` runs the forge tests, the IssueOps tests on anvil, and `compare.py` on `release/approved-checkin` against the notarized release.

## The contracts are deployed on Base Sepolia

The registry was deployed on 13 Dec 2026. On 16 Dec 2026 the build was approved in it and the verifier and `MacCheckIn` were deployed, then deployed again the same day so that a check-in without an address stores the chip's image. Approved build: the Apple Development copy of `release/approved-checkin`, CDHash `0x0003cec8fd1226217995fe649e6858f29d6b0ad286663e27f2a2b5d8205d9a2e`, build id `0x3d335d81c85bb3f0f657f7388326af9ad46bc8f321cafaf277b30045f616bd39`. The notarized Developer ID copy in `release/` (CDHash `0x6ca9a2b1489cb4ec22dcef7c91c08157578c383111abfae637a5872e7cc8e501`, ticket stapled) is registered as a copy of it. Both were built on a Mac mini (M4 Pro) with Xcode 27.2. The app and the Action read the registry, verifier and `MacCheckIn` addresses from [`contracts/deployments/base-sepolia.json`](contracts/deployments/base-sepolia.json).

| Contract or step | Address | Tx |
|---|---|---|
| CDRegistry | `0xBD3A3A51c17A9685C5c74756481147f7B92Cc901` | `0xc8ea5397484d2467967c8b084d0cb77d49630d334124f9c9eedb03e8348b89e6` |
| `setBuild` (approved build) | | `0x38381238f54f9f316a97cf80da234d8861c8639386adf2f1b63e64283ba34020` |
| `registerBuild` (approved copy) | | `0x77b9a3d512d5df30eca84dd187d8850c6a64e461bcda7e3cf31489ad79402f75` |
| `registerBuild` (notarized copy) | | `0xfae752caf00165998561a6628ddb2594543aa28ee24bea2c688e1aca85f6fd57` |
| AppleAttestAnyBuildV1 (`registry` = MacCheckIn, leaf verifier = HonkVerifier) | `0x1eBc26566E4B45D4be542492a53085E988bccaCb` | `0xf93d789df6052e1ab08d1f5cc4c11049d3142f43d236b32a5d3d2061da8917c6` |
| MacCheckIn | `0xf568E89EAC29dA670E1b9CFf3fdE313FfA4b00Ce` | `0x19ddc8e7b3b128d4bb948aa5de3795346c1a756214b6ad9aabbfbb69e41b75fc` |
| HonkVerifier for the leaf circuit, deployed 21 Oct 2026 from dsmack and reused | `0x33c3B28E4E6cD8252aB109285ED63506cd0b4751` | `0x992979098ce9015495d721a17f3401c9db5b7e24786de228928bb0f2e0671d6a` |

The verifier uses the existing AppleEndorsements `0xb3263f9B42F42d0F8cCABB7014b2EE189580dd81` and its endorsement of Apple's App Attestation CA 1 (`0xb4fb4205…8d90`). The Action's relayer is `0xD7dC459Efa83D24900f21cB1d69FD743Ba71eC4e`.

Two earlier deployments of the same build are no longer used. One stored a chip's image only when a check-in named an address (verifier `0x5B05bb533f7f6cDC15195D83e589C00A6EAD9144`, MacCheckIn `0xEa8EF2a4F6d8901B0d0404cF4f4179d203640682`, issues #4 and #5). The one before it had a verifier that enrolled only in Solidity (verifier `0x6fC391830447bDFE7003620B354a5300b80f52b0`, MacCheckIn `0x81721697CA5a2084Fb2c1861f7b95CE251c7acA3`, issues #2 and #3).
