# App Attest on chain: a contract accepts any signer's copy of one public build

A contract accepts an App Attest key only if Apple's evidence names a copy of one public, approved build, and it accepts that build whichever Apple developer team signed the copy. On macOS 27 and iOS 27 Apple's attestation can cover the CDHash, the CodeDirectory hash of the running app, and the build registry here (`CDRegistry`) says which CDHashes are copies of the approved build. The example is `CheckIn.app`: it signs a check-in for the Mac it runs on with its App Attest key, and the check-in contract (`MacCheckIn`) on Base Sepolia accepts the signature only from such a copy.

App Attest ordinarily names an app by its App ID, the signing team's ID followed by a bundle ID. A contract that accepts an App ID accepts whichever program that team signs under it next, and a second program signed under the same App ID can use the first one's key on the same Mac ([tested on a Mac and an iPhone](docs/threat-model.md#a-replaced-program-on-the-same-mac-is-caught-at-the-next-assertion)). A list of accepted CDHashes fixes the program, but the CodeDirectory also carries the signer's identity, so re-signing the same code gives a different CDHash and the list admits only the copies its owner added. `CDRegistry` compares the parts of a copy that signing leaves alone, so any developer can sign the approved executable under their own Apple team and register that copy without the registry's owner. [docs/erc733.md](docs/erc733.md) maps the repository onto [ERC-733](https://draft.erc733.org) as an attestation-layer instance.

<img src="docs/how-it-works.svg" width="100%" alt="One public build is approved in the registry, any developer registers a re-signed copy, and a Mac running a copy checks in on Base Sepolia with a key that Apple attests together with the copy's CDHash.">

## Test at home without posting evidence

Follow the [Mac home lab](docs/home.md) to run local fixtures, reproduce the release and optionally verify an Apple silicon capture in a disposable EVM. The hardware step contacts external services. The [Hashstack rule map](docs/TAD.md) links the checks to their implementation and explains the limits of using this app for private compute.

## The notarized app checks in a Mac through a GitHub issue

The app runs on an Apple-silicon Mac on macOS 27 with Full Security.

1. Download [`release/CheckIn-macos-arm64.zip`](release/CheckIn-macos-arm64.zip), unzip it and open `CheckIn.app` from Finder or with `open`. Started from a shell, App Attest reports itself unsupported.
2. Optionally type graffiti (up to 64 bytes) and an address for your Mac's token, and click **Check in**. The app reads the chip's name, its chip-id and a hash of its unique chip ID (ECID) from macOS, and signs them with your graffiti and address. It keeps its App Attest key once the verifier has enrolled it, and makes a new one only when it has none, or when one the verifier has not enrolled has under an hour left on its 3-day certificate.
3. The app copies the blob to the clipboard and opens a prefilled issue in this repository. Submit it from any GitHub account.

A GitHub Action then checks the blob. For a key the verifier has not enrolled, it proves Apple's certificate checks with the Noir circuit in [`circuit/`](circuit/) and sends `enrollLeafProof`; then it simulates and sends `checkIn` from a relayer key, and comments the transactions. You need no wallet to check in. If you leave the address empty, the check-in only records your Mac and graffiti; check in again later with an address to claim the token.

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

Until a chip's token is minted, each of its check-ins stores the chip, the app's CDHash and the graffiti, so `tokenURI` draws the chip's image from the latest of them as soon as the chip has checked in once, with or without an address. The first check-in that names an address mints the token to it, and from then on the stored values no longer change; later check-ins for the same chip are recorded and mint nothing. The token ID is the device hash, so one chip holds one token however many App Attest keys it makes. `MacCheckIn.tokenURI` draws the art on chain: a chip die whose lit cores come from the device hash, with the chip name the app read from macOS and the stored graffiti printed under it. The image keeps only letters, digits, spaces and plain punctuation; the event carries the graffiti as signed. Shown is our Mac mini's token from issue #9. Blockscout shows the image ([that token](https://base-sepolia.blockscout.com/token/0x8dCb8bCde1363707a6299b918210527128Dd8326/instance/106259012100935842946546532183369599765921326939070980908063425725586554661473)); BaseScan's Base Sepolia site lists the name and attributes but shows no NFT images, in any metadata format.

<br clear="right">

## The registry pins the code and entitlements of a copy and leaves the signer free

`setBuild` measures the approved build and `registerBuild` admits any copy with the same code pages, masked page zero, execution-relevant CodeDirectory header and entitlements, and with Info.plist and the resource seal equal to the approved ones except for the signer's bundle ID and profile hash. `MacCheckIn` has no owner and pins one build ID; the registry's owner can revoke that build, which switches the check-in off, but cannot make it accept other code. Apple is trusted for the attestation, and signers' teams are trusted for nothing. A key enrolled with `enrollLeafProof` also depends on the Noir circuit and the proof system's setup ([threat model](docs/threat-model.md#the-proof-path-adds-the-circuit-and-its-setup-to-what-is-trusted)).

- [docs/build-rule.md](docs/build-rule.md): the fields the registry pins and leaves free, and the evidence that re-signing changes only the free ones.
- [docs/evidence.md](docs/evidence.md): one real capture taken apart, from Apple's certificates through authData and an assertion to the CodeDirectory, with the function that checks each field.
- [docs/threat-model.md](docs/threat-model.md): what Apple, the registry's owner, the relay, a re-signer and whoever holds the Mac can each do to a check-in.
- [docs/erc733.md](docs/erc733.md): this repository as an [ERC-733](https://draft.erc733.org) attestation-layer instance for Apple App Attest, with the Stage 1 requirements one at a time.

## A Mac joins a tee-interop registry with a key made at launch, never with its App Attest key

The App Attest key belongs to the app ID on that Mac, so any program signed under that app ID can sign with it; only the CDHash in each assertion says which program did ([threat model](docs/threat-model.md#a-replaced-program-on-the-same-mac-is-caught-at-the-next-assertion)). A registry that admits a key once and trusts it afterwards, such as tee-interop's `TEEBridge`, therefore must not admit the App Attest key. At each launch the app makes a P-256 key in memory, never stores it, and signs it in a second assertion, `sha256("app-attest-onchain/member/1" ‖ chainid ‖ memberKey)`. `AppAttestIVerifier` implements tee-interop's `IVerifier` (the ERC-733 verifier interface): from that assertion it returns `codeId` = the CDRegistry build of its CDHash, the same for every signer's copy, `pubkey` = the launch key, and `userData` = (key ID, CDHash). A program swapped in under the same app ID makes its own launch key, and its assertion names its own CDHash, which the registry refuses. `tools/blob.py`'s `member_proof` turns a blob into the adapter's proof.

On Base Sepolia the adapter is allowed on tee-interop's [`TEEBridge`](https://sepolia.basescan.org/address/0xcd08e9c78e746b5cc887bb5d4240f76cb92604ea), with this build as an allowed `codeId`. The Mac mini's check-in from issue #7 is registered there ([register](https://sepolia.basescan.org/tx/0xe345d9690d5c411bf97384e94798463a6f1957dfe9e9476f6b50e684d703b8ef)) alongside a SiLabs board, an STM32 board and a dstack CVM. That run's launch key was discarded when the app exited, so the registration shows admission only: to receive secrets from other members, the app has to stay running.

## The repository holds the app, the contracts and the checking tools

- `App.swift` is the app. `compile.sh` compiles it to `build/CheckIn.app/Contents/MacOS/checkin`, `build.sh` signs, and `notarize.sh` has Apple notarize a Developer ID copy.
- `compare.py MINE RELEASE_ZIP` applies the registry's rule in Python: an unsigned or ad hoc build is compared on its code, and a signed copy with a profile on every field.
- `contracts/` is a Foundry project: `CDRegistry`, the verifier (`AppleAttestAnyBuildV1`), `MacCheckIn`, `AppAttestIVerifier`, `script/Deploy.s.sol` and `script/Register.s.sol`. Tests use real signed copies and real App Attest keys from the Mac mini (the v1 and v5 builds). The contracts come from dsmack at commit `3d5a11a` (`contracts/src/CDRegistry.sol`, `AppleAttestRegistryV1.sol`, and `app-attest/contracts/src` as `contracts/src/attest/`), with two CDRegistry changes, the bundle-file templates and `revokeBuild`, and `AppleAttestZK.sol` accepting either signing category on the proof path.
- `circuit/` is the Noir leaf circuit, from dsmack `app-attest/circuit`: `prove.sh` proves Apple's certificate checks for one attestation, and the verifier's `enrollLeafProof` checks the proof. Its README has the gas, the public values and what it trusts.
- `tools/cd_args.py APP` prints `setBuild`/`registerBuild` arguments for a signed .app; `tools/blob.py` turns the app's blob into calls; `tools/issueops.py` is what the Action runs.
- `.github/` holds the issue form and the workflow.
- `./test.sh` runs the forge tests, the IssueOps tests on anvil, and `compare.py` on `release/approved-checkin` against the notarized release.

## The contracts are deployed on Base Sepolia

The registry was deployed on 13 Dec 2026. On 17 Dec 2026 the current build was approved in it and the verifier, `MacCheckIn` and the `IVerifier` adapter were deployed. Approved build: the Apple Development copy of `release/approved-checkin`, CDHash `0x1622d981d662aea9657a68a681cb79685c408820ca0739a15726198f987477d8`, build id `0xeb32b2d8238282508954194da15a0a472accfa29460abf32e192c2f165df59fc`. The notarized Developer ID copy in `release/` (CDHash `0x7faf21972e60a8bf2f8db9d557b67631e314a2836aec7bb23928fa8832c86133`, ticket stapled) is registered as a copy of it. Both were built on a Mac mini (M4 Pro) with Xcode 27.2. The app and the Action read the registry, verifier and `MacCheckIn` addresses from [`contracts/deployments/base-sepolia.json`](contracts/deployments/base-sepolia.json).

| Contract or step | Address | Tx |
|---|---|---|
| CDRegistry | `0xBD3A3A51c17A9685C5c74756481147f7B92Cc901` | `0xc8ea5397484d2467967c8b084d0cb77d49630d334124f9c9eedb03e8348b89e6` |
| `setBuild` (approved build) | | `0xaf0ad4158053828db79d56444ee76b3d918691b6170463501eb9f03d845b95d9` |
| `registerBuild` (approved copy) | | `0x8f752754bd144bbf872cc12a331c54c2cbec8bf4198e826874fe7a3a8a442758` |
| `registerBuild` (notarized copy) | | `0xce5ce3892a61f65754085314aa1ede909f82cb38b5f0502d52dda61b79307870` |
| AppleAttestAnyBuildV1 (`registry` = MacCheckIn, leaf verifier = HonkVerifier) | `0xfd6fC1d22e1E39e9B113ABed045Da65fAbE595a0` | `0x8d944bf96f9ab8238cd45390a6b77af01e31f41555fd95c60dea2c3c76bae816` |
| MacCheckIn | `0x8dCb8bCde1363707a6299b918210527128Dd8326` | `0x52fbd9f13aee79904e4d1166a78add6b8a268401a2681ceb933f7aefa0953847` |
| AppAttestIVerifier (tee-interop `IVerifier` over the verifier) | `0x1ad3c99A2a0fDDc6187A1c660B15311d7036Ee37` | `0x58704a7eeb642cd15dc473294aa5a775b11bf834966af8a67e44ba67fea71116` |
| HonkVerifier for the leaf circuit, deployed 21 Oct 2026 from dsmack and reused | `0x33c3B28E4E6cD8252aB109285ED63506cd0b4751` | `0x992979098ce9015495d721a17f3401c9db5b7e24786de228928bb0f2e0671d6a` |

The verifier uses the existing AppleEndorsements `0xb3263f9B42F42d0F8cCABB7014b2EE189580dd81` and its endorsement of Apple's App Attestation CA 1 (`0xb4fb4205…8d90`). The Action's relayer is `0xD7dC459Efa83D24900f21cB1d69FD743Ba71eC4e`.

Earlier deployments are no longer used. The previous build, without the member key (build id `0x3d335d81c85bb3f0f657f7388326af9ad46bc8f321cafaf277b30045f616bd39`), had verifier `0x1eBc26566E4B45D4be542492a53085E988bccaCb` and MacCheckIn `0xf568E89EAC29dA670E1b9CFf3fdE313FfA4b00Ce` (issue #6). Before that, one stored a chip's image only when a check-in named an address (verifier `0x5B05bb533f7f6cDC15195D83e589C00A6EAD9144`, MacCheckIn `0xEa8EF2a4F6d8901B0d0404cF4f4179d203640682`, issues #4 and #5). The one before it had a verifier that enrolled only in Solidity (verifier `0x6fC391830447bDFE7003620B354a5300b80f52b0`, MacCheckIn `0x81721697CA5a2084Fb2c1861f7b95CE251c7acA3`, issues #2 and #3).

## License

MIT, in [LICENSE](LICENSE). Exceptions: `circuit/verifier/HonkVerifierLeaf.sol` is generated by Aztec's Barretenberg and keeps its Apache-2.0 header; `contracts/lib/forge-std` keeps its own MIT/Apache-2.0 licenses; `circuit/apple-app-attestation-ca1.der` is Apple's published certificate; `docs/wwdc26-attestation.jpg` is a slide from Apple's WWDC26 session.
