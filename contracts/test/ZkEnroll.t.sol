// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {ZkFixture} from "./ZkFixture.sol";
import {P256Verifier} from "./P256Verifier.sol";
import {AppleEndorsements} from "../src/attest/AppleEndorsements.sol";
import {AppleAttestZK} from "../src/attest/AppleAttestZK.sol";
import {CDRegistry} from "../src/CDRegistry.sol";
import {AppleAttestAnyBuildV1} from "../src/AppleAttestRegistryV1.sol";

/// Two real keys from the Mac mini enroll with a proof from circuit/prove.sh, through the deployed verifier's
/// configuration (Developer ID category 6, Apple Development 3 accepted too):
/// - v1: an Apple Development copy of the v1 build (category 3), whose assertion then verifies;
/// - v5: the notarized Developer ID copy of the v5 build (category 6), the key behind issue #2.
contract ZkEnrollTest is ZkFixture {
    AppleEndorsements en;
    CDRegistry cds;
    AppleAttestAnyBuildV1 v;
    bytes32 id;
    bytes proof;
    bytes client;
    AppleAttestZK.PublicValues p;
    uint128[6] key;

    function setUp() public {
        vm.etch(address(0x100), address(new P256Verifier()).code);
    }

    function build(string memory path) internal view returns (bytes memory cd, bytes memory page0, bytes memory ent, CDRegistry.Seal memory s) {
        string memory b = vm.readFile(path);
        s = CDRegistry.Seal(vm.parseJsonBytes(b, ".infoPrefix"), vm.parseJsonString(b, ".bundleId"), vm.parseJsonBytes(b, ".infoSuffix"),
            vm.parseJsonBytes(b, ".resPrefix"), vm.parseJsonBytes32(b, ".profileHash"), vm.parseJsonBytes(b, ".resSuffix"));
        (cd, page0, ent) = (vm.parseJsonBytes(b, ".cd"), vm.parseJsonBytes(b, ".page0"), vm.parseJsonBytes(b, ".ent"));
    }

    /// approved: the build setBuild approves; copy: the copy registered (empty = do not register).
    function load(string memory k, string memory approved, string memory copy) internal returns (string memory j) {
        j = vm.readFile(string.concat("test/fixtures/", k, "-capture.json"));
        proof = vm.readFileBinary(string.concat("test/fixtures/zk-", k, "/proof"));
        bytes memory raw = vm.readFileBinary(string.concat("test/fixtures/zk-", k, "/public_inputs"));
        uint256[24] memory w;
        for (uint256 i; i < 24; i++) {
            uint256 word;
            assembly { word := mload(add(add(raw, 32), mul(i, 32))) }
            w[i] = word;
        }
        p = AppleAttestZK.PublicValues(bytes32(w[0] << 128 | w[1]), bytes32(w[2] << 128 | w[3]), bytes32(w[4] << 128 | w[5]), w[6] << 128 | w[7],
            w[8] << 128 | w[9], uint64(w[10]), uint64(w[11]), bytes16(uint128(w[12])), uint32(w[13]), bytes32(w[14] << 128 | w[15]));
        for (uint256 i; i < 6; i++) key[i] = uint128(w[16 + i]);
        vm.warp(p.notBefore + (p.notAfter - p.notBefore) / 2);
        en = new AppleEndorsements();
        id = en.endorseIntermediate(vm.parseJsonBytes(j, ".intermediate"));
        cds = new CDRegistry();
        (bytes memory cd, bytes memory page0, bytes memory ent, CDRegistry.Seal memory s) = build(approved);
        cds.setBuild(cd, page0, ent, s);
        if (bytes(copy).length != 0) {
            (cd, page0, ent, s) = build(copy);
            cds.registerBuild(cd, page0, ent, s);
        }
        v = new AppleAttestAnyBuildV1(en, address(this), cds, bytes16("appattest"), 6, false, leafVerifier());
        client = vm.parseJsonBytes(j, ".clientData");
    }

    function enrolled(bytes32 kid) internal view returns (bool e) {
        (,,,, e) = v.keys(kid);
    }

    function test_devCopyEnrollsWithProofThenAsserts() public {
        string memory j = load("v1", "test/fixtures/v1-dev.json", "test/fixtures/v1-dev.json");
        assertEq(p.validationCategory, 3);
        bytes32 kid = v.enrollLeafProof(proof, client, p, key, id);
        assertEq(kid, vm.parseJsonBytes32(j, ".kid"));
        (,, uint64 expiry,,) = v.keys(kid);
        (,,, uint64 caEnd) = en.intermediates(id);
        assertEq(expiry, caEnd);
        assertEq(v.verify(vm.parseJsonBytes32(j, ".context"), vm.parseJsonBytes(j, ".proof")), kid);
    }

    function test_notarizedCopyEnrollsWithProof() public {
        string memory j = load("v5", "test/fixtures/v5-dev.json", "test/fixtures/v5-notarized.json");
        assertEq(p.validationCategory, 6);
        assertEq(v.enrollLeafProof(proof, client, p, key, id), vm.parseJsonBytes32(j, ".kid"));
    }

    /// The proof path and the Solidity path admit the same key.
    function test_sameKeyEitherPath() public {
        string memory j = load("v5", "test/fixtures/v5-dev.json", "test/fixtures/v5-notarized.json");
        uint256 snap = vm.snapshotState();
        bytes32 a = v.enrollLeafProof(proof, client, p, key, id);
        vm.revertToState(snap);
        assertEq(v.enroll(vm.parseJsonBytes(j, ".cert"), vm.parseJsonBytes(j, ".auth"), client, id), a);
    }

    function test_unregisteredCopyRefused() public {
        load("v5", "test/fixtures/v5-dev.json", "");
        vm.expectRevert("build not admitted");
        v.enrollLeafProof(proof, client, p, key, id);
    }

    function test_revokedBuildRefused() public {
        load("v5", "test/fixtures/v5-dev.json", "test/fixtures/v5-notarized.json");
        cds.revokeBuild(cds.buildId());
        vm.expectRevert("build not admitted");
        v.enrollLeafProof(proof, client, p, key, id);
    }

    function test_editedProofOrKeyRefused() public {
        load("v5", "test/fixtures/v5-dev.json", "test/fixtures/v5-notarized.json");
        p.x ^= 1;
        vm.expectRevert(bytes4(keccak256("SumcheckFailed()")));
        v.enrollLeafProof(proof, client, p, key, id);
        p.x ^= 1;
        proof[100] ^= 0x01;
        vm.expectRevert(bytes4(keccak256("SumcheckFailed()")));
        v.enrollLeafProof(proof, client, p, key, id);
        proof[100] ^= 0x01;
        key[0] ^= 1;
        vm.expectRevert("intermediate key");
        v.enrollLeafProof(proof, client, p, key, id);
    }
}
