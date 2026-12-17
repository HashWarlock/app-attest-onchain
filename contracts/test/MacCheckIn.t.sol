// SPDX-License-Identifier: MIT
pragma solidity ^0.8.21;
import {Test} from "forge-std/Test.sol";
import {MacCheckIn, IAttestVerifier, ICDRegistry} from "../src/MacCheckIn.sol";

/// Stands in for AppleAttestAnyBuildV1 + CDRegistry: proof = (signed context, cdhash, counter), and like the
/// real verifier each key (here: each cdhash) accepts only increasing counters.
contract MockAttest is IAttestVerifier, ICDRegistry {
    mapping(bytes32 => bytes32) public buildOf;
    mapping(bytes32 => bool) public approved;
    mapping(bytes32 => uint32) counter;
    function admit(bytes32 cdhash, bytes32 b) external { buildOf[cdhash] = b; approved[b] = true; }
    function revoke(bytes32 b) external { approved[b] = false; }
    function cds() external view returns (ICDRegistry) { return this; }
    function verify(bytes32 context, bytes calldata proof) external returns (bytes32 kid) {
        (bytes32 signed, bytes32 cdhash, uint32 n) = abi.decode(proof, (bytes32, bytes32, uint32));
        require(signed == context, "assertion signature");
        require(buildOf[cdhash] != 0, "build not admitted");
        require(n > counter[cdhash], "assertion replay");
        counter[cdhash] = n;
        kid = cdhash;
    }
    function assertionEvidence(bytes32 kid) external pure returns (bytes32, bytes32, bytes32, uint64, uint32) {
        return (0, kid, 0, 0, 0);
    }
}

contract MacCheckInTest is Test {
    MacCheckIn g;
    MockAttest m;
    address alice = address(0xA11CE);
    address mallory = address(0xBAD);
    bytes32 constant APP = keccak256("app cdhash");
    bytes32 constant RESIGNED = keccak256("app re-signed by another team");
    bytes32 constant OTHER = keccak256("another program");
    bytes32 constant BUILD = keccak256("approved build");
    bytes32 constant CHIP = "Apple M4 Pro";
    uint32 constant CHIP_ID = 0x6040;
    bytes32 constant MAC = keccak256("device tag of one Mac");
    uint32 n;
    event CheckIn(bytes32 indexed device, address to, bytes32 chip, uint32 chipId, bytes32 cdhash, string graffiti);

    function setUp() public {
        m = new MockAttest();
        m.admit(APP, BUILD);
        m.admit(RESIGNED, BUILD);
        m.admit(OTHER, keccak256("other build"));
        g = new MacCheckIn(m, BUILD);
    }

    function proof(address to, string memory graffiti, bytes32 cdhash) internal returns (bytes memory) {
        return abi.encode(g.checkinContext(to, CHIP, CHIP_ID, MAC, graffiti), cdhash, ++n);
    }

    function check(address to, string memory graffiti, bytes32 cdhash) internal {
        g.checkIn(to, CHIP, CHIP_ID, MAC, graffiti, proof(to, graffiti, cdhash));
    }

    function test_anyoneSubmitsTagWithoutAddress() public {
        bytes memory pf = proof(address(0), "hello from the mini", RESIGNED);
        vm.expectEmit(address(g));
        emit CheckIn(MAC, address(0), CHIP, CHIP_ID, RESIGNED, "hello from the mini");
        vm.prank(mallory);
        g.checkIn(address(0), CHIP, CHIP_ID, MAC, "hello from the mini", pf);
        assertEq(g.owners(uint256(MAC)), address(0));
        assertEq(g.checkInCount(), 1);
        assertTrue(contains(bytes(g.tokenURI(uint256(MAC))), '"value":"hello from the mini"'));
        vm.expectRevert("no token");
        g.ownerOf(uint256(MAC));
    }

    function test_tokenURINeedsACheckIn() public {
        vm.expectRevert("no check-in");
        g.tokenURI(uint256(MAC));
    }

    /// Unclaimed, the latest check-in's app and graffiti are drawn; the claim mints them and freezes them.
    function test_latestUntilClaimedThenFrozen() public {
        check(address(0), "one", APP);
        check(address(0), "two", RESIGNED);
        uint256 id = uint256(MAC);
        assertEq(g.graffitiOf(id), "two");
        (,,, bytes32 cdhash) = g.info(id);
        assertEq(cdhash, RESIGNED);
        check(alice, "claim", APP);
        check(mallory, "later", RESIGNED);
        check(address(0), "later", RESIGNED);
        assertEq(g.ownerOf(id), alice);
        assertEq(g.balanceOf(mallory), 0);
        assertEq(g.graffitiOf(id), "claim");
        (,,, cdhash) = g.info(id);
        assertEq(cdhash, APP);
        assertTrue(contains(bytes(g.tokenURI(id)), '"value":"claim"'));
    }

    function test_tagThenClaimLater() public {
        check(address(0), "", APP);
        vm.roll(block.number + 5);
        check(alice, "mine now", RESIGNED);
        uint256 id = uint256(MAC);
        assertEq(g.ownerOf(id), alice);
        assertEq(g.balanceOf(alice), 1);
        assertEq(g.graffitiOf(id), "mine now");
        (bytes32 chip, uint32 chipId,, bytes32 cdhash) = g.info(id);
        assertEq(chip, CHIP);
        assertEq(chipId, CHIP_ID);
        assertEq(cdhash, RESIGNED);
        assertEq(g.checkInBlocks(1), g.checkInBlocks(0) + 5);
    }

    /// A second address for the same device (another key, another signed copy) is recorded but mints nothing.
    function test_oneTokenPerChip() public {
        check(alice, "first", APP);
        check(mallory, "second", RESIGNED);
        assertEq(g.ownerOf(uint256(MAC)), alice);
        assertEq(g.balanceOf(mallory), 0);
        assertEq(g.graffitiOf(uint256(MAC)), "first");
        assertEq(g.checkInCount(), 2);
    }

    function test_replayRefused() public {
        bytes memory pf = proof(alice, "x", APP);
        g.checkIn(alice, CHIP, CHIP_ID, MAC, "x", pf);
        vm.expectRevert("assertion replay");
        g.checkIn(alice, CHIP, CHIP_ID, MAC, "x", pf);
    }

    function test_editsRefused() public {
        bytes memory pf = proof(alice, "x", APP);
        vm.expectRevert("assertion signature");
        g.checkIn(mallory, CHIP, CHIP_ID, MAC, "x", pf);
        vm.expectRevert("assertion signature");
        g.checkIn(alice, CHIP, CHIP_ID, MAC, "y", pf);
        vm.expectRevert("assertion signature");
        g.checkIn(alice, "Apple M9 Ultra", CHIP_ID, MAC, "x", pf);
        vm.expectRevert("assertion signature");
        g.checkIn(alice, CHIP, CHIP_ID, keccak256("another Mac"), "x", pf);
    }

    function test_wrongBuildRefused() public {
        bytes memory pf = proof(alice, "", OTHER);
        vm.expectRevert("build");
        g.checkIn(alice, CHIP, CHIP_ID, MAC, "", pf);
    }

    function test_revokedBuildRefused() public {
        m.revoke(BUILD);
        bytes memory pf = proof(alice, "", APP);
        vm.expectRevert("build");
        g.checkIn(alice, CHIP, CHIP_ID, MAC, "", pf);
    }

    function test_graffitiLength() public {
        string memory s65 = "a123456789a123456789a123456789a123456789a123456789a123456789abcde";
        bytes memory pf = proof(alice, s65, APP);
        vm.expectRevert("graffiti");
        g.checkIn(alice, CHIP, CHIP_ID, MAC, s65, pf);
        check(alice, "a123456789a123456789a123456789a123456789a123456789a123456789abcd", APP);
    }

    function test_contextBindsEverything() public view {
        assertEq(g.checkinContext(alice, CHIP, CHIP_ID, MAC, "hi"),
            sha256(abi.encodePacked("app-attest-onchain/checkin/2", block.chainid, address(g), alice, CHIP, CHIP_ID, MAC, "hi")));
    }

    /// Markup in graffiti is recorded in the event but dropped from the token's SVG and JSON.
    function test_tokenURIRendersCleanGraffiti() public {
        check(alice, 'gm <script>"x"</script> & ~ok~', APP);
        string memory uri = g.tokenURI(uint256(MAC));
        bytes memory j = bytes(uri);
        assertGt(j.length, 1000);
        assertTrue(contains(j, '"value":"gm scriptx/script  ~ok~"'));
        assertFalse(contains(j, "<script"));
    }

    function contains(bytes memory h, bytes memory nd) internal pure returns (bool) {
        for (uint256 i; i + nd.length <= h.length; i++) {
            bool ok = true;
            for (uint256 k; k < nd.length && ok; k++) ok = h[i + k] == nd[k];
            if (ok) return true;
        }
        return false;
    }
}
