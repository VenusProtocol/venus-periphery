import "../helpers/Rounding.spec";

/*
 * DeviationSentinel deviation percent. The two oracles answer separately, any price per token. The rules start from a
 * watched token with two nonzero prices: an unwatched token is not checked, and a zero price trips without the percent
 * being computed.
 */

methods {
    function RESILIENT_ORACLE() external returns (address) envfree;
    function SENTINEL_ORACLE() external returns (address) envfree;

    function _.underlying() external => underlyingG[calledContract] expect address;
    function _.getPrice(address token) external => priceG[calledContract][token] expect uint256;
}

persistent ghost mapping(address => address) underlyingG;
/// Price per oracle and token
persistent ghost mapping(address => mapping(address => uint256)) priceG;

definition distance(mathint a, mathint b) returns mathint = a > b ? a - b : b - a;

/// What each oracle answers for the market's underlying, whatever the check returns
definition oraclePriceOf(address market) returns uint256 = priceG[RESILIENT_ORACLE()][underlyingG[market]];
definition sentinelPriceOf(address market) returns uint256 = priceG[SENTINEL_ORACLE()][underlyingG[market]];

definition thresholdOf(address market) returns mathint =
    currentContract.tokenConfigs[underlyingG[market]].deviation;

function watchedWithPrices(address market) {
    // Scenario under test: a configured token that is being watched, and neither oracle answers 0
    require thresholdOf(market) != 0 && currentContract.tokenConfigs[underlyingG[market]].enabled;
    require oraclePriceOf(market) != 0 && sentinelPriceOf(market) != 0;
}

/// The deviation percent is the price difference over the oracle price, rounded down to a whole percent
/// (DeviationSentinel.sol:246)
rule deviationPercentRoundsDown(env e, address market) {
    watchedWithPrices(market);
    uint256 percent;
    _, _, _, percent = checkPriceDeviation(e, market);
    assert isFloor(percent, distance(oraclePriceOf(market), sentinelPriceOf(market)) * 100, oraclePriceOf(market));
}

rule deviationPercentRoundsDownSatisfy(env e, address market) {
    watchedWithPrices(market);
    uint256 percent;
    _, _, _, percent = checkPriceDeviation(e, market);
    satisfy sentinelPriceOf(market) < oraclePriceOf(market) && percent != 0
        && percent * oraclePriceOf(market) < distance(oraclePriceOf(market), sentinelPriceOf(market)) * 100;
}

/// For a watched token the check trips exactly when the two oracles differ by at least the configured percent of the
/// oracle price, and it returns the price of each oracle. Thresholds are whole percents, so rounding the deviation down
/// hides nothing (DeviationSentinel.sol:229, :230, :246, :247)
rule deviationTripIsExact(env e, address market) {
    watchedWithPrices(market);
    bool tripped;
    uint256 oraclePrice;
    uint256 sentinelPrice;
    tripped, oraclePrice, sentinelPrice, _ = checkPriceDeviation(e, market);
    assert oraclePrice == oraclePriceOf(market) && sentinelPrice == sentinelPriceOf(market);
    assert tripped <=> distance(oraclePriceOf(market), sentinelPriceOf(market)) * 100
        >= thresholdOf(market) * oraclePriceOf(market);
}

/// A sentinel price above the oracle by just the threshold trips
rule deviationTripIsExactSatisfy(env e, address market) {
    watchedWithPrices(market);
    bool tripped;
    tripped, _, _, _ = checkPriceDeviation(e, market);
    satisfy tripped && thresholdOf(market) == 10 && oraclePriceOf(market) > 1
        && sentinelPriceOf(market) > oraclePriceOf(market)
        && (sentinelPriceOf(market) - oraclePriceOf(market)) * 100 == thresholdOf(market) * oraclePriceOf(market);
}
