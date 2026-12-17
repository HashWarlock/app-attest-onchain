# Test CheckIn on a home Mac

Start with one Mac. The fixture tests exercise the verifier locally. The optional rebuild checks the published executable against source. The last step asks Apple for real device evidence and verifies it locally without submitting a GitHub issue or a transaction.

**Use test data only.** This build signs check-ins and ephemeral keys. It cannot accept private jobs, prove the result of a computation, or keep a workload secret from the host. See [what success means](SAD.md) and the [proposed worker experiment](decisions/ADR-0002-worker-admission.md).

## 1. Install the test stack

Use the supplied source archive or this modified checkout. The [upstream snapshot](https://github.com/safehivemind/app-attest-onchain/tree/302563a8f484def7b3bee967fb2a838d16608bbd) alone lacks the home lab. Work in a fresh, trusted, non-synced folder. Review mise.toml and home/ before trusting local tasks. Use a native arm64 terminal and [mise](https://mise.jdx.dev/getting-started.html) (tested with 2026.12.10). On macOS the official Solidity 0.8.21 binary needs [Rosetta](https://support.apple.com/en-us/102527). Leave security protections enabled. Linux x86_64 can also run the fixtures and verify existing files.

From the extracted project root run

```sh
mise trust
mise install
mise run setup
mise run test
```

Setup downloads Python 3.12.14 via mise, hash-locked wheels from PyPI, Foundry 1.11.0, jq 1.8.1 and solc 0.8.21. The launcher checks the [Hashstack file pins](../product.json) and the release fixtures. Tools go in .home/ and the Python environment is isolated. No wallet, relayer secret, paid developer account, Hashstack installation or Noir toolchain is needed for these commands. If the exact Python version is already available, `python3 home/lab.py ACTION` also works for setup, test, rebuild and attest.

The test task runs test.sh. Expect a passing Forge suite with **one intentional skip** for the live capture, passing pytest tests, and a final **MATCH** for code limit, page hashes and masked first page. This comparison alone excludes signature fields. The launcher separately extracts the notarized bundle and checks the registry inputs including its seal. The test uses real historical evidence, pre-generated proofs and simulated keys. It sends test transactions only to disposable Anvil at 127.0.0.1:18547. Leave the port free and run one suite at a time. Setup waits up to ten seconds for Anvil to report chain ID 31337 and stops if another chain responds. For a disconnected rerun after setup, use `mise exec -- python3 home/lab.py test` with external networking disabled and loopback available. The launcher does not install a firewall.

## 2. Reproduce the executable on Apple silicon

Use macOS 27 with Xcode 27.2 at /Applications/Xcode.app, Swift 6.4.2 and macOS SDK 27.2. Finish Xcode's first launch setup.

```sh
mise run rebuild
```

This runs compile.sh in two clean directories with its exact relative output path. It leaves any existing build/ untouched. Expect two **MATCH** results and one identical rebuild SHA-256. Compare that digest on another Mac with the same toolchain. Re-signing changes the CodeDirectory hash. The registry's [build rule](build-rule.md) distinguishes permitted signing differences from code changes. If this fails, check the precise compiler and SDK versions and the path before trusting the release.

## 3. Opt into online hardware capture

Use a physical Apple silicon Mac on an Apple-signed macOS 27 release with Full Security, SIP enabled, automatic time and a logged-in GUI session. Confirm Full Security in Startup Security Utility. The launcher checks SIP and platform, and Apple's service decides eligibility. Prefer a separate standard local account to isolate the enrollment cache. The app bundled in the archive is the upstream notarized copy. The unsigned rebuild cannot replace it.

**Network and retention.** CheckIn fetches deployment JSON from GitHub main, uses Apple App Attest and may send the cached key ID to sepolia.base.org via eth_call. Gatekeeper can also contact Apple. A changed chain or check-in address is rejected locally after signing. The app retains enrollment metadata at `~/Library/Application Support/dev.dsmack.provider/enrollment.json`. The signed blob contains linkable identifiers including a potentially recoverable ECID hash. Anyone who gets it could try to relay it publicly. Keep it out of backups, logs, chats and Git. Skip this step for an offline-only lab.

```sh
mise run attest
```

The launcher checks the ZIP pin, verifies the extracted app with codesign and Gatekeeper, then uses Launch Services with --out. **Leave the UI alone.** The normal Check in button copies a blob and opens a public issue URL. The lab supplies a fresh 128-bit random challenge as graffiti and no recipient. It verifies that challenge and a zero address, enrolls the key using the production Solidity checks in a disposable EVM, verifies both assertions against the exact v6 release and rejects a second check-in. The challenge binds the check-in only. The member proof is not a fresh authenticated session.

Expect **Verified locally**. No chain state is read by the local verifier. It allows a still-valid v5 or v6 notarized enrollment and requires v6 on both assertions. The v6 release CDHash is `0x7faf21972e60a8bf2f8db9d557b67631e314a2836aec7bb23928fa8832c86133`. The app process exits, losing the private launch key. Temporary evidence is removed on normal exit. This is ordinary file cleanup with no secure-erasure guarantee.

### Repeat a local verification

The first verification builds the Solidity verifier offline. Subsequent runs reuse compiler outputs from `.home/verifier-build.zip`. The cache is local to this checkout. Keep it in a trusted directory and discard the file to force a clean build. Changes to Solidity sources, the vendored library, compiler settings, Forge or solc invalidate it automatically.

Every run verifies the signed evidence again in an empty EVM. The launcher finishes writing the build cache before it copies fixtures or evidence into the temporary project. A cache hit cannot establish freshness for an archived capture.

## If something fails

- **Pin mismatch** — Stop and compare the file with the reviewed revision. Restore from a trusted copy. A matching local catalog cannot authenticate its own origin.
- **Build or setup failure** — Confirm native Python and Rosetta, check macOS and Xcode versions, and retry setup in a clean directory. Do not bypass Gatekeeper.
- **Capture failed** — Check Apple service connectivity, SIP, Full Security and Launch Services. The app can write an error and exit zero. The launcher rejects that output without printing it.
- **Enrollment refused** — Check the clock and the short-lived Apple leaf certificate. A cached key already enrolled publicly can outlive its leaf. A fresh local enrollment still requires a valid leaf. Use a separate local test account instead of deleting an existing enrollment.
- **Existing --out file** — Run `mise exec -- python3 home/lab.py verify /absolute/path/to/capture.txt`. The caller owns this file. The check has no fresh challenge and no global replay or revocation history. A changed deployment requires a new review.

## Maintain the Hashstack catalog

This is an existing-system Hashstack catalog. [Rules](../standards.json) are linked to the [enforcement and test map](TAD.md), [network diagram](network.mmd) and decisions. To edit or search it, use an authorized separate Hashstack checkout at `f005d8bb2f331561d0a15433903f7bc80e885e02`. With Xcode command line tools and SQLite FTS5 available, review that checkout's mise.toml, run `mise trust && mise install && mise run build && mise run check` there and add its bin directory to PATH. The toolkit pins V 0.5.3. Return to the lab root.

```sh
mise run catalog
hashstack search 'replay' --kind rule
hashstack search 'worker' --kind adr
```

The catalog task runs check before sync. A clean index lives in ignored .hashstack/ and can be rebuilt. Hashstack enforces required metadata and pin hashes. Tests enforce the behavior in each rule. For intentional changes, review dependencies and diffs first. Regenerate home/requirements.lock using its header command (uv 0.13.9), then review macOS and Linux wheels. Update each changed non-mise pin in product.json with the reviewed file's SHA-256. Use `hashstack pin` for mise changes, `hashstack sync` for updated documents, and `hashstack check` plus the tests before distributing a new snapshot. Never index live captures or enrollment files.
