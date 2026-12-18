import "../helpers/RelativePositionManagerMathSummary.spec";

/*
 * RelativePositionManager arithmetic, one formula at a time on the real internal functions: ceiling division, treasury
 * gross up, maximum leverage, swap surplus limit, USD values, and principal and long collateral when both sit in one
 * market. Market reads, prices and balances are any value.
 */

methods {
    function ceilDivOf(uint256, uint256) external returns (uint256) envfree;
    function treasuryGrossupOf(uint256, uint256) external returns (uint256) envfree;
    function maxLeverageOf(address, address) external returns (uint256) envfree;
    function validateShortDust(address, address, uint256, uint256) external envfree;
}

/// The collateral factor product the exact maximum leverage divides by, scaled by 1e22: 1 - longCF * (1 - tolerance)
definition leverageDivisor(address long) returns mathint =
    10^22 - collateralFactorG[long] * (BPS() - tolerance());

/// Ceiling division rounds up by less than one unit (RelativePositionManager.sol:1931)
rule ceilDivRoundsUp(uint256 a, uint256 b) {
    uint256 q = ceilDivOf(a, b);
    assert isCeil(q, a, b);
}

rule ceilDivRoundsUpSatisfy(uint256 a, uint256 b) {
    uint256 q = ceilDivOf(a, b);
    satisfy q > 1 && q * b > a;
}

/// The treasury gross up is the smallest redeem that still covers `amount` after the treasury cut
/// (RelativePositionManager.sol:1619)
rule treasuryGrossupRoundsUp(uint256 amount, uint256 treasuryPercent) {
    // The Core comptroller rejects a treasury percent of 1e18 or more
    require treasuryPercent < ONE();
    uint256 redeem = treasuryGrossupOf(amount, treasuryPercent);
    assert isCeil(redeem, amount * ONE(), ONE() - treasuryPercent);
}

rule treasuryGrossupRoundsUpSatisfy(uint256 amount, uint256 treasuryPercent) {
    uint256 redeem = treasuryGrossupOf(amount, treasuryPercent);
    satisfy treasuryPercent != 0 && redeem > amount && redeem * (ONE() - treasuryPercent) > amount * ONE();
}

/// Above the 1x floor, the maximum leverage never exceeds dsaCF / (1 - longCF * (1 - tolerance))
/// (RelativePositionManager.sol:1858 to :1862)
rule maxLeverageRoundsDown(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    assert leverage > ONE() => leverage * leverageDivisor(long) <= collateralFactorG[dsa] * 10^22;
}

rule maxLeverageRoundsDownSatisfy(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    satisfy leverage > 2 * ONE() && tolerance() == 200
        && leverage * leverageDivisor(long) < collateralFactorG[dsa] * 10^22;
}

/// The maximum leverage is never below 1x (RelativePositionManager.sol:1863)
rule maxLeverageIsAtLeastOne(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    assert leverage >= ONE();
}

/// The floor applies: the formula alone gives less than 1x
rule maxLeverageIsAtLeastOneSatisfy(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    satisfy collateralFactorG[dsa] != 0 && collateralFactorG[dsa] * 10^22 < ONE() * leverageDivisor(long);
}

/// One wei more leverage, over a divisor one unit (1e-18) larger, would pass the exact maximum. Both divisions in the
/// formula so lose less than one unit each (RelativePositionManager.sol:1860, :1862)
rule maxLeverageDustBound(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    assert (leverage + 1) * (leverageDivisor(long) + 10^4) > collateralFactorG[dsa] * 10^22;
}

rule maxLeverageDustBoundSatisfy(address dsa, address long) {
    uint256 leverage = maxLeverageOf(dsa, long);
    // More than one wei of rounding, so the larger divisor is needed in the bound
    satisfy leverage > ONE() && (leverage + 1) * leverageDivisor(long) < collateralFactorG[dsa] * 10^22;
}

/// The swap surplus check passes exactly when the surplus is at most tolerance times the amount repaid. Rounding the
/// limit down rejects nothing extra (RelativePositionManager.sol:1644)
rule shortDustLimitIsExact(address account, address token, uint256 balanceBefore, uint256 repaid) {
    // Token amounts are far below 2^128, and the setter keeps the tolerance at 10000 or less, so nothing overflows
    require repaid < 2^128 && tolerance() <= BPS();
    mathint surplus = balanceG[token][account] - balanceBefore;
    validateShortDust@withrevert(account, token, balanceBefore, repaid);
    assert lastReverted <=> surplus * BPS() > repaid * tolerance();
}

/// A surplus above zero passes while the limit is not a whole number
rule shortDustLimitIsExactSatisfy(address account, address token, uint256 balanceBefore, uint256 repaid) {
    mathint surplus = balanceG[token][account] - balanceBefore;
    validateShortDust(account, token, balanceBefore, repaid);
    satisfy surplus > 0 && balanceBefore != 0 && (surplus + 1) * BPS() > repaid * tolerance()
        && surplus * BPS() < repaid * tolerance();
}

/// The long value in USD rounds down by less than one unit (RelativePositionManager.sol:1811)
rule longValueRoundsDown(env e, address user, address long, address short) {
    uint256 longAmount;
    IRelativePositionManager.PositionValuesUSD values;
    longAmount, _, values = balancesAndValues(e, user, long, short);
    assert isFloor(values.longValueUSD, longAmount * priceG[posLong(user, long, short)], ONE());
}

rule longValueRoundsDownSatisfy(env e, address user, address long, address short) {
    uint256 longAmount;
    IRelativePositionManager.PositionValuesUSD values;
    longAmount, _, values = balancesAndValues(e, user, long, short);
    satisfy values.longValueUSD != 0
        && values.longValueUSD * ONE() < longAmount * priceG[posLong(user, long, short)];
}

/// The debt value in USD rounds down by less than one unit (RelativePositionManager.sol:1812)
rule borrowValueRoundsDown(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    _, _, values = balancesAndValues(e, user, long, short);
    assert isFloor(
        values.borrowValueUSD, posDebt(user, long, short) * priceG[posShort(user, long, short)], ONE()
    );
}

rule borrowValueRoundsDownSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    _, _, values = balancesAndValues(e, user, long, short);
    satisfy values.borrowValueUSD != 0
        && values.borrowValueUSD * ONE() < posDebt(user, long, short) * priceG[posShort(user, long, short)];
}

/// The principal value in USD rounds down by less than one unit (RelativePositionManager.sol:1813)
rule principalValueRoundsDown(env e, address user, address long, address short) {
    uint256 principal;
    IRelativePositionManager.PositionValuesUSD values;
    _, principal, values = balancesAndValues(e, user, long, short);
    assert isFloor(values.suppliedPrincipalUSD, principal * priceG[posDsa(user, long, short)], ONE());
}

rule principalValueRoundsDownSatisfy(env e, address user, address long, address short) {
    uint256 principal;
    IRelativePositionManager.PositionValuesUSD values;
    _, principal, values = balancesAndValues(e, user, long, short);
    satisfy values.suppliedPrincipalUSD != 0
        && values.suppliedPrincipalUSD * ONE() < principal * priceG[posDsa(user, long, short)];
}

/// With principal and long in one market, principal is the tracked vTokens at the exchange rate, rounded down by less
/// than 1 wei of the underlying (RelativePositionManager.sol:1756)
rule principalFromVTokensRoundsDown(env e, address user, address long, address short) {
    address market = posDsa(user, long, short);
    // Scenario under test: the settlement asset is the long asset
    require market == posLong(user, long, short);
    uint256 principal = principalBalance(e, user, long, short);
    assert isFloor(principal, posPrincipal(user, long, short) * rateG[market], ONE());
}

rule principalFromVTokensRoundsDownSatisfy(env e, address user, address long, address short) {
    address market = posDsa(user, long, short);
    uint256 principal = principalBalance(e, user, long, short);
    satisfy market == posLong(user, long, short) && principal != 0
        && principal * ONE() < posPrincipal(user, long, short) * rateG[market];
}

/// With principal and long in one market, long collateral is the vTokens above the tracked principal at the exchange
/// rate, rounded down by less than 1 wei of the underlying (RelativePositionManager.sol:1782)
rule longFromVTokensRoundsDown(env e, address user, address long, address short) {
    address market = posLong(user, long, short);
    // Scenario under test: the settlement asset is the long asset
    require market == posDsa(user, long, short);
    uint256 longAmount = longBalance(e, user, long, short);
    mathint longVTokens = balanceG[market][posAccount(user, long, short)] - posPrincipal(user, long, short);
    assert isFloor(longAmount, longVTokens * rateG[market], ONE());
}

rule longFromVTokensRoundsDownSatisfy(env e, address user, address long, address short) {
    address market = posLong(user, long, short);
    uint256 longAmount = longBalance(e, user, long, short);
    mathint longVTokens = balanceG[market][posAccount(user, long, short)] - posPrincipal(user, long, short);
    satisfy market == posDsa(user, long, short) && posPrincipal(user, long, short) != 0 && longAmount != 0
        && longAmount * ONE() < longVTokens * rateG[market];
}

/// With both in one market, principal plus long is never worth more than the account's vTokens, and less than 2 wei
/// below them (RelativePositionManager.sol:1756, :1782)
rule principalPlusLongIsWholeBalance(env e, address user, address long, address short) {
    address market = posLong(user, long, short);
    // Scenario under test: the settlement asset is the long asset
    require market == posDsa(user, long, short);
    uint256 principal;
    uint256 longAmount;
    principal, longAmount = principalAndLongBalance(e, user, long, short);
    mathint balanceScaled = balanceG[market][posAccount(user, long, short)] * rateG[market];
    assert (principal + longAmount) * ONE() <= balanceScaled;
    assert balanceScaled < (principal + longAmount + 2) * ONE();
}

rule principalPlusLongIsWholeBalanceSatisfy(env e, address user, address long, address short) {
    address market = posLong(user, long, short);
    uint256 principal;
    uint256 longAmount;
    principal, longAmount = principalAndLongBalance(e, user, long, short);
    satisfy market == posDsa(user, long, short) && principal != 0 && longAmount != 0
        && (principal + longAmount) * ONE() < balanceG[market][posAccount(user, long, short)] * rateG[market];
}

/// Profit kept in the same market adds its vTokens to principal, rounded down by less than one vToken unit
/// (RelativePositionManager.sol:1175)
rule convertedProfitRoundsDown(
    env e, address user, address long, address short, address longVToken, address dsaVToken, uint256 amount, bytes data
) {
    // Scenario under test: both markets hold the same token, so nothing is swapped
    require underlyingG[longVToken] == underlyingG[dsaVToken];
    mathint principal0 = posPrincipal(user, long, short);
    convertLongToPrincipal(e, user, long, short, longVToken, dsaVToken, amount, data);
    mathint added = posPrincipal(user, long, short) - principal0;
    assert isFloor(added, amount * ONE(), rateG[dsaVToken]);
}

rule convertedProfitRoundsDownSatisfy(
    env e, address user, address long, address short, address longVToken, address dsaVToken, uint256 amount, bytes data
) {
    mathint principal0 = posPrincipal(user, long, short);
    convertLongToPrincipal(e, user, long, short, longVToken, dsaVToken, amount, data);
    mathint added = posPrincipal(user, long, short) - principal0;
    satisfy underlyingG[longVToken] == underlyingG[dsaVToken] && principal0 != 0 && added != 0
        && added * rateG[dsaVToken] < amount * ONE();
}
