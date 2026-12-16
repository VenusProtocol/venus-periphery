import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager borrowing and principal withdrawal: the short amount stays within the borrow limit, the
 * account opens exactly that, and a withdrawal stays within the withdrawable amount and lowers the stored principal.
 *
 * The borrow limit and the withdrawable amount are any value each time they are computed, and the last one is recorded.
 * Their formulas are in RelativePositionManagerCapitalMath.spec. Debt growth and the liquidity check inside the
 * leverage call are in LeverageStrategiesManagerFlows.spec.
 */

methods {
    function RelativePositionManager._getMaxLeverage(address, address) internal returns (uint256) => NONDET;
    function RelativePositionManager._calculateMaxBorrowAllowed(IRelativePositionManager.Position storage) internal
        returns (uint256) => anyBorrowLimit();
    function RelativePositionManager._getUtilizationInfo(IRelativePositionManager.Position storage) internal
        returns (IRelativePositionManager.UtilizationInfo memory) => anyUtilization();
}

/// Last borrow limit, how many were computed, and the last withdrawable amount
ghost uint256 borrowLimitG;
ghost mathint borrowLimitCountG;
ghost uint256 withdrawableG;

function anyBorrowLimit() returns uint256 {
    uint256 limit;
    coreMayFail();
    borrowLimitG = limit;
    borrowLimitCountG = borrowLimitCountG + 1;
    return limit;
}

function anyUtilization() returns IRelativePositionManager.UtilizationInfo {
    IRelativePositionManager.UtilizationInfo utilization;
    coreMayFail();
    withdrawableG = utilization.withdrawableAmount;
    return utilization;
}

// ---------------------------------------------------------------- open and scale

/// Opening borrows a nonzero amount no larger than the borrow limit (RelativePositionManager.sol:860, :870)
rule activationBorrowsWithinLimit(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    mathint computed0 = borrowLimitCountG;
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert borrowLimitCountG == computed0 + 1;
    assert amount != 0 && amount <= borrowLimitG;
}

/// The whole limit is used
rule activationBorrowsWithinLimitSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy amount == borrowLimitG;
}

/// Same for scaling
rule scaleBorrowsWithinLimit(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    mathint computed0 = borrowLimitCountG;
    scalePosition(e, long, short, principal, amount, minOut, data);
    assert borrowLimitCountG == computed0 + 1;
    assert amount != 0 && amount <= borrowLimitG;
}

rule scaleBorrowsWithinLimitSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy amount == borrowLimitG && principal != 0;
}

/// One leverage call on the caller's account: long as collateral with no seed, exactly `amount` of short borrowed, and
/// the caller's minimum
function openedExactly(env e, mathint enters0, address long, address short, uint256 amount, uint256 minOut) {
    assert enterCountG == enters0 + 1;
    assert enterAccountG == accountOf(e.msg.sender, long, short);
    assert enterCollateralG == long && enterSeedG == 0;
    assert enterBorrowedG == short && enterAmountG == amount;
    assert enterMinOutG == minOut;
}

/// Opening makes exactly the leverage call above and no exit (RelativePositionManager.sol:873)
rule activationOpensExactly(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    mathint enters0 = enterCountG;
    mathint exits0 = exitCountG;
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    openedExactly(e, enters0, long, short, amount, minOut);
    assert exitCountG == exits0;
}

rule activationOpensExactlySatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy enterAmountG != 0 && minOut != 0 && minOut != amount;
}

/// Same for scaling
rule scaleOpensExactly(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    mathint enters0 = enterCountG;
    mathint exits0 = exitCountG;
    scalePosition(e, long, short, principal, amount, minOut, data);
    openedExactly(e, enters0, long, short, amount, minOut);
    assert exitCountG == exits0;
}

rule scaleOpensExactlySatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy enterAmountG != 0 && principal != 0 && minOut != 0 && minOut != amount;
}

/// Only an active position can be scaled (RelativePositionManager.sol:861)
rule scaleNeedsActivePosition(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    // Scenario under test
    require !activeOf(e.msg.sender, long, short);
    scalePosition@withrevert(e, long, short, principal, amount, minOut, data);
    assert lastReverted;
}

rule scaleNeedsActivePositionSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy activeOf(e.msg.sender, long, short) && principal == 0;
}

// ---------------------------------------------------------------- principal withdrawal

/// A withdrawal needs an active position and a nonzero amount no larger than the withdrawable one
/// (RelativePositionManager.sol:607 to :613)
rule withdrawalStaysWithinLimit(env e, address long, address short, uint256 amount) {
    withdrawPrincipal(e, long, short, amount);
    assert activeOf(e.msg.sender, long, short);
    assert amount != 0 && amount <= withdrawableG;
}

rule withdrawalStaysWithinLimitSatisfy(env e, address long, address short, uint256 amount) {
    withdrawPrincipal(e, long, short, amount);
    satisfy amount == withdrawableG;
}

/// The caller receives at most `amount` of the settlement asset, all of it from the settlement market
/// (RelativePositionManager.sol:617, :1294)
rule withdrawalPaysCallerAtMostAmount(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    address asset = coreUnderlyingG[dsa];
    mathint caller0 = tokenBalanceG[asset][e.msg.sender];
    mathint market0 = tokenBalanceG[asset][dsa];
    withdrawPrincipal(e, long, short, amount);
    mathint paid = tokenBalanceG[asset][e.msg.sender] - caller0;
    assert paid >= 0 && paid <= amount;
    assert paid == market0 - tokenBalanceG[asset][dsa];
}

/// A treasury cut is taken
rule withdrawalPaysCallerAtMostAmountSatisfy(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address asset = coreUnderlyingG[dsaOf(e.msg.sender, long, short)];
    mathint caller0 = tokenBalanceG[asset][e.msg.sender];
    withdrawPrincipal(e, long, short, amount);
    satisfy tokenBalanceG[asset][e.msg.sender] > caller0 && tokenBalanceG[asset][e.msg.sender] - caller0 < amount;
}

/// Stored principal falls by the vTokens the withdrawal burned, and to zero when more were burned than stored
/// (RelativePositionManager.sol:621 to :626)
rule withdrawalLowersPrincipalByBurn(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint vTokens0 = tokenBalanceG[dsa][account];
    // With one market for both, the valuation before the withdrawal already lowered principal to the account's balance:
    // `valuationCapsPrincipal` in RelativePositionManagerDeactivate.spec
    require dsa == long => principal0 <= vTokens0;
    withdrawPrincipal(e, long, short, amount);
    mathint burned = vTokens0 - tokenBalanceG[dsa][account];
    assert principalOf(e.msg.sender, long, short) == (burned > principal0 ? 0 : principal0 - burned);
}

/// Part of the principal is left
rule withdrawalLowersPrincipalByBurnSatisfy(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    withdrawPrincipal(e, long, short, amount);
    satisfy principalOf(e.msg.sender, long, short) < principal0 && principalOf(e.msg.sender, long, short) != 0;
}
