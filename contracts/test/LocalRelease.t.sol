// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;

import {ZkFixture} from "./ZkFixture.sol";
import {P256Verifier} from "./P256Verifier.sol";
import {CDRegistry} from "../src/CDRegistry.sol";
import {AppleEndorsements} from "../src/attest/AppleEndorsements.sol";
import {AppleAttestAnyBuildV1} from "../src/AppleAttestRegistryV1.sol";
import {MacCheckIn, IAttestVerifier} from "../src/MacCheckIn.sol";
import {AppAttestIVerifier} from "../src/AppAttestIVerifier.sol";

/// Replay in a fresh local EVM. There is no fork and no access to live chain state.
contract LocalReleaseTest is ZkFixture {
    bytes32 constant BUILD = 0xeb32b2d8238282508954194da15a0a472accfa29460abf32e192c2f165df59fc;
    bytes32 constant RELEASE = 0x7faf21972e60a8bf2f8db9d557b67631e314a2836aec7bb23928fa8832c86133;
    bytes32 constant PREVIOUS = 0x6ca9a2b1489cb4ec22dcef7c91c08157578c383111abfae637a5872e7cc8e501;
    string constant CAPTURE = "test/fixtures/private.bin";
    AppleAttestAnyBuildV1 verifier;
    MacCheckIn checkin;
    bytes32 intermediate;

    function register(CDRegistry cds, string memory version, bytes32 expected) internal {
        for (uint256 i; i < 2; ++i) {
            string memory j = vm.readFile(string.concat("test/fixtures/", version, i == 0 ? "-dev.json" : "-notarized.json"));
            CDRegistry.Seal memory seal = CDRegistry.Seal(
                vm.parseJsonBytes(j, ".infoPrefix"), vm.parseJsonString(j, ".bundleId"), vm.parseJsonBytes(j, ".infoSuffix"),
                vm.parseJsonBytes(j, ".resPrefix"), vm.parseJsonBytes32(j, ".profileHash"), vm.parseJsonBytes(j, ".resSuffix")
            );
            bytes memory cd = vm.parseJsonBytes(j, ".cd");
            bytes memory page0 = vm.parseJsonBytes(j, ".page0");
            bytes memory ent = vm.parseJsonBytes(j, ".ent");
            if (i == 0) cds.setBuild(cd, page0, ent, seal);
            else assertEq(cds.registerBuild(cd, page0, ent, seal), expected);
        }
        assertEq(cds.buildOf(expected), cds.buildId());
    }

    function setUp() public {
        // Only the committed fixture uses a historical timestamp (2026-12-17 UTC).
        vm.warp(vm.exists(CAPTURE) ? vm.unixTime() / 1000 : 1797465600);
        vm.etch(address(0x100), address(new P256Verifier()).code);
        string memory d = vm.readFile("deployments/base-sepolia.json");
        vm.chainId(vm.parseJsonUint(d, ".chainid"));
        checkin = MacCheckIn(vm.parseJsonAddress(d, ".checkin"));

        CDRegistry cds = new CDRegistry();
        // The app may have enrolled its key under v5, as in the repository's issue #9.
        // Allow that enrollment, but require both current assertions to name v6.
        register(cds, "v5", PREVIOUS);
        register(cds, "v6", RELEASE);
        assertEq(cds.buildId(), BUILD);
        AppleEndorsements en = new AppleEndorsements();
        string memory fixture = vm.readFile("test/fixtures/v5-capture.json");
        intermediate = en.endorseIntermediate(vm.parseJsonBytes(fixture, ".intermediate"));
        assertEq(intermediate, vm.parseJsonBytes32(d, ".intermediate"));
        verifier = new AppleAttestAnyBuildV1(en, address(checkin), cds, bytes16("appattest"), 6, false, leafVerifier());

        // checkinContext hashes address(this). Copy the runtime with its constructor-set
        // immutables into the signed address in this empty EVM, leaving storage empty.
        MacCheckIn local = new MacCheckIn(IAttestVerifier(address(verifier)), BUILD);
        vm.etch(address(checkin), address(local).code);
    }

    function test_cachedKeyEnrollment() public {
        string memory j = vm.readFile("test/fixtures/v5-capture.json");
        bytes32 kid = verifier.enroll(vm.parseJsonBytes(j, ".cert"), vm.parseJsonBytes(j, ".auth"),
            vm.parseJsonBytes(j, ".clientData"), intermediate);
        assertEq(kid, vm.parseJsonBytes32(j, ".kid"));
        assertEq(checkin.build(), BUILD);
        assertEq(checkin.checkInCount(), 0);
    }

    // tools/verify_local.py runs this only in its disposable copy of the contracts.
    function test_privateCapture() public {
        vm.skip(!vm.exists(CAPTURE), "requires a fresh --out capture");
        (bytes32 kid, bytes memory enroll, bytes memory action, bytes memory member) =
            abi.decode(vm.readFileBinary(CAPTURE), (bytes32, bytes, bytes, bytes));
        (bool ok, bytes memory result) = address(verifier).call(enroll);
        require(ok && abi.decode(result, (bytes32)) == kid, "enrollment");
        (ok,) = address(checkin).call(action);
        require(ok && checkin.checkInCount() == 1, "check-in");
        (, bytes32 cdhash,,,) = verifier.assertionEvidence(kid);
        assertEq(cdhash, RELEASE);

        (bytes32 codeId,, bytes memory data) = new AppAttestIVerifier(verifier).verify(member);
        assertEq(codeId, BUILD);
        assertEq(data, abi.encode(kid, RELEASE));

        (ok, result) = address(checkin).call(action);
        assertFalse(ok);
        assertEq(result, abi.encodeWithSignature("Error(string)", "assertion replay"));
    }
}
