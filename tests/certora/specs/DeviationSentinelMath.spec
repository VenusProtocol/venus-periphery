import "../helpers/Rounding.spec";

/*
 * DeviationSentinel deviation percent. Both oracle prices are any value. The rules start from two nonzero prices, because
 * a zero price trips without the percent being computed.
 */

methods {
    function _.underlying() external => underlyingG[calledContract] expect address;
    function _.getPrice(address) external => NONDET;
}

persistent ghost mapping(address => address) underlyingG;

definition distance(mathint a, mathint b) returns mathint = a > b ? a - b : b - a;

/// The deviation percent is the price difference over the oracle price, rounded down to a whole percent
/// (DeviationSentinel.sol:246)
rule deviationPercentRoundsDown(env e, address market) {
    uint256 oraclePrice;
    uint256 sentinelPrice;
    uint256 percent;
    _, oraclePrice, sentinelPrice, percent = checkPriceDeviation(e, market);
    // Scenario under test: both prices were read and neither is zero
    require oraclePrice != 0 && sentinelPrice != 0;
    assert isFloor(percent, distance(oraclePrice, sentinelPrice) * 100, oraclePrice);
}

rule deviationPercentRoundsDownSatisfy(env e, address market) {
    uint256 oraclePrice;
    uint256 sentinelPrice;
    uint256 percent;
    _, oraclePrice, sentinelPrice, percent = checkPriceDeviation(e, market);
    satisfy sentinelPrice != 0 && sentinelPrice < oraclePrice && percent != 0
        && percent * oraclePrice < distance(oraclePrice, sentinelPrice) * 100;
}

/// The check trips exactly when the price difference is at least the configured percent of the oracle price. Thresholds
/// are whole percents, so rounding the deviation down hides nothing (DeviationSentinel.sol:246, :247)
rule deviationTripIsExact(env e, address market) {
    mathint threshold = currentContract.tokenConfigs[underlyingG[market]].deviation;
    bool tripped;
    uint256 oraclePrice;
    uint256 sentinelPrice;
    tripped, oraclePrice, sentinelPrice, _ = checkPriceDeviation(e, market);
    // Scenario under test: both prices were read and neither is zero
    require oraclePrice != 0 && sentinelPrice != 0;
    assert tripped <=> distance(oraclePrice, sentinelPrice) * 100 >= threshold * oraclePrice;
}

/// A sentinel price above the oracle by just the threshold trips
rule deviationTripIsExactSatisfy(env e, address market) {
    mathint threshold = currentContract.tokenConfigs[underlyingG[market]].deviation;
    bool tripped;
    uint256 oraclePrice;
    uint256 sentinelPrice;
    tripped, oraclePrice, sentinelPrice, _ = checkPriceDeviation(e, market);
    satisfy tripped && threshold == 10 && sentinelPrice > oraclePrice && oraclePrice > 1
        && (sentinelPrice - oraclePrice) * 100 == threshold * oraclePrice;
}
