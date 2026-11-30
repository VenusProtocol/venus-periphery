// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

// solhint-disable func-name-mixedcase, ordering, import-path-check

import { AccessControlledV8 } from "@venusprotocol/governance-contracts/contracts/Governance/AccessControlledV8.sol";
import { ISmartDCA } from "../../../contracts/SmartDCA/ISmartDCA.sol";
import { MockERC20 } from "./mocks/MockERC20.sol";
import { MockSwapHelper, MockVToken, mockSwapData } from "./mocks/SmartDCAMocks.sol";
import { SmartDCABase } from "./SmartDCABase.t.sol";

/// @dev Settings changed while a round runs, sweeps and rewards, and who can call what. Alice's plan puts 100 USDT in
///      each round, and the Hub has earned 1% by the November round.
contract SmartDCA_GovernanceTest is SmartDCABase {
    address internal stranger = makeAddr("stranger");
    uint256 internal planId;

    function setUp() public override {
        super.setUp();
        planId = _create(alice, 1200e18, 12);
        hub.setPricePerShare(1.01e18);
    }

    /// @dev Starts the November round: 101 USDT redeemed, 0.05 fee, 100.95 to swap
    function _start() internal {
        vm.warp(NOV_LOCK);
        vm.prank(keeper);
        dca.startRound(pairId);
    }

    function _unauthorized(string memory signature) internal view returns (bytes memory) {
        return abi.encodeWithSelector(AccessControlledV8.Unauthorized.selector, stranger, address(dca), signature);
    }

    // ----- settings changed while a round runs -----

    /// @dev A keeper removed mid round stops; another keeper finishes the same round
    function test_setKeeper_revokedMidRoundAnotherFinishes() public {
        address backup = makeAddr("backup");
        dca.setKeeper(backup, true);
        _start();
        vm.prank(keeper);
        dca.swapRoundPart(pairId, 50e18, ANY_QUOTE, _swapData(pairId));
        dca.setKeeper(keeper, false);

        bytes memory data = _swapData(pairId);
        vm.prank(keeper);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.NotRoundCaller.selector, keeper));
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, data);

        vm.startPrank(backup);
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, data);
        dca.settleRound(pairId);
        vm.stopPrank();
        assertEq(_pair().lastSettledRound, NOV);
    }

    /// @dev A disabled pair keeps running its rounds, and its plans can still cancel
    function test_setPairEnabled_falseKeepsRoundsRunning() public {
        dca.setPairEnabled(pairId, false);
        _runRound(1);
        assertEq(_pair().lastSettledRound, NOV);
        vm.prank(alice);
        dca.cancelPlan(planId, false, alice);
        assertEq(uint8(_plan(planId).status), uint8(ISmartDCA.PlanStatus.Cancelled));
    }

    /// @dev A pair paused mid round holds the round where it is; after the unpause the keeper finishes it
    function test_setPairPaused_midRoundHoldsTheRound() public {
        _start();
        vm.prank(keeper);
        dca.swapRoundPart(pairId, 50e18, ANY_QUOTE, _swapData(pairId));
        dca.setPairPaused(pairId, true);

        bytes memory data = _swapData(pairId);
        vm.startPrank(keeper);
        vm.expectRevert(ISmartDCA.PairPaused.selector);
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, data);
        vm.stopPrank();
        assertEq(_round(NOV).stableToSwap, 50.95e18);

        dca.setPairPaused(pairId, false);
        vm.startPrank(keeper);
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, data);
        dca.settleRound(pairId);
        vm.stopPrank();
        assertEq(_pair().lastSettledRound, NOV);
    }

    /// @dev A raised minimum per buy applies to top ups of existing plans
    function test_setMinAmountPerBuy_raisedAppliesToTopUps() public {
        dca.setMinAmountPerBuy(address(usdt), 100e18);
        usdt.mint(alice, 1000e18);
        vm.startPrank(alice);
        usdt.approve(address(dca), 1000e18);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.DepositTooSmall.selector, 1000e18, 1200e18));
        dca.topUpPlan(planId, 1000e18);
        vm.stopPrank();
    }

    /// @dev Buy bounds narrowed below an existing plan leave it as it is
    function test_setBuyBounds_narrowedLeavesExistingPlans() public {
        dca.setBuyBounds(2, 6);
        _runRound(1);
        assertEq(_plan(planId).scheduleBuys, 12);
    }

    /// @dev A 100% fee pays every plan its principal and the Reserve all the interest
    function test_setFeeRate_fullRatePaysPrincipalOnly() public {
        dca.setMaxFeeRate(10_000);
        dca.setFeeRate(10_000);
        _runRound(1);
        assertApproxEqAbs(usdt.balanceOf(reserve), 1e18, 1, "all 1 USDT of interest");
        assertApproxEqAbs(_withdrawAll(alice, planId), 1e15, 2e8, "100 USDT of principal bought");
    }

    /// @dev A round's fee goes to the reserve set at `startRound`; later rounds pay the new one
    function test_setReserve_changedMidRound() public {
        _start();
        address newReserve = makeAddr("newReserve");
        dca.setReserve(newReserve);
        vm.startPrank(keeper);
        dca.swapRoundPart(pairId, 100.95e18, ANY_QUOTE, _swapData(pairId));
        dca.settleRound(pairId);
        vm.stopPrank();
        assertGt(usdt.balanceOf(reserve), 0);
        _runRound(1);
        assertGt(usdt.balanceOf(newReserve), 0);
    }

    /// @dev A SwapHelper changed mid round takes the round's next swap; the old one is left holding nothing
    function test_setSwapHelper_changedMidRound() public {
        _start();
        vm.prank(keeper);
        dca.swapRoundPart(pairId, 50e18, ANY_QUOTE, _swapData(pairId));

        MockSwapHelper newHelper = new MockSwapHelper();
        newHelper.setRate(1e18 / 100_000);
        newHelper.setFeeBps(0);
        dca.setSwapHelper(address(newHelper));
        // The mock route's `genericCall` targets the SwapHelper itself
        dca.setAllowedRouter(address(newHelper), true);
        vm.startPrank(keeper);
        vm.expectCall(address(newHelper), abi.encodeWithSelector(MockSwapHelper.multicall.selector));
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, mockSwapData(address(newHelper), pairId));
        dca.settleRound(pairId);
        vm.stopPrank();
        assertEq(_pair().lastSettledRound, NOV);
        assertEq(usdt.balanceOf(address(swapHelper)), 0, "old SwapHelper holds no stable");
    }

    // ----- sweep and rewards -----

    /// @dev With two pairs on one stable both mid round, `sweepToken` takes only stable that no round owns
    function test_sweepToken_withTwoRoundsRunningOnOneStable() public {
        MockERC20 eth = new MockERC20("ETH", "ETH", 18);
        MockVToken vETH = new MockVToken(address(eth), 3e26);
        comptroller.list(address(vETH));
        oracle.setPrice(address(eth), BTC_PRICE);
        uint32 ethPair = _addPair(address(usdt), address(eth), address(hub), address(vETH));
        usdt.mint(bob, 600e18);
        vm.startPrank(bob);
        usdt.approve(address(dca), 600e18);
        dca.createPlan(ethPair, 600e18, 6, bob);
        vm.stopPrank();

        vm.warp(NOV_LOCK);
        vm.startPrank(keeper);
        dca.startRound(pairId);
        dca.startRound(ethPair);
        dca.swapRoundPart(pairId, 50e18, ANY_QUOTE, _swapData(pairId));
        vm.stopPrank();

        usdt.mint(address(dca), 3e18);
        dca.sweepToken(address(usdt), stranger);
        assertEq(usdt.balanceOf(stranger), 3e18, "only the stray stable");

        vm.startPrank(keeper);
        dca.swapRoundPart(pairId, 50.95e18, ANY_QUOTE, _swapData(pairId));
        dca.settleRound(pairId);
        for (uint256 i; i < 3; ++i) _swap(ethPair, _part(ethPair, 3 - i));
        dca.settleRound(ethPair);
        vm.stopPrank();
        assertEq(usdt.balanceOf(address(dca)), 0, "both rounds sold all their stable");
    }

    /// @dev `claimRewards` sends only the XVS it claimed, not XVS already held
    function test_claimRewards_sendsOnlyWhatItClaimed() public {
        MockERC20 xvs = MockERC20(comptroller.getXVSAddress());
        xvs.mint(address(dca), 5e18);
        comptroller.setRewardPerClaim(2e18);
        dca.claimRewards(new address[](0));
        assertEq(xvs.balanceOf(reserve), 2e18);
        assertEq(xvs.balanceOf(address(dca)), 5e18);
    }

    // ----- access and pause -----

    function test_acm_gatesAddPairPairPauseAndTheFallbackSetter() public {
        vm.startPrank(stranger);
        vm.expectRevert(_unauthorized("addPair(address,address,uint8,address,uint8,address)"));
        dca.addPair(
            address(btcb),
            address(usdt),
            ISmartDCA.SourceKind.Hub,
            address(hub),
            ISmartDCA.SourceKind.Core,
            address(vBTC)
        );
        vm.expectRevert(_unauthorized("setPairPaused(uint32,bool)"));
        dca.setPairPaused(pairId, true);
        vm.expectRevert(_unauthorized("setForceBuyMaxDeviation(uint16)"));
        dca.setForceBuyMaxDeviation(10);
        vm.stopPrank();
    }

    function test_everyPlanCallNeedsTheOwner() public {
        _runRound(1);
        vm.startPrank(stranger);
        vm.expectRevert(ISmartDCA.NotPlanOwner.selector);
        dca.topUpPlan(planId, 1200e18);
        vm.expectRevert(ISmartDCA.NotPlanOwner.selector);
        dca.withdrawBought(planId, type(uint256).max, false, stranger);
        vm.expectRevert(ISmartDCA.NotPlanOwner.selector);
        dca.cancelPlan(planId, false, stranger);
        vm.expectRevert(ISmartDCA.NotPlanOwner.selector);
        dca.claimPlan(planId, false, stranger);
        vm.expectRevert(ISmartDCA.NotPlanOwner.selector);
        dca.transferPlan(planId, stranger);
        vm.stopPrank();
    }

    function test_cancelledPlanRefusesEveryCall() public {
        vm.startPrank(alice);
        dca.cancelPlan(planId, false, alice);
        vm.expectRevert(ISmartDCA.PlanNotActive.selector);
        dca.topUpPlan(planId, 1200e18);
        vm.expectRevert(ISmartDCA.PlanNotActive.selector);
        dca.withdrawBought(planId, type(uint256).max, false, alice);
        vm.expectRevert(ISmartDCA.PlanNotActive.selector);
        dca.cancelPlan(planId, false, alice);
        vm.expectRevert(ISmartDCA.PlanNotActive.selector);
        dca.claimPlan(planId, false, alice);
        vm.expectRevert(ISmartDCA.PlanNotActive.selector);
        dca.transferPlan(planId, bob);
        vm.stopPrank();
    }

    function test_zeroReceiversAreRefused() public {
        _runRound(1);
        vm.startPrank(alice);
        vm.expectRevert(ISmartDCA.ZeroAddress.selector);
        dca.withdrawBought(planId, type(uint256).max, false, address(0));
        vm.expectRevert(ISmartDCA.ZeroAddress.selector);
        dca.cancelPlan(planId, false, address(0));
        vm.expectRevert(ISmartDCA.ZeroAddress.selector);
        dca.transferPlan(planId, address(0));
        vm.stopPrank();
    }

    /// @dev While paused, `transferPlan` stops; governance setters, `sweepToken` and `claimRewards` still run
    function test_pause_stopsTransferAndKeepsGovernanceCalls() public {
        dca.pause();
        vm.prank(alice);
        vm.expectRevert("Pausable: paused");
        dca.transferPlan(planId, bob);

        dca.setFeeRate(100);
        dca.setMaxSlippage(20);
        dca.setKeeper(stranger, true);
        dca.sweepToken(address(usdt), reserve);
        dca.claimRewards(new address[](0));
        assertTrue(dca.paused());
    }

    /// @dev Every round call before the lock reverts with the lock time
    function test_roundCallsBeforeTheLockRevertWithTheLockTime() public {
        bytes memory data = _swapData(pairId);
        bytes memory err = abi.encodeWithSelector(ISmartDCA.RoundNotStarted.selector, NOV_LOCK);
        vm.startPrank(keeper);
        vm.expectRevert(err);
        dca.startRound(pairId);
        vm.expectRevert(err);
        dca.swapRoundPart(pairId, 100e18, ANY_QUOTE, data);
        vm.expectRevert(err);
        dca.settleRound(pairId);
        vm.stopPrank();
    }

    function test_unknownPairIdsAreRefused() public {
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.UnknownPair.selector, 0));
        dca.syncPair(0);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.UnknownPair.selector, 9));
        dca.createPlan(9, 100e18, 2, alice);
        vm.expectRevert(abi.encodeWithSelector(ISmartDCA.UnknownPair.selector, 9));
        dca.setPairPaused(9, true);
    }
}
