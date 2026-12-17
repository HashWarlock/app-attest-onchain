// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {AppleAuthData} from "./attest/AppleAuthData.sol";
import {CDRegistry} from "./CDRegistry.sol";
import {AppleAttestRegistryV1} from "./AppleAttestRegistryV1.sol";

/// tee-interop's IVerifier (ERC-733) for apps whose keys are enrolled on an AppleAttestRegistryV1 verifier.
/// The App Attest key belongs to the app ID, so any program under that ID can sign with it; it is never returned as
/// the member key. The member key is one the app makes in memory at launch and signs in an assertion:
/// proof = abi.encode(keyId, authenticatorData, r, s, memberKey), memberKey = 0x04 || x || y, and the assertion's
/// client data hash is sha256("app-attest-onchain/member/1" || chainid || memberKey).
/// codeId is the CDRegistry build of the assertion's CDHash, the same for every signer's copy of that build.
/// userData = abi.encode(keyId, cdhash).
contract AppAttestIVerifier {
    bytes constant MEMBER = "app-attest-onchain/member/1";
    AppleAttestRegistryV1 public immutable attest;
    CDRegistry public immutable cds;
    constructor(AppleAttestRegistryV1 attest_) { attest = attest_; cds = attest_.cds(); }

    function verify(bytes calldata proof) public view returns (bytes32 codeId, bytes memory pubkey, bytes memory userData) {
        (bytes32 kid, bytes memory auth, uint256 r, uint256 s, bytes memory memberKey) = abi.decode(proof, (bytes32, bytes, uint256, uint256, bytes));
        require(memberKey.length == 65 && memberKey[0] == 0x04, "member key");
        (uint256 x, uint256 y, uint64 expires,, bool enrolled) = attest.keys(kid);
        require(enrolled && block.timestamp <= expires && block.timestamp <= attest.ROOT_NOT_AFTER(), "key validity");
        (,, bytes32 cdhash, bytes32 rp) = AppleAuthData.check(auth, attest.aaguid(), false, 0, 0, attest.validationCategory(), attest.alternativeValidationCategory());
        codeId = cds.buildOf(cdhash);
        require(rp != 0 && cds.rpOf(cdhash) == rp && cds.approved(codeId), "build not admitted");
        bytes32 context = sha256(abi.encodePacked(MEMBER, block.chainid, memberKey));
        (bool ok, bytes memory res) = address(0x100).staticcall(abi.encode(sha256(abi.encodePacked(sha256(abi.encodePacked(auth, context)))), r, s, x, y));
        require(ok && res.length == 32 && abi.decode(res, (uint256)) == 1, "assertion signature");
        return (codeId, memberKey, abi.encode(kid, cdhash));
    }

    function verifyAndCache(bytes calldata proof) external view returns (bytes32, bytes memory, bytes memory) { return verify(proof); }
}
