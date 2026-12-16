// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {AppleEndorsements} from "./attest/AppleEndorsements.sol";
import {AppleAttestZK,IAppleAttestVerifier} from "./attest/AppleAttestZK.sol";
import {CDRegistry} from "./CDRegistry.sol";

/// Admits any CDHash of the CDRegistry's current build, under the RP ID it recorded for that CodeDirectory.
/// A key enrolls either with Apple's certificates checked in Solidity (enroll) or with a proof of the same leaf
/// checks from circuit/ (enrollLeafProof).
contract AppleAttestRegistryV1 is AppleAttestZK {
    CDRegistry public immutable cds;
    constructor(AppleEndorsements endorsements_,address registry_,CDRegistry cds_,bytes16 aaguid_,uint32 category_,bool ios_,IAppleAttestVerifier leaf_) AppleAttestZK(endorsements_,registry_,aaguid_,category_,ios_,leaf_){cds=cds_;}
    /// macOS runner builds accept Apple Development and Developer ID signing.
    function alternativeValidationCategory() public view override returns(uint32){
        if(keyACL==MAC_ACL && validationCategory==3) return 6;
        if(keyACL==MAC_ACL && validationCategory==6) return 3;
        return super.alternativeValidationCategory();
    }
    function admit(bytes32 cdhash,bytes32 rp) internal view virtual override{require(rp!=0 && cds.rpIdHash(cdhash)==rp,"build not admitted");}
}

/// Canary verifier: admits a CDHash registered under any build the CDRegistry has approved and not revoked, so
/// setBuild does not strand keys. The caller checks cds.buildOf(cdhash) from assertionEvidence.
contract AppleAttestAnyBuildV1 is AppleAttestRegistryV1 {
    constructor(AppleEndorsements endorsements_,address registry_,CDRegistry cds_,bytes16 aaguid_,uint32 category_,bool ios_,IAppleAttestVerifier leaf_) AppleAttestRegistryV1(endorsements_,registry_,cds_,aaguid_,category_,ios_,leaf_){}
    function admit(bytes32 cdhash,bytes32 rp) internal view override{require(rp!=0 && cds.rpOf(cdhash)==rp && cds.approved(cds.buildOf(cdhash)),"build not admitted");}
}
