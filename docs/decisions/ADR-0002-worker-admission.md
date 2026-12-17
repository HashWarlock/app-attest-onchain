# Gate future jobs on a live measured worker

Status: Proposed, outside the CheckIn release

[[rule:member-key]] prevents authorizing a long-lived App ID key shared by other code under the same ID. The current member proof binds only a chain and a launch key. A stored proof can be presented again, and it cannot answer a fresh challenge.

For a first two-machine experiment, use a synthetic fixed-input transform with a known output. Build a separate signed worker that stays alive. Reproduce its binary on the verifier Mac and approve a new build ID. Pin the workload, configuration, model and dependency digests in a manifest enforced by that worker. Disallow unmeasured executable inputs and network fetches. Never re-use CheckIn approval.

Before releasing even test input, have the verifier issue a single-use expiring nonce. Require an assertion from the new build bound to the nonce, verifier identity, manifest digest and ephemeral channel key. Validate its chain, app identity, current build policy and freshness. Require proof of key possession over an authenticated encrypted session. Close the session at process exit and retain no payload logs. Decide which host administrators, OS services and physical observers are trusted before processing real data.

Acceptance tests must reject a substituted key, modified workload, replayed nonce, expired policy and revoked build. Termination must break the channel. Compare the synthetic result independently. Keep [[rule:compute-boundary]] in effect until the worker and protocol have been implemented and reviewed.
