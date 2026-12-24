import "../helpers/RelativePositionManagerMathSummary.spec";

/*
 * RelativePositionManager capital arithmetic: capital used, capital left, borrow limit and withdrawable principal. The
 * USD values and the maximum leverage are any value here; their own arithmetic is in RelativePositionManagerMath.spec.
 */

methods {
    function RelativePositionManager._getPositionValuesUSD(IRelativePositionManager.Position storage) internal
        returns (IRelativePositionManager.PositionValuesUSD memory) => anyValues();
    function RelativePositionManager._getMaxLeverage(address dsaVToken, address longVToken) internal returns (uint256)
        => maxLeverageG[dsaVToken][longVToken];
}

persistent ghost uint256 longUsdG;
persistent ghost uint256 borrowUsdG;
persistent ghost uint256 principalUsdG;
persistent ghost uint256 dsaPriceG;
persistent ghost uint256 shortPriceG;
persistent ghost mapping(address => mapping(address => uint256)) maxLeverageG;

function anyValues() returns IRelativePositionManager.PositionValuesUSD {
    IRelativePositionManager.PositionValuesUSD values;
    // Any five values, the same ones for every read in a rule
    require values.longValueUSD == longUsdG && values.borrowValueUSD == borrowUsdG
        && values.suppliedPrincipalUSD == principalUsdG && values.dsaPrice == dsaPriceG
        && values.shortPrice == shortPriceG;
    return values;
}

/// Debt value not covered by the long collateral, with 36 decimals and no rounding. Negative when it is covered
definition uncoveredDebt(
    IRelativePositionManager.PositionValuesUSD values, address user, address long, address short
) returns mathint =
    values.borrowValueUSD * ONE() - values.longValueUSD * collateralFactorG[posLong(user, long, short)];

/// Capital used by leverage is the debt value divided by the leverage, rounded up by less than one unit
/// (RelativePositionManager.sol:1466)
rule nominalCapitalRoundsUp(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    assert isCeil(info.nominalCapitalUtilized, values.borrowValueUSD * ONE(), info.clampedLeverage);
}

rule nominalCapitalRoundsUpSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    satisfy info.clampedLeverage > ONE() && values.borrowValueUSD != 0
        && info.nominalCapitalUtilized * info.clampedLeverage > values.borrowValueUSD * ONE();
}

/// Capital used by collateral factors covers the whole debt value the long collateral does not back
/// (RelativePositionManager.sol:1471 to :1480)
rule actualCapitalRoundsUp(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    mathint factor = collateralFactorG[posDsa(user, long, short)];
    assert factor != 0 => info.actualCapitalUtilized * factor >= uncoveredDebt(values, user, long, short);
}

rule actualCapitalRoundsUpSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    mathint factor = collateralFactorG[posDsa(user, long, short)];
    satisfy factor != 0 && values.longValueUSD != 0 && uncoveredDebt(values, user, long, short) > 0
        && info.actualCapitalUtilized * factor > uncoveredDebt(values, user, long, short);
}

/// Capital used by collateral factors is above the exact figure by less than one unit for its own division, plus one
/// unit of debt value for the long collateral rounded down before it (RelativePositionManager.sol:1471, :1480)
rule actualCapitalDustBound(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    mathint factor = collateralFactorG[posDsa(user, long, short)];
    assert factor != 0 && info.actualCapitalUtilized != 0
        => (info.actualCapitalUtilized - 1) * factor < uncoveredDebt(values, user, long, short) + ONE();
}

/// Both roundings add up to more than one unit
rule actualCapitalDustBoundSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    mathint factor = collateralFactorG[posDsa(user, long, short)];
    satisfy factor != 0 && info.actualCapitalUtilized > 1
        && (info.actualCapitalUtilized - 1) * factor > uncoveredDebt(values, user, long, short);
}

/// Capital is left only when the rest of the principal backs the whole debt twice over: at the position's leverage, and
/// at the collateral factors (RelativePositionManager.sol:1483 to :1487)
rule availableCapitalExcludesUsedCapital(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    mathint used = values.suppliedPrincipalUSD - info.availableCapitalUSD;
    assert used >= 0;
    assert info.availableCapitalUSD != 0 => used * info.clampedLeverage >= values.borrowValueUSD * ONE();
    assert info.availableCapitalUSD != 0
        => used * collateralFactorG[posDsa(user, long, short)] >= uncoveredDebt(values, user, long, short);
}

/// Some capital is used and some is left, with the collateral factors as the tighter limit
rule availableCapitalExcludesUsedCapitalSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    satisfy info.availableCapitalUSD != 0 && info.nominalCapitalUtilized != 0
        && info.actualCapitalUtilized > info.nominalCapitalUtilized;
}

/// The leverage used is the smaller of the position's own and the current maximum (RelativePositionManager.sol:1461)
rule leverageIsClampedToMaximum(env e, address user, address long, address short) {
    uint256 maxLeverage;
    IRelativePositionManager.UtilizationInfo info;
    _, maxLeverage, info = valuesAndUtilization(e, user, long, short);
    uint256 own = posLeverage(user, long, short);
    assert info.clampedLeverage <= own && info.clampedLeverage <= maxLeverage;
    assert info.clampedLeverage == own || info.clampedLeverage == maxLeverage;
}

/// Collateral factors fell after activation, so the maximum applies
rule leverageIsClampedToMaximumSatisfy(env e, address user, address long, address short) {
    uint256 maxLeverage;
    IRelativePositionManager.UtilizationInfo info;
    _, maxLeverage, info = valuesAndUtilization(e, user, long, short);
    satisfy maxLeverage > ONE() && info.clampedLeverage == maxLeverage && maxLeverage < posLeverage(user, long, short);
}

/// The borrow limit is worth at most capital left times leverage, and is below it by less than 1 wei plus one unit of
/// USD value in the short token (RelativePositionManager.sol:1435, :1441)
rule borrowLimitRoundsDown(env e, address user, address long, address short) {
    IRelativePositionManager.UtilizationInfo info;
    uint256 limit;
    _, info, limit = utilizationAndBorrowLimit(e, user, long, short);
    mathint price = priceG[posShort(user, long, short)];
    mathint exact = info.availableCapitalUSD * info.clampedLeverage;
    assert limit * price <= exact;
    assert exact < (limit + 1) * price + ONE();
}

rule borrowLimitRoundsDownSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.UtilizationInfo info;
    uint256 limit;
    _, info, limit = utilizationAndBorrowLimit(e, user, long, short);
    satisfy limit != 0 && info.clampedLeverage > ONE()
        && limit * priceG[posShort(user, long, short)] < info.availableCapitalUSD * info.clampedLeverage;
}

/// Borrowing the whole limit keeps the old debt value plus the new one within principal times leverage
/// (RelativePositionManager.sol:1430 to :1441)
rule borrowLimitKeepsDebtWithinLeverage(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    uint256 limit;
    values, info, limit = utilizationAndBorrowLimit(e, user, long, short);
    assert limit != 0 => values.borrowValueUSD * ONE() + limit * priceG[posShort(user, long, short)]
        <= values.suppliedPrincipalUSD * info.clampedLeverage;
}

rule borrowLimitKeepsDebtWithinLeverageSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    uint256 limit;
    values, info, limit = utilizationAndBorrowLimit(e, user, long, short);
    satisfy limit != 0 && values.borrowValueUSD != 0 && info.clampedLeverage > ONE();
}

/// Withdrawable principal is the capital left divided by the settlement asset's price, rounded down by less than 1 wei
/// (RelativePositionManager.sol:1490)
rule withdrawableRoundsDown(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    assert isFloor(info.withdrawableAmount, info.availableCapitalUSD * ONE(), values.dsaPrice);
}

rule withdrawableRoundsDownSatisfy(env e, address user, address long, address short) {
    IRelativePositionManager.PositionValuesUSD values;
    IRelativePositionManager.UtilizationInfo info;
    values, _, info = valuesAndUtilization(e, user, long, short);
    satisfy info.withdrawableAmount != 0 && values.borrowValueUSD != 0
        && info.withdrawableAmount * values.dsaPrice < info.availableCapitalUSD * ONE();
}
