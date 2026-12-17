# What a home Mac can prove

[[product:apple-private-compute]] lets a Mac owner check a release against source and verify Apple's evidence for the running copy. The [home guide](home.md) separates three experiments.

| Experiment | What success establishes | Trust that remains |
| --- | --- | --- |
| Fixtures | The contracts and relay handle known captures, simulated keys, altered data and replays as expected. | The local test harness, test clocks and published fixtures. |
| Rebuild | Two clean Swift builds are identical and their code matches the approved release under the registry's masking rule. | The Xcode toolchain and the reviewed source. |
| Capture | A key enrolled from Apple evidence signed both a check-in and a member key for the selected release. | Apple, the Mac and local verification policy. The test has no current public revocation state. |

## Who sees what

By default the verifier consumes only repository fixtures. During opt-in capture the signed app fetches [[api:consumes:Deployment]], uses [[api:consumes:App Attest]] and can query [[api:consumes:Enrollment status]]. The app signs for the address fetched from main. A changed destination will fail local validation **after** signing. Keep [[data:Capture]] local even with no graffiti or wallet. The public contract address salts the device hash and does little to conceal the short ECID. See [[adr:0001-local-verification]] and the [network diagram](network.mmd).

## Boundary for a private compute worker

The current app only signs a fixed message and an ephemeral public key. It exits on capture, taking the private key with it. No secret can be delivered to that process afterwards. A sibling Python process, model or plugin has no claim to this identity. App Attest does not measure the kernel, encrypt RAM, prevent every privileged observer or certify deletion. A Noir enrollment proof verifies certificate checks and says nothing about computation results.

Under [[rule:compute-boundary]], a future worker needs its own reviewed build and policy. See [[adr:0002-worker-admission]] for the proposed experiment. Until then use synthetic data only.
