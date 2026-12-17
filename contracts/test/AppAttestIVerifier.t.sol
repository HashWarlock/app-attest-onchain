// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {Test} from "forge-std/Test.sol";
import {AppAttestIVerifier} from "../src/AppAttestIVerifier.sol";
import {AppleAttestRegistryV1} from "../src/AppleAttestRegistryV1.sol";
import {AppleEndorsements} from "../src/attest/AppleEndorsements.sol";
import {IAppleAttestVerifier} from "../src/attest/AppleAttestZK.sol";
import {CDRegistry} from "../src/CDRegistry.sol";
import {TestAttest} from "./TestAttest.sol";
import {P256Verifier} from "./P256Verifier.sol";

/// The approved build's real CodeDirectory in a real CDRegistry; an App Attest key enrolled with setKey (software
/// P-256 in place of the Secure Enclave) signs assertions whose authenticator data names a CDHash.
contract AppAttestIVerifierTest is Test {
    uint256 constant N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551;
    uint256 constant PK = 0xA77E57;
    CDRegistry cds;
    TestAttest attest;
    AppAttestIVerifier a;
    bytes32 kid;
    bytes32 approved;
    bytes memberKey = abi.encodePacked(bytes1(0x04), keccak256("x"), keccak256("y"));

    function setUp() public {
        vm.etch(address(0x100), address(new P256Verifier()).code);
        string memory b = vm.readFile("test/fixtures/v5-dev.json");
        CDRegistry.Seal memory s = CDRegistry.Seal(vm.parseJsonBytes(b, ".infoPrefix"), vm.parseJsonString(b, ".bundleId"), vm.parseJsonBytes(b, ".infoSuffix"),
            vm.parseJsonBytes(b, ".resPrefix"), vm.parseJsonBytes32(b, ".profileHash"), vm.parseJsonBytes(b, ".resSuffix"));
        (bytes memory cd, bytes memory page0, bytes memory ent) = (vm.parseJsonBytes(b, ".cd"), vm.parseJsonBytes(b, ".page0"), vm.parseJsonBytes(b, ".ent"));
        cds = new CDRegistry();
        cds.setBuild(cd, page0, ent, s);
        approved = cds.registerBuild(cd, page0, ent, s);
        attest = new TestAttest(new AppleEndorsements(), address(this), cds, IAppleAttestVerifier(address(new P256Verifier())));
        (uint256 x, uint256 y) = vm.publicKeyP256(PK);
        kid = sha256(abi.encodePacked(bytes1(0x04), x, y));
        attest.setKey(kid, x, y);
        a = new AppAttestIVerifier(AppleAttestRegistryV1(address(attest)));
    }

    function auth(bytes32 cdhash) internal view returns (bytes memory) {
        return abi.encodePacked(cds.rpOf(approved), bytes1(0x80), uint32(7), hex"a3", hex"75", "apple_cd_hash_hash_01", hex"5820", cdhash,
            hex"75", "apple_cd_hash_type_01", hex"4102", hex"781c", "apple_validation_category_01", hex"4406000000");
    }

    function proof(bytes32 cdhash, bytes memory key, uint256 chainid) internal view returns (bytes memory) {
        bytes memory au = auth(cdhash);
        bytes32 context = sha256(abi.encodePacked("app-attest-onchain/member/1", chainid, key));
        (bytes32 r, bytes32 s) = vm.signP256(PK, sha256(abi.encodePacked(sha256(abi.encodePacked(au, context)))));
        if (uint256(s) > N / 2) s = bytes32(N - uint256(s));
        return abi.encode(kid, au, r, s, key);
    }

    function test_swappedProgramWithSameKeyRefused() public {
        bytes memory pf = proof(keccak256("another program under the same app ID"), memberKey, block.chainid);
        vm.expectRevert("build not admitted");
        a.verify(pf);
    }

    function test_memberKeyIsTheSignedLaunchKeyNotTheAppAttestKey() public view {
        (bytes32 codeId, bytes memory pubkey, bytes memory userData) = a.verifyAndCache(proof(approved, memberKey, block.chainid));
        assertEq(codeId, cds.buildId());
        assertEq(pubkey, memberKey);
        (uint256 x, uint256 y,,,) = attest.keys(kid);
        assertTrue(keccak256(pubkey) != keccak256(abi.encodePacked(bytes1(0x04), x, y)));
        assertEq(userData, abi.encode(kid, approved));
    }

    function test_substitutedMemberKeyRefused() public {
        bytes memory pf = proof(approved, memberKey, block.chainid);
        (bytes32 k, bytes memory au, uint256 r, uint256 s,) = abi.decode(pf, (bytes32, bytes, uint256, uint256, bytes));
        vm.expectRevert("assertion signature");
        a.verify(abi.encode(k, au, r, s, abi.encodePacked(bytes1(0x04), keccak256("mallory"), keccak256("y"))));
    }

    function test_otherChainRefused() public {
        bytes memory pf = proof(approved, memberKey, block.chainid + 1);
        vm.expectRevert("assertion signature");
        a.verify(pf);
    }

    function test_revokedBuildRefused() public {
        bytes memory pf = proof(approved, memberKey, block.chainid);
        cds.revokeBuild(cds.buildId());
        vm.expectRevert("build not admitted");
        a.verify(pf);
    }
}
