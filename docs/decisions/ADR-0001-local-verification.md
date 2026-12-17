# Verify a capture without submitting it

Status: Implemented for the home lab

A normal check-in puts linkable evidence in a browser URL, GitHub and potentially on chain. The release also signs the contract address and chain ID. Repointing an RPC or deploying to a random Anvil address cannot make the signed context match.

Use the release's --out path and run the Solidity verifier in a fresh EVM with the checked-in chain ID and check-in address. Register only the two known notarized copies for enrollment. Both assertions must name the pinned v6 release. Keep the capture out of the public relay, logs and catalog under [[rule:private-by-default]]. Test replay rejection inside the same EVM.

Local state is disposable. An old certificate may fail fresh enrollment even when a public verifier already knows the key. Passing here cannot establish that a blob was never used elsewhere, that the remote registry is still active, or that another party cannot submit a leaked capture. Revisit this design on deployment or build changes.
