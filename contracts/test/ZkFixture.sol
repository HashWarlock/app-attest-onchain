// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {Test} from "forge-std/Test.sol";
import {IAppleAttestVerifier} from "../src/attest/AppleAttestZK.sol";

/// The leaf circuit's Honk verifier as deployed on Base Sepolia, at its own address, with the ZKTranscriptLib it
/// calls at its address. Runtime code is from `cast code`; its keccak matches dsmack app-attest/DEPLOY.md, and the
/// source is circuit/verifier/HonkVerifierLeaf.sol (solc 0.8.27, optimizer runs 1).
abstract contract ZkFixture is Test {
    address constant HONK = 0x33c3B28E4E6cD8252aB109285ED63506cd0b4751;
    address constant TRANSCRIPT = 0x36C670e2388F97DB69D682dC9032D4bF174DC159;

    function leafVerifier() internal returns (IAppleAttestVerifier) {
        vm.setEvmVersion("osaka"); // the verifier was compiled for a later EVM than this project targets; Base runs it
        vm.etch(TRANSCRIPT, vm.parseBytes(vm.readFile("test/fixtures/zk-transcriptlib-runtime.hex")));
        vm.etch(HONK, vm.parseBytes(vm.readFile("test/fixtures/zk-honk-runtime.hex")));
        assertEq(keccak256(TRANSCRIPT.code), 0x2783da3155c8f95168709d19798575e75c54d6d93df0b7d08e92723715a505ef);
        assertEq(keccak256(HONK.code), 0x9bbf72e480a201b6b5599419065bcef406c7c0158ea7f27a0a9a30767274a9a3);
        return IAppleAttestVerifier(HONK);
    }
}
