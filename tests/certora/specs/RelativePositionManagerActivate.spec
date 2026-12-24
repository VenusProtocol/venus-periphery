import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager activation: what `activateAndOpenPosition` requires and what it stores.
 *
 * The maximum leverage is any value per pair of markets (its formula is in RelativePositionManagerMath.spec). The
 * borrow limit of the opening step is any value: RelativePositionManagerOpen.spec covers it.
 */

methods {
    function RelativePositionManager._getMaxLeverage(address dsaVToken, address longVToken) internal returns (uint256)
        => maxLeverageG[dsaVToken][longVToken];
    function RelativePositionManager._calculateMaxBorrowAllowed(IRelativePositionManager.Position storage) internal
        returns (uint256) => NONDET;
}

persistent ghost mapping(address => mapping(address => uint256)) maxLeverageG;

/// Long, short and settlement markets are listed, nonzero and not vBNB, and long differs from short
/// (RelativePositionManager.sol:789 to :792)
rule activationNeedsValidMarkets(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    address dsa = dsaVTokens(index);
    assert coreListedG[long] && coreListedG[short] && coreListedG[dsa];
    assert long != vBNBG && short != vBNBG && dsa != vBNBG;
    assert long != 0 && short != 0 && dsa != 0;
    assert long != short;
}

rule activationNeedsValidMarketsSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy dsaVTokens(index) != long && dsaVTokens(index) != short;
}

/// The settlement market index is in the list and the market is active (RelativePositionManager.sol:1822 to :1824)
rule activationNeedsActiveDsa(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert index < dsaVTokenIndexCounter();
    assert isDsaVTokenActive(dsaVTokens(index));
}

rule activationNeedsActiveDsaSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy index == 1;
}

/// Principal is not zero, and leverage lies between 1 and the maximum for the settlement and long markets
/// (RelativePositionManager.sol:794 to :799)
rule activationBoundsLeverageAndPrincipal(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert principal != 0;
    assert leverage >= 10^18 && leverage <= maxLeverageG[dsaVTokens(index)][long];
}

/// Leverage at the maximum, above 1
rule activationBoundsLeverageAndPrincipalSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy leverage == maxLeverageG[dsaVTokens(index)][long] && leverage > 10^18;
}

/// A pair that is already active for the caller cannot be activated again (RelativePositionManager.sol:803)
rule activePositionCannotBeActivated(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    // Scenario under test
    require activeOf(e.msg.sender, long, short);
    activateAndOpenPosition@withrevert(e, long, short, index, principal, leverage, amount, minOut, data);
    assert lastReverted;
}

/// Activation of a pair used before
rule activePositionCannotBeActivatedSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    bool active0 = activeOf(e.msg.sender, long, short);
    uint256 cycle0 = currentContract.positions[e.msg.sender][long][short].cycleId;
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy !active0 && cycle0 != 0 && activeOf(e.msg.sender, long, short);
}

/// The position becomes active with the settlement market and leverage asked for (RelativePositionManager.sol:814)
rule activationStoresTheRequest(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert activeOf(e.msg.sender, long, short);
    assert currentContract.positions[e.msg.sender][long][short].dsaIndex == index;
    assert dsaOf(e.msg.sender, long, short) == dsaVTokens(index);
    assert currentContract.positions[e.msg.sender][long][short].effectiveLeverage == leverage;
}

rule activationStoresTheRequestSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    uint256 leverage0 = currentContract.positions[e.msg.sender][long][short].effectiveLeverage;
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy leverage0 != 0 && leverage != leverage0;
}

/// The account ends as a member of the settlement market, so its principal counts as collateral
/// (RelativePositionManager.sol:820)
rule activationEntersDsaMarket(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert coreMemberG[accountOf(e.msg.sender, long, short)][dsaVTokens(index)];
}

/// The account was not a member before
rule activationEntersDsaMarketSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account = accountOf(e.msg.sender, long, short);
    bool member0 = coreMemberG[account][dsaVTokens(index)];
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account != 0 && !member0 && dsaVTokens(index) != long && dsaVTokens(index) != short;
}
