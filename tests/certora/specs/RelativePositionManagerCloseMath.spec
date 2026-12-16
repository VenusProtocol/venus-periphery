import "../helpers/RelativePositionManagerMathSummary.spec";

/*
 * RelativePositionManager close arithmetic: the expected amounts of a partial or full close, the tolerance band around
 * them, and the amounts each close path accepts and repays. Long collateral and short debt are any value.
 * `fraction` is the part closed and the tolerance the width of the band, both in basis points.
 */

methods {
    function RelativePositionManager._getLongCollateralBalance(IRelativePositionManager.Position storage) internal returns (uint256)
        => longAmountG;
}

persistent ghost uint256 longAmountG;

/// Expected long and short amounts are the closed part of the balance and of the debt, each rounded down by less than
/// 1 wei (RelativePositionManager.sol:1523, :1524)
rule expectedCloseAmountsRoundDown(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 expectedLong;
    uint256 expectedShort;
    balance, expectedLong, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    assert isFloor(expectedLong, balance * fraction, BPS());
    assert isFloor(expectedShort, posDebt(user, long, short) * fraction, BPS());
}

rule expectedCloseAmountsRoundDownSatisfy(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 expectedLong;
    uint256 expectedShort;
    balance, expectedLong, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    satisfy expectedLong != 0 && expectedLong * BPS() < balance * fraction
        && expectedShort != 0 && expectedShort * BPS() < posDebt(user, long, short) * fraction;
}

/// The lower end of the band is at or below the exact one, by less than 2 wei (RelativePositionManager.sol:1527)
rule lowerBandRoundsDown(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 minLong;
    balance, _, _, minLong, _, _ = closeAmounts(e, user, long, short, fraction);
    mathint exact = balance * fraction * (BPS() - tolerance());
    assert minLong * 10^8 <= exact;
    assert exact < (minLong + 2) * 10^8;
}

/// More than 1 wei of rounding
rule lowerBandRoundsDownSatisfy(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 minLong;
    balance, _, _, minLong, _, _ = closeAmounts(e, user, long, short, fraction);
    satisfy minLong != 0 && tolerance() == 200
        && balance * fraction * (BPS() - tolerance()) > (minLong + 1) * 10^8;
}

/// The upper end of the band is at or below the exact one. Where the long balance does not cap it, it is below by less
/// than 3 wei, and by less than 2 wei at a 2% tolerance (RelativePositionManager.sol:1529, :1532)
rule upperBandRoundsDown(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 maxLong;
    balance, _, _, _, maxLong, _ = closeAmounts(e, user, long, short, fraction);
    mathint exact = balance * fraction * (BPS() + tolerance());
    assert maxLong * 10^8 <= exact;
    assert maxLong < balance => exact < (maxLong + 3) * 10^8;
    assert maxLong < balance && tolerance() == 200 => exact < (maxLong + 2) * 10^8;
}

/// More than 2 wei of rounding, which needs a tolerance above 2%
rule upperBandRoundsDownSatisfy(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 maxLong;
    balance, _, _, _, maxLong, _ = closeAmounts(e, user, long, short, fraction);
    satisfy maxLong != 0 && maxLong < balance
        && balance * fraction * (BPS() + tolerance()) > (maxLong + 2) * 10^8;
}

/// The most a close may repay is at or below the closed debt plus tolerance, by less than 3 wei, and by less than 2 wei
/// at a 2% tolerance (RelativePositionManager.sol:1535)
rule repayLimitRoundsDown(env e, address user, address long, address short, uint256 fraction) {
    uint256 maxShort;
    _, _, _, _, _, maxShort = closeAmounts(e, user, long, short, fraction);
    mathint exact = posDebt(user, long, short) * fraction * (BPS() + tolerance());
    assert maxShort * 10^8 <= exact;
    assert exact < (maxShort + 3) * 10^8;
    assert tolerance() == 200 => exact < (maxShort + 2) * 10^8;
}

rule repayLimitRoundsDownSatisfy(env e, address user, address long, address short, uint256 fraction) {
    uint256 maxShort;
    _, _, _, _, _, maxShort = closeAmounts(e, user, long, short, fraction);
    satisfy maxShort != 0 && tolerance() == 200
        && posDebt(user, long, short) * fraction * (BPS() + tolerance()) > (maxShort + 1) * 10^8;
}

/// The expected long amount always lies inside the band, and the band never passes the long balance, so rounding cannot
/// block a close at the exact amount (RelativePositionManager.sol:1526 to :1532)
rule expectedLongIsInsideBand(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 expectedLong;
    uint256 minLong;
    uint256 maxLong;
    balance, expectedLong, _, minLong, maxLong, _ = closeAmounts(e, user, long, short, fraction);
    assert minLong <= expectedLong && expectedLong <= maxLong && maxLong <= balance;
}

rule expectedLongIsInsideBandSatisfy(env e, address user, address long, address short, uint256 fraction) {
    uint256 balance;
    uint256 expectedLong;
    uint256 minLong;
    uint256 maxLong;
    balance, expectedLong, _, minLong, maxLong, _ = closeAmounts(e, user, long, short, fraction);
    satisfy minLong != 0 && minLong < expectedLong && expectedLong < maxLong && maxLong < balance;
}

/// A profit close redeems long only within the tolerance of the closed part, under 2 wei more below it, and never more
/// than the balance (RelativePositionManager.sol:1565)
rule profitCloseLongStaysInBand(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    uint256 balance;
    balance, _ = validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    assert longToRedeem <= balance;
    assert longToRedeem * 10^8 <= balance * fraction * (BPS() + tolerance());
    assert (longToRedeem + 2) * 10^8 > balance * fraction * (BPS() - tolerance());
}

/// A partial close above the exact part passes
rule profitCloseLongStaysInBandSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    uint256 balance;
    balance, _ = validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    satisfy fraction < BPS() && longToRedeem * BPS() > balance * fraction && balance != 0;
}

/// A profit close repays the closed part of the debt, and a full close adds the tolerance, each rounded down by less
/// than 1 wei (RelativePositionManager.sol:1572)
rule profitCloseRepaysExpectedDebt(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    uint256 repay;
    _, repay = validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    mathint debt = posDebt(user, long, short);
    assert fraction < BPS() => isFloor(repay, debt * fraction, BPS());
    assert fraction == BPS() => isFloor(repay, debt * (BPS() + tolerance()), BPS());
}

rule profitCloseRepaysExpectedDebtSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    uint256 repay;
    _, repay = validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    satisfy fraction == BPS() && repay > posDebt(user, long, short) && posDebt(user, long, short) != 0;
}

/// A profit close is refused unless the swap minimum covers the closed part of the debt, up to 1 wei of rounding
/// (RelativePositionManager.sol:1569)
rule profitCloseMinimumCoversExpectedDebt(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    assert (minOut + 1) * BPS() > posDebt(user, long, short) * fraction;
}

rule profitCloseMinimumCoversExpectedDebtSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 minOut
) {
    validateProfitClose(e, user, long, short, fraction, longToRedeem, minOut);
    satisfy minOut != 0 && minOut * BPS() < posDebt(user, long, short) * fraction;
}

/// A loss close redeems long only within the tolerance of the closed part, under 2 wei more below it, and never more
/// than the balance (RelativePositionManager.sol:1690)
rule lossCloseLongStaysInBand(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 balance;
    balance, _ =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    assert longToRedeem <= balance;
    assert longToRedeem * 10^8 <= balance * fraction * (BPS() + tolerance());
    assert (longToRedeem + 2) * 10^8 > balance * fraction * (BPS() - tolerance());
}

/// A partial close below the exact part passes
rule lossCloseLongStaysInBandSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 balance;
    balance, _ =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy fraction < BPS() && repayFirst != 0 && longToRedeem * BPS() < balance * fraction;
}

/// Both repays of a loss close add up to at least the closed part of the debt, up to 1 wei of rounding
/// (RelativePositionManager.sol:1694 to :1709)
rule lossCloseRepaysExpectedDebt(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    assert (repayFirst + repaySecond + 1) * BPS() > posDebt(user, long, short) * fraction;
}

rule lossCloseRepaysExpectedDebtSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy repayFirst != 0 && repaySecond != 0
        && (repayFirst + repaySecond) * BPS() < posDebt(user, long, short) * fraction;
}

/// Both repays of a loss close add up to at most the closed part of the debt plus the tolerance
/// (RelativePositionManager.sol:1695, :1705)
rule lossCloseRepaysAtMostTolerance(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    assert (repayFirst + repaySecond) * 10^8 <= posDebt(user, long, short) * fraction * (BPS() + tolerance());
}

/// A full close in two legs repays more than the debt, within the tolerance
rule lossCloseRepaysAtMostToleranceSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy fraction == BPS() && repayFirst != 0 && repaySecond != 0
        && repayFirst + repaySecond > posDebt(user, long, short);
}

/// A loss close is refused unless the first minimum covers the first repay, and the first repay plus the second minimum
/// cover the closed part of the debt, up to 1 wei of rounding (RelativePositionManager.sol:1671, :1702)
rule lossCloseMinimumsCoverExpectedDebt(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    assert minOutFirst >= repayFirst;
    assert (repayFirst + minOutSecond + 1) * BPS() > posDebt(user, long, short) * fraction;
}

rule lossCloseMinimumsCoverExpectedDebtSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy repayFirst != 0 && minOutSecond != 0
        && (repayFirst + minOutSecond) * BPS() < posDebt(user, long, short) * fraction;
}

/// A loss close repays nothing in the second leg when the first one already covers the expected debt
/// (RelativePositionManager.sol:1694 to :1699)
rule lossCloseSecondLegIsZeroWhenCovered(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 expectedShort;
    _, _, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    assert repayFirst >= expectedShort => repaySecond == 0;
}

/// The first leg repays more than expected, within the tolerance
rule lossCloseSecondLegIsZeroWhenCoveredSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 expectedShort;
    _, _, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy expectedShort != 0 && repayFirst > expectedShort;
}

/// Otherwise the second leg repays exactly what the first one left of the expected debt. A full close adds the
/// tolerance to that rest, rounded down by less than 1 wei (RelativePositionManager.sol:1699 to :1708)
rule lossCloseSecondLegRepaysTheRest(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 expectedShort;
    _, _, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    mathint rest = expectedShort - repayFirst;
    assert rest > 0 && fraction < BPS() => repaySecond == rest;
    assert rest > 0 && fraction == BPS() => isFloor(repaySecond, rest * (BPS() + tolerance()), BPS());
}

/// A full close in two legs, with the tolerance added
rule lossCloseSecondLegRepaysTheRestSatisfy(
    env e, address user, address long, address short, uint256 fraction, uint256 longToRedeem, uint256 repayFirst,
    uint256 minOutFirst, uint256 minOutSecond
) {
    uint256 expectedShort;
    _, _, expectedShort, _, _, _ = closeAmounts(e, user, long, short, fraction);
    uint256 repaySecond;
    _, repaySecond =
        validateLossClose(e, user, long, short, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    satisfy fraction == BPS() && repayFirst != 0 && repaySecond > expectedShort - repayFirst
        && expectedShort > repayFirst;
}
