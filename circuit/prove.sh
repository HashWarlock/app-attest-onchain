#!/bin/bash
# prove.sh FIXTURE OUT  ->  OUT/proof and OUT/public_inputs for one App Attest attestation.
# FIXTURE is JSON with hex fields cert (leaf), intermediate, auth (authData) and clientData.
# BB_CRS optionally names a directory holding the bn254 CRS (bb downloads it otherwise).
# Other nargo or bb versions give another verification key, which the deployed verifier refuses.
set -euo pipefail
fixture=$(realpath "$1"); out=$(realpath -m "$2")
cd "$(dirname "$0")"
nargo --version | grep -qx "nargo version = 1.0.0-beta.17" || { echo "need nargo 1.0.0-beta.17" >&2; exit 1; }
[ "$(bb --version)" = 3.0.3 ] || { echo "need bb 3.0.3" >&2; exit 1; }
mkdir -p "$out"
python3 prepare-leaf.py "$fixture" --out leaf/Prover.toml
nargo execute --package attest_leaf attest_leaf
bb write_vk ${BB_CRS:+-c "$BB_CRS"} -b target/attest_leaf.json -t evm -o "$out/vk"
cmp "$out/vk/vk" verifier/vk
bb prove ${BB_CRS:+-c "$BB_CRS"} -k verifier/vk -b target/attest_leaf.json -w target/attest_leaf.gz -t evm -o "$out"
bb verify ${BB_CRS:+-c "$BB_CRS"} -k verifier/vk -p "$out/proof" -i "$out/public_inputs" -t evm
