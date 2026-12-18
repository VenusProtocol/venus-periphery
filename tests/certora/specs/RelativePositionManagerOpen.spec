import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager borrowing, principal supply and withdrawal: the short amount stays within the borrow limit,
 * the account opens exactly that, a supply raises the stored principal by what it minted and leaves no allowance, and a
 * withdrawal stays within the withdrawable amount and lowers the stored principal.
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

// ---------------------------------------------------------------- principal supply

/// Supplying raises stored principal by exactly the vTokens minted to the account, never zero. With one market for long
/// and principal, it is first lowered to the account's balance if it was above it
/// (RelativePositionManager.sol:1363, :1372 to :1375)
rule supplyRaisesPrincipalByMint(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint vTokens0 = tokenBalanceG[dsa][account];
    mathint minted0 = coreMintedG[dsa][account];
    supplyPrincipal(e, long, short, amount);
    mathint minted = coreMintedG[dsa][account] - minted0;
    assert minted > 0;
    mathint start = dsa == long && principal0 > vTokens0 ? vTokens0 : principal0;
    assert principalOf(e.msg.sender, long, short) == start + minted;
}

/// One market for both, vTokens seized before, and a mint of another number than the amount
rule supplyRaisesPrincipalByMintSatisfy(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint vTokens0 = tokenBalanceG[long][account];
    supplyPrincipal(e, long, short, amount);
    satisfy dsaOf(e.msg.sender, long, short) == long && principal0 > vTokens0 && vTokens0 != 0
        && principalOf(e.msg.sender, long, short) != vTokens0 + amount;
}

/// Supplying takes exactly the amount named from the caller (RelativePositionManager.sol:1368)
rule supplyTakesTheAmountNamed(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address asset = coreUnderlyingG[dsaOf(e.msg.sender, long, short)];
    mathint caller0 = tokenBalanceG[asset][e.msg.sender];
    supplyPrincipal(e, long, short, amount);
    assert caller0 - tokenBalanceG[asset][e.msg.sender] == to_mathint(amount);
}

rule supplyTakesTheAmountNamedSatisfy(env e, address long, address short, uint256 amount) {
    requirePosition(e, long, short);
    address asset = coreUnderlyingG[dsaOf(e.msg.sender, long, short)];
    supplyPrincipal(e, long, short, amount);
    satisfy amount > 1 && tokenBalanceG[asset][e.msg.sender] != 0;
}

/// Scaling takes exactly the additional principal named from the caller. When the settlement market is also the long or
/// short one, leftover swap tokens come back in the same token, so the caller pays no more than that
/// (RelativePositionManager.sol:866, :1368)
rule scaleTakesThePrincipalNamed(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    address asset = coreUnderlyingG[dsa];
    mathint caller0 = tokenBalanceG[asset][e.msg.sender];
    scalePosition(e, long, short, principal, amount, minOut, data);
    mathint paid = caller0 - tokenBalanceG[asset][e.msg.sender];
    assert paid <= to_mathint(principal);
    assert dsa != long && dsa != short => paid == to_mathint(principal);
}

/// Principal and borrowed amount are different numbers
rule scaleTakesThePrincipalNamedSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint caller0 = tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender];
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy dsa != long && dsa != short && principal != 0 && principal != amount
        && caller0 - tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender] == to_mathint(principal);
}

/// The same for the initial principal of an activation (RelativePositionManager.sol:823, :1368)
rule activationTakesThePrincipalNamed(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    address dsa = dsaVTokens(index);
    // The facts `requirePosition` states for a stored settlement market, for the one chosen here
    requireUnrelatedMarkets(long, dsa);
    requireUnrelatedMarkets(short, dsa);
    requireOutsider(e.msg.sender, dsa);
    address asset = coreUnderlyingG[dsa];
    mathint caller0 = tokenBalanceG[asset][e.msg.sender];
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    // The caller called before the account this call may deploy existed
    require accountOf(e.msg.sender, long, short) != e.msg.sender;
    mathint paid = caller0 - tokenBalanceG[asset][e.msg.sender];
    assert paid <= to_mathint(principal);
    assert dsa != long && dsa != short => paid == to_mathint(principal);
}

/// A first activation with three different markets
rule activationTakesThePrincipalNamedSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    address dsa = dsaVTokens(index);
    address account0 = accountOf(e.msg.sender, long, short);
    mathint caller0 = tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender];
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account0 == 0 && dsa != long && dsa != short && principal != amount
        && caller0 - tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender] == to_mathint(principal);
}

/// Scaling raises stored principal by exactly the vTokens minted for the additional principal. With one market for long
/// and principal, it is first lowered to the account's balance if it was above it
/// (RelativePositionManager.sol:866, :1363, :1375)
rule scaleRaisesPrincipalByMint(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint vTokens0 = tokenBalanceG[dsa][account];
    mathint minted0 = coreMintedG[dsa][account];
    scalePosition(e, long, short, principal, amount, minOut, data);
    mathint minted = coreMintedG[dsa][account] - minted0;
    mathint start = dsa == long && principal0 > vTokens0 ? vTokens0 : principal0;
    assert principal != 0 <=> minted > 0;
    // With one market and nothing supplied, only the borrow limit, any value here, may lower the stored principal
    assert dsa != long || principal != 0 => principalOf(e.msg.sender, long, short) == start + minted;
}

/// The position had principal, and the mint gives another number of vTokens than the amount
rule scaleRaisesPrincipalByMintSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    requirePosition(e, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy dsaOf(e.msg.sender, long, short) != long && principal0 != 0 && principal != 0
        && principalOf(e.msg.sender, long, short) > principal0
        && principalOf(e.msg.sender, long, short) != principal0 + principal;
}

/// Activation stores exactly the vTokens minted for the initial principal, never zero
/// (RelativePositionManager.sol:823, :1372 to :1375)
rule activationStoresMintedPrincipal(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data, address account
) {
    address dsa = dsaVTokens(index);
    // An inactive position stores no principal: it starts at zero and every deactivation clears it
    // (`deactivationClearsPosition` in RelativePositionManagerDeactivate.spec)
    require principalOf(e.msg.sender, long, short) == 0;
    // No Core market is its own underlying
    require coreUnderlyingG[dsa] != dsa;
    mathint minted0 = coreMintedG[dsa][account];
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    // Picks the caller's account, which the call may have deployed
    require accountOf(e.msg.sender, long, short) == account;
    mathint minted = coreMintedG[dsa][account] - minted0;
    assert minted > 0 && principalOf(e.msg.sender, long, short) == minted;
}

/// A first activation, and a mint of another number than the amount
rule activationStoresMintedPrincipalSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    uint256 principal0 = principalOf(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account0 == 0 && principal0 == 0 && principalOf(e.msg.sender, long, short) != principal;
}

/// Opening, scaling, supplying and withdrawing leave no new allowance from the manager: the settlement market spends
/// the one given for the principal in full (RelativePositionManager.sol:1369)
rule supplyLeavesNoAllowance(
    env e, method f, address long, address short, address token, address spender
) filtered { f -> isUserCall(f) && !isCloseCall(f) && !isDeactivateCall(f) } {
    // Holds before the first call, and after each one by this rule and `closeLeavesNoAllowance` in
    // RelativePositionManagerClose.spec
    require tokenAllowanceG[token][currentContract][spender] == 0;
    // No token has a supply of 2^256 - 1, the one amount that counts as unlimited
    require tokenBalanceG[token][e.msg.sender] != max_uint256;
    userCall(e, f, long, short);
    assert tokenAllowanceG[token][currentContract][spender] == 0;
}

/// Principal was supplied, in the three calls that can do so
rule supplyLeavesNoAllowanceSatisfy(
    env e, method f, address long, address short, address market, address account
) filtered {
    f -> isOpenCall(f) || f.selector == sig:supplyPrincipal(address,address,uint256).selector
} {
    address asset = coreUnderlyingG[market];
    mathint minted0 = coreMintedG[market][account];
    uint256 caller0 = tokenBalanceG[asset][e.msg.sender];
    userCall(e, f, long, short);
    satisfy coreMintedG[market][account] > minted0 && tokenBalanceG[asset][e.msg.sender] < caller0
        && tokenAllowanceG[asset][currentContract][market] == 0;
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
