import "../helpers/EBrakeOwner.spec";
import "../helpers/InitializeOnce.spec";
import "../helpers/SentinelBrakeSummary.spec";

/*
 * DeviationSentinel: who can trigger it, for which tokens, and which EBrake calls follow from the two prices.
 *
 * EBrake calls are counted in SentinelBrakeSummary.spec. Both oracles and the vToken's underlying are any value; the
 * two oracles answer separately. The size of the deviation percent is not asserted here, only what follows from it.
 */

methods {
    function EBRAKE() external returns (address) envfree;
    function RESILIENT_ORACLE() external returns (address) envfree;
    function SENTINEL_ORACLE() external returns (address) envfree;
    function trustedKeepers(address) external returns (bool) envfree;
    function tokenConfigs(address) external returns (uint8, bool) envfree;

    function _.underlying() external => marketUnderlyingG[calledContract] expect address;
    function _.getPrice(address token) external => oraclePriceG[calledContract][token] expect uint256;
}

use rule accessManagerChangesOnlyByOwner;
use rule accessManagerChangesOnlyByOwnerSatisfy;
use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;
use rule keeperIsStoredAsAsked;
use rule keeperIsStoredAsAskedSatisfy;
use rule onlyTheSetterChangesKeepers;
use rule onlyTheSetterChangesKeepersSatisfy;

persistent ghost mapping(address => address) marketUnderlyingG;
persistent ghost mapping(address => mapping(address => uint256)) oraclePriceG;

definition isHandler(method f) returns bool = f.selector == sig:handleDeviation(address).selector;

definition deviationOf(address token) returns uint8 = currentContract.tokenConfigs[token].deviation;
definition isWatched(address token) returns bool = currentContract.tokenConfigs[token].enabled;

/// Every setter reverts for a caller the ACM denies (DeviationSentinel.sol:141, :157, :174). The handler is in
/// `onlyTrustedKeepersHandle`, the owner's calls in `accessManagerChangesOnlyByOwner`; `initialize` runs once
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f) && !isHandler(f)
} {
    // Scenario under test: the ACM denies the caller
    require !aclAllowedG[e.msg.sender];
    f@withrevert(e, args);
    assert lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f) && !isHandler(f)
} {
    f@withrevert(e, args);
    satisfy !lastReverted && aclAllowedG[e.msg.sender];
}

/// The handler reverts for anyone who is not a trusted keeper, whatever the ACM says (DeviationSentinel.sol:106)
rule onlyTrustedKeepersHandle(env e, address market) {
    bool trusted = trustedKeepers(e.msg.sender);
    handleDeviation@withrevert(e, market);
    assert !trusted => lastReverted;
}

rule onlyTrustedKeepersHandleSatisfy(env e, address market) {
    mathint calls0 = brakeCallsG;
    handleDeviation@withrevert(e, market);
    satisfy !lastReverted && !aclAllowedG[e.msg.sender] && brakeCallsG > calls0;
}

/// The handler goes through only for a token that has a deviation set and is being watched
/// (DeviationSentinel.sol:196, :197)
rule onlyWatchedTokensAreHandled(env e, address market) {
    address token = marketUnderlyingG[market];
    handleDeviation@withrevert(e, market);
    assert !lastReverted => deviationOf(token) != 0 && isWatched(token);
}

/// Watching was off and gets switched on first
rule onlyWatchedTokensAreHandledSatisfy(env e1, env e2, address market) {
    bool watched0 = isWatched(marketUnderlyingG[market]);
    mathint calls0 = brakeCallsG;
    setTokenMonitoringEnabled(e1, marketUnderlyingG[market], true);
    handleDeviation@withrevert(e2, market);
    satisfy !lastReverted && !watched0 && brakeCallsG > calls0;
}

/// No function but the handler calls EBrake (DeviationSentinel.sol:205, :208, :209)
rule onlyTheHandlerBrakes(env e, method f, calldataarg args) {
    mathint calls0 = brakeCallsG;
    f(e, args);
    assert brakeCallsG != calls0 => isHandler(f);
}

rule onlyTheHandlerBrakesSatisfy(env e, address market) {
    mathint calls0 = brakeCallsG;
    handleDeviation(e, market);
    satisfy brakeCallsG == calls0 + 2;
}

/// EBrake is called exactly when the check reports a deviation. A sentinel price above the oracle price pauses
/// borrowing; any other breach sets the factor to 0 and pauses supply. Nothing else is called, and only for this market
/// (DeviationSentinel.sol:201 to :211)
rule actionFollowsPrices(env e, address market) {
    address token = marketUnderlyingG[market];
    uint256 oraclePrice = oraclePriceG[RESILIENT_ORACLE()][token];
    uint256 sentinelPrice = oraclePriceG[SENTINEL_ORACLE()][token];
    address brake = EBRAKE();
    mathint calls0 = brakeCallsG;
    mathint borrow0 = borrowPausesG[brake][market];
    mathint supply0 = supplyPausesG[brake][market];
    mathint factor0 = factorCutsG[brake][market][0];

    bool breached;
    breached, _, _, _ = checkPriceDeviation(e, market);
    handleDeviation(e, market);

    bool above = sentinelPrice > oraclePrice;
    assert brakeCallsG - calls0 == (!breached ? 0 : (above ? 1 : 2));
    assert borrowPausesG[brake][market] - borrow0 == (breached && above ? 1 : 0);
    assert supplyPausesG[brake][market] - supply0 == (breached && !above ? 1 : 0);
    assert factorCutsG[brake][market][0] - factor0 == (breached && !above ? 1 : 0);
}

/// Both prices are nonzero and the sentinel price is above by a real breach
rule actionFollowsPricesSatisfy(env e, address market) {
    address token = marketUnderlyingG[market];
    uint256 oraclePrice = oraclePriceG[RESILIENT_ORACLE()][token];
    uint256 sentinelPrice = oraclePriceG[SENTINEL_ORACLE()][token];
    mathint borrow0 = borrowPausesG[EBRAKE()][market];
    handleDeviation(e, market);
    satisfy oraclePrice != 0 && sentinelPrice > oraclePrice && borrowPausesG[EBRAKE()][market] == borrow0 + 1;
}

/// For a watched token a zero price from either oracle is a breach (DeviationSentinel.sol:232)
rule zeroPriceIsABreach(env e, address market) {
    address token = marketUnderlyingG[market];
    // Scenario under test: the token is watched and one oracle answers 0
    require deviationOf(token) != 0 && isWatched(token);
    require oraclePriceG[RESILIENT_ORACLE()][token] == 0 || oraclePriceG[SENTINEL_ORACLE()][token] == 0;
    bool breached;
    breached, _, _, _ = checkPriceDeviation(e, market);
    assert breached;
}

/// A zero sentinel price ends in a factor cut and a supply pause
rule zeroPriceIsABreachSatisfy(env e, address market) {
    address token = marketUnderlyingG[market];
    address brake = EBRAKE();
    mathint supply0 = supplyPausesG[brake][market];
    mathint factor0 = factorCutsG[brake][market][0];
    handleDeviation(e, market);
    satisfy oraclePriceG[RESILIENT_ORACLE()][token] != 0 && oraclePriceG[SENTINEL_ORACLE()][token] == 0
        && supplyPausesG[brake][market] == supply0 + 1 && factorCutsG[brake][market][0] == factor0 + 1;
}

/// A stored deviation never exceeds MAX_DEVIATION, 100 percent (DeviationSentinel.sol:161)
invariant deviationWithinMax(address token)
    deviationOf(token) <= 100;

/// The limit itself can be stored
rule deviationWithinMaxSatisfy(env e, address token, DeviationSentinel.DeviationConfig config) {
    requireInvariant deviationWithinMax(token);
    uint8 before = deviationOf(token);
    setTokenConfig(e, token, config);
    satisfy before != 100 && deviationOf(token) == 100;
}

/// A watched token always has a nonzero deviation (DeviationSentinel.sol:160, :179)
invariant watchedTokenHasDeviation(address token)
    isWatched(token) => deviationOf(token) != 0;

rule watchedTokenHasDeviationSatisfy(env e, address token) {
    requireInvariant watchedTokenHasDeviation(token);
    bool watched0 = isWatched(token);
    setTokenMonitoringEnabled(e, token, true);
    satisfy !watched0 && isWatched(token) && deviationOf(token) != 0;
}

/// `setTokenConfig` stores both fields exactly as given, and `setTokenMonitoringEnabled` stores only the flag and keeps
/// the deviation. The config of any token `t` other than the named one stays (DeviationSentinel.sol:163, :181)
rule tokenConfigIsStoredAsAsked(
    env e, bool whole, address token, DeviationSentinel.DeviationConfig config, bool enabled, address t
) {
    uint8 deviation0 = deviationOf(t);
    bool watched0 = isWatched(t);
    if (whole) {
        setTokenConfig(e, token, config);
    } else {
        setTokenMonitoringEnabled(e, token, enabled);
    }
    assert deviationOf(t) == (t == token && whole ? config.deviation : deviation0);
    assert isWatched(t) == (t == token ? (whole ? config.enabled : enabled) : watched0);
}

/// A token gets a new deviation and is then switched off, while another one stays watched
rule tokenConfigIsStoredAsAskedSatisfy(
    env e, address token, DeviationSentinel.DeviationConfig config, address other
) {
    uint8 deviation0 = deviationOf(token);
    setTokenConfig(e, token, config);
    bool watched1 = isWatched(token);
    setTokenMonitoringEnabled(e, token, false);
    satisfy watched1 && !isWatched(token) && deviationOf(token) == config.deviation && config.deviation != deviation0
        && isWatched(other) && deviationOf(other) != 0;
}

/// No function but the two setters changes a token's config. View functions are filtered: they change nothing
rule onlyTheSettersChangeTokenConfigs(env e, method f, calldataarg args, address token) filtered { f -> !f.isView } {
    uint8 deviation0 = deviationOf(token);
    bool watched0 = isWatched(token);
    f(e, args);
    assert deviationOf(token) != deviation0 || isWatched(token) != watched0
        => f.selector == sig:setTokenConfig(address,DeviationSentinel.DeviationConfig).selector
            || f.selector == sig:setTokenMonitoringEnabled(address,bool).selector;
}

rule onlyTheSettersChangeTokenConfigsSatisfy(env e, address token, DeviationSentinel.DeviationConfig config) {
    uint8 deviation0 = deviationOf(token);
    bool watched0 = isWatched(token);
    setTokenConfig(e, token, config);
    satisfy deviationOf(token) != deviation0 && isWatched(token) != watched0;
}
