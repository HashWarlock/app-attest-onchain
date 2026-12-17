# Which parts of a re-signed copy the registry pins, and why the rest cannot change the program

`CDRegistry` admits a copy of the approved build signed by any Apple team, without the owner's involvement. This page says what it compares, what it leaves free, and the evidence that the free parts cannot change what the copy does. `tools/cd_args.py` extracts the inputs from a signed app, `compare.py` applies the same rule in Python, and `contracts/test/CDRegistry.t.sol` tests it on real copies. [evidence.md](evidence.md) lists every field of the notarized release's CodeDirectory with its value and whether the registry pins it.

## Apple's attestation covers the CodeDirectory hash, which commits to the code

On macOS 27 and iOS 27, an app that sets the entitlement `com.apple.developer.devicecheck.app-attest-opt-in` to `CDhash` gets the CDHash, the hash of its CodeDirectory, inside the data Apple signs. On iOS 18.5 the reported hash sat outside the authenticated data and could be changed without breaking the nonce check; in the iOS 27.2 beta it is inside, and changing it breaks the binding. The [captures from both phones](https://github.com/safehivemind/no-oem-experiments/tree/main/data/ios) include scripts that replay each check.

The CodeDirectory holds a hash of every executable page and the hashes of the bundle's other signed parts in special slots: Info.plist (slot -1), the requirements (-2), `_CodeSignature/CodeResources` (-3), the XML entitlements (-5) and the DER entitlements (-7). [Apple's code-signing format](https://developer.apple.com/documentation/technotes/tn3126-inside-code-signing-hashes) describes the structure; the no-oem-experiments repository recomputes each link from our iPhone and Mac captures ([hash checks](https://github.com/safehivemind/no-oem-experiments/blob/main/CLAIMS.md)).

## Re-signing changes the CDHash without changing the code

A plain allowlist of CDHashes would admit only the copies its owner listed, because the CodeDirectory also carries the signer's identity and signature sizes. The approved Apple Development copy, the notarized Developer ID copy and a copy re-signed under another team have three different CDHashes. Their executable pages after page zero are identical, and page zero differs only in fields that record sizes the signature determines.

## The registry pins the code, the execution-relevant header and the entitlements

`setBuild` takes the approved copy's CodeDirectory, page zero and DER entitlements, and the two bundle-file templates below. `registerBuild` takes the same for another copy and records its CDHash under the build if all of these match:

- Every code-page hash after page zero, and the code limit.
- Page zero with three fields masked: the `filesize` and `vmsize` of `__LINKEDIT` and the `datasize` of `LC_CODE_SIGNATURE`. These grow with the signature and are the only bytes that differed in page zero between our copies.
- The CodeDirectory header fields that change execution: version, flags (including hardened runtime), hash type and page size, the executable segment's base, limit and flags, and the runtime version.
- The DER entitlements, key for key in the same order with byte-equal values, except the values of `com.apple.application-identifier`, `com.apple.developer.team-identifier` and `keychain-access-groups`. These name the signer, and the loader checks them against the signer's provisioning profile at launch.

The registry also records the copy's application identifier, which App Attest reports as the relying-party ID, so an assertion must match the CDHash and the app ID registered with it.

Masking only these fields matters. Ignoring all of page zero would drop the load commands, which decide what the loader maps and runs. Accepting other entitlements could switch off the protections the threat model relies on: `com.apple.security.get-task-allow`, for example, lets a debugger attach.

## Info.plist and the resource seal are pinned by template

Slots -1 and -3 cannot be compared byte for byte, because each signer has to change one value in them.

- Info.plist (slot -1) must equal `infoPrefix ‖ bundleId ‖ infoSuffix`, where the bundle ID is `[A-Za-z0-9.-]+` and equals the bundle part of the application identifier. `build.sh` writes Info.plist already in plutil's own serialization (sorted keys, tabs), so a re-signer who sets the bundle ID with `plutil -replace CFBundleIdentifier` and one who substitutes the text get the same bytes.
- `_CodeSignature/CodeResources` (slot -3) must equal `resPrefix ‖ base64(sha256(embedded.provisionprofile)) ‖ resSuffix`. In our copies the file differed between the Apple Development and Developer ID copies in that one field, the `hash2` of the profile, and an ad hoc re-sign with the same profile reproduced the Apple Development bytes. With the profile hash left open, the rest of the file is pinned: the sealing rules and the absence of any other sealed resource.

The prefixes and suffixes are part of the build ID, so they are fixed when the owner approves the build.

## The signer's identity, signature and profile are free

Free: the CodeDirectory identifier and team ID, slot -5 (XML entitlements, which the DER form in slot -7 duplicates), slot -2 (requirements), the provisioning profile's contents and the CMS signature. The designated requirement names the signer, so it differs between any two copies: our copies show three values under one team and one bundle ID (Apple Development `4738569a…`, Developer ID before export `49aa7302…`, notarized `f6e01c96…`).

## A copy re-signed by another team registered without our approval

On 10 November 2026, Jonny re-signed the VM runner from our dsmack project under his own Apple Development team and registered it in the staging `CDRegistry` on Base Sepolia from his own wallet ([registerBuild](https://sepolia.basescan.org/tx/0x978d7ed7a63857b9024d562ab6259e843d5aeb71760c74a014067a9d116c4b86)). The registry admitted it because the code matched, and it records his team's hash for that CDHash. He then enrolled an App Attest key from that copy ([enroll](https://sepolia.basescan.org/tx/0xe29c4e47d8efe321b8975dfec05f2695f38e4b7743bd40df79399d08e788d9ac)). His Info.plist hash (slot -1, read from his calldata) equals what `plutil -replace CFBundleIdentifier` produces from ours, which is why `build.sh` now writes that form. His `CodeResources` follows the same template as ours, but its profile hash is not on chain, so slot -3 has not been checked against his copy.

## What the rule does not cover

The registry compares the main executable's CodeDirectory and the two templated files. An app bundle with frameworks, plugins or other sealed resources needs those pinned too; the check-in app has none, and the resource template pins that there are none. The rule says nothing about what the approved build does: reading its source, or rebuilding it and running `compare.py`, is how anyone checks that.
