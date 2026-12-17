# How to verify each rule

The lab wraps the original app and production contracts. [Run it locally](home.md). Hashstack checks required catalog fields, file pins and graph drift. The following code and tests check the actual behavior.

| Rule | Implementation and failure test |
| --- | --- |
| [[rule:provenance]] | home/lab.py checks the Hashstack file hashes, compares the actual ZIP's cd_args with v6-notarized, and checks the approved executable against v6-dev. The rebuild task checks byte equality and compare.py. Changing the ZIP must fail before extraction. |
| [[rule:build-equivalence]] | contracts/src/CDRegistry.sol compares 16 KiB code pages, masks three signature-size fields on page zero and checks headers, entitlements and seals. CDRegistry.t.sol covers re-signing, altered plist, changed rules and revocation. See [exact fields](build-rule.md). |
| [[rule:checkin-domain]] | App.swift and MacCheckIn.sol bind the check-in to the deployment and user fields. AppleAttest.sol verifies the chain, signature, key and counter. RealCapture.t.sol, MacCheckIn.t.sol and tests/test_issueops.py reject edits and replay. |
| [[rule:member-key]] | App.swift generates a fresh in-memory P-256 key. AppAttestIVerifier.sol checks a second assertion over a separate domain, chain ID and uncompressed public key. AppAttestIVerifier.t.sol rejects substitution, the wrong chain and revocation. Its view function does not consume a nonce. |
| [[rule:private-by-default]] | The fixture suite deploys TestAttest on Anvil chain 31337 with a public test key. Live evidence goes through tools/verify_local.py and LocalRelease.t.sol in a separate offline Forge process using AppleAttestAnyBuildV1. See [[adr:0001-local-verification]]. |
| [[rule:data-classification]] | Temporary capture and decoded calldata are discarded on normal exit. [[data:Enrollment]] persists independently. Never put evidence into indexed documents. |
| [[rule:compute-boundary]] | No endpoint accepts jobs or returns results. See [[adr:0002-worker-admission]] for tests a separate worker would need. |

## Local execution

[[technology:python]] runs the launcher. Foundry starts on Prague so Forge can install P256Verifier at 0x100. ZkFixture switches to Osaka for the committed Honk runtime. Anvil runs Osaka separately. The IssueOps fixture polls the loopback RPC for chain ID 31337 before deployment. It stops on a wrong chain, early process exit or a ten-second timeout. Solidity 0.8.21 uses via-IR, optimizer runs 200, with vendored forge-std. ZkEnroll.t.sol compares direct and proof enrollment. The lab verifies previously generated proofs. It never downloads a proving setup or generates new proofs. The optional [proof pipeline](../circuit/README.md) pins Nargo 1.0.0-beta.17 and bb 3.0.3.

The release reads chainid, checkin and verifier from GitHub's main branch at contracts/deployments/base-sepolia.json. The check-in signs SHA-256 over the UTF-8 domain `app-attest-onchain/checkin/2`, 32-byte big-endian chain ID, 20-byte contract, 20-byte recipient, 32-byte padded chip name, 4-byte chip ID, 32-byte device hash and up to 64 graffiti bytes. Member assertions use `app-attest-onchain/member/1`, chain ID and the 65-byte public key. Never rewrite those fields to fit a local deployment.

The home launcher supplies the pinned solc path. tools/forge_cache.py hashes the staged build inputs, both tool binaries and hardfork to identify a reusable build. On a miss it runs offline Forge build and atomically publishes only compiler JSON outputs. On a hit it checks archive paths and CRCs before restoring into a fresh temporary project. These checks detect accidental corruption. Treat the local cache as trusted build state. Only after that step does tools/verify_local.py stage the deployment, the required public fixtures and private calldata. No test output or EVM state is written back.

The private verifier checks the local deployment snapshot, creates an empty EVM, sets chain ID 84532 and installs MacCheckIn runtime with its immutable verifier and build ID at the signed address. It endorses the fixture's Apple intermediate against the built-in root, checks the leaf using the current clock, and enforces both v6 assertions and a failed second check-in. The historical fixture path alone uses a fixed time. The [threat model](threat-model.md) explains why host control and public revocation still matter.
