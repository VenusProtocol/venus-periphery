// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

// solhint-disable func-name-mixedcase, ordering, import-path-check

import { AccessControlledV8 } from "@venusprotocol/governance-contracts/contracts/Governance/AccessControlledV8.sol";
import { ISmartDCA } from "../../../contracts/SmartDCA/ISmartDCA.sol";
import { SmartDCABase } from "./SmartDCABase.t.sol";

/// @dev Alice's plan puts 100 USDT in each round. The oracle prices BTCB at 100,000 USDT, so the round's 100 USDT is
///      worth 0.001 BTCB, and at the 0.1% bound the caller must pay at least 0.000999 BTCB for it. This test contract
///      is the caller (the Guardian).
contract SmartDCA_ForceBuyTest is SmartDCABase {
    /// @dev `forceBuy` opens 24 h after the November round's start
    uint256 internal constant FORCE_BUY_AT = NOV_LOCK + 24 hours;
    uint256 internal constant ROUND_VALUE = 1e15;
    uint256 internal constant MIN_IN = 0.999e15;

    address internal stranger = makeAddr("stranger");
    uint256 internal planId;

    function setUp() public override {
        super.setUp();
        planId = _create(alice, 1200e18, 12);
        btcb.mint(address(this), 1e18);
        btcb.approve(address(dca), type(uint256).max);
    }

    function test_forceBuy_oneCallBuysTheWholeRound() public {
        vm.warp(FORCE_BUY_AT);
        vm.expectEmit(address(dca));
        emit ISmartDCA.RoundPartSwapped(pairId, NOV, 100e18, ROUND_VALUE, ROUND_VALUE, MIN_IN);
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);

        assertEq(_pair().lastSettledRound, NOV);
        assertEq(usdt.balanceOf(address(this)), 100e18, "the caller took the stable");
        assertEq(btcb.balanceOf(address(this)), 1e18 - ROUND_VALUE, "and paid the asset");
        assertApproxEqAbs(_withdrawAll(alice, planId), ROUND_VALUE, 2e8, "100 USDT at 100,000");
    }

    function test_forceBuy_revertsUntil24HoursAfterTheStart() public {
        vm.warp(NOV_LOCK);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.RoundNotStarted.selector, FORCE_BUY_AT));
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);

        vm.warp(FORCE_BUY_AT - 1);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.RoundNotStarted.selector, FORCE_BUY_AT));
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);

        vm.warp(FORCE_BUY_AT);
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);
        assertEq(_pair().lastSettledRound, NOV);
    }

    /// @dev The round fills over several calls; it settles only once no stable is left
    function test_forceBuy_partialFillsThenSettles() public {
        vm.warp(FORCE_BUY_AT);
        dca.forceBuy(pairId, 30e18, 0.3e15);
        dca.forceBuy(pairId, 50e18, 0.5e15);
        assertEq(_round(NOV).stableToSwap, 20e18);
        assertEq(_round(NOV).assetBought, 0.8e15);
        assertEq(_pair().lastSettledRound, NOV - 1, "not settled while stable is left");

        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.ExceedsStableLeft.selector, 20e18 + 1, 20e18));
        dca.forceBuy(pairId, 20e18 + 1, 1e15);

        dca.forceBuy(pairId, 20e18, 0.2e15);
        assertEq(_pair().lastSettledRound, NOV);
    }

    /// @dev The floor is the oracle value less 0.1%, rounded up: 1 wei under it reverts, the floor itself fills
    function test_forceBuy_revertsBelowTheOracleFloor() public {
        vm.warp(FORCE_BUY_AT);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.SlippageExceeded.selector, MIN_IN - 1, MIN_IN));
        dca.forceBuy(pairId, 100e18, MIN_IN - 1);

        dca.forceBuy(pairId, 100e18, MIN_IN);
        assertEq(_pair().lastSettledRound, NOV);
    }

    /// @dev 7.0000000000001 USDT at 100,000 is 70,000,000,000,001 wei of BTCB. 99.9% of that is
    ///      69,930,000,000,000.999 wei, so the floor rounds up to 69,930,000,000,001 and the round never gets less
    ///      than the bound.
    function test_forceBuy_floorRoundsUp() public {
        vm.warp(FORCE_BUY_AT);
        uint256 stableOut = 7e18 + 1e5;
        uint256 floor = 69_930_000_000_001;
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.SlippageExceeded.selector, floor - 1, floor));
        dca.forceBuy(pairId, stableOut, floor - 1);
        dca.forceBuy(pairId, stableOut, floor);
    }

    /// @dev The keeper sold part of the round; forceBuy buys the rest
    function test_forceBuy_finishesARoundTheKeeperStarted() public {
        vm.warp(NOV_LOCK);
        vm.startPrank(keeper);
        dca.startRound(pairId);
        _swap(pairId, 40e18);
        vm.stopPrank();

        vm.warp(FORCE_BUY_AT);
        dca.forceBuy(pairId, 60e18, 0.6e15);
        assertEq(_pair().lastSettledRound, NOV);
        assertEq(_round(NOV).assetBought, ROUND_VALUE);
    }

    /// @dev The keeper sold everything but did not settle; `stableOut = 0` settles it
    function test_forceBuy_zeroOnlySettles() public {
        vm.warp(NOV_LOCK);
        vm.startPrank(keeper);
        dca.startRound(pairId);
        _swap(pairId, 100e18);
        vm.stopPrank();

        vm.warp(FORCE_BUY_AT);
        dca.forceBuy(pairId, 0, 0);
        assertEq(_pair().lastSettledRound, NOV);
        assertEq(btcb.balanceOf(address(this)), 1e18, "paid nothing");
    }

    /// @dev A token that keeps a transfer fee delivers less than `assetIn`, and what arrived is what counts
    function test_forceBuy_countsTheAssetThatArrived() public {
        vm.warp(FORCE_BUY_AT);
        // A transfer that reports success but moves nothing: 0 arrived, so the call reverts
        vm.mockCall(
            address(btcb),
            abi.encodeWithSelector(btcb.transferFrom.selector, address(this), address(dca), MIN_IN),
            abi.encode(true)
        );
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.SlippageExceeded.selector, 0, MIN_IN));
        dca.forceBuy(pairId, 100e18, MIN_IN);
    }

    function test_forceBuy_revertsWithoutPermission() public {
        vm.warp(FORCE_BUY_AT);
        vm.prank(stranger);
        vm.expectRevert(
            abi.encodeWithSelector(
                AccessControlledV8.Unauthorized.selector,
                stranger,
                address(dca),
                "forceBuy(uint32,uint256,uint256)"
            )
        );
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);
    }

    function test_forceBuy_revertsWhilePaused() public {
        vm.warp(FORCE_BUY_AT);
        dca.pause();
        vm.expectRevert("Pausable: paused");
        dca.forceBuy(pairId, 100e18, ROUND_VALUE);
    }

    function test_setForceBuyMaxDeviation() public {
        assertEq(dca.forceBuyMaxDeviationBps(), 10);

        vm.expectEmit(address(dca));
        emit ISmartDCA.ForceBuyMaxDeviationUpdated(10, 100);
        dca.setForceBuyMaxDeviation(100);
        assertEq(dca.forceBuyMaxDeviationBps(), 100);

        vm.expectRevert(ISmartDCA.AboveHardCap.selector);
        dca.setForceBuyMaxDeviation(101);

        vm.prank(stranger);
        vm.expectRevert(
            abi.encodeWithSelector(
                AccessControlledV8.Unauthorized.selector,
                stranger,
                address(dca),
                "setForceBuyMaxDeviation(uint16)"
            )
        );
        dca.setForceBuyMaxDeviation(1);
    }
}
