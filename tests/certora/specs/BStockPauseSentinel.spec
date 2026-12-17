import "../helpers/EBrakeOwner.spec";
import "../helpers/InitializeOnce.spec";
import "../helpers/SentinelBrakeSummary.spec";

/*
 * BStockPauseSentinel: who can trigger it, for which markets, and that the factor is zeroed exactly while the token is
 * paused or its compliance module rejects the market.
 *
 * EBrake calls are counted in SentinelBrakeSummary.spec. The token, its pause manager and its compliance module answer
 * any value, and the compliance check can revert for any token and account.
 */

methods {
    function EBRAKE() external returns (address) envfree;
    function trustedKeepers(address) external returns (bool) envfree;
    function isMarketMonitored(address) external returns (bool) envfree;

    function _.underlying() external => marketUnderlyingG[calledContract] expect address;
    function _.pauseManager() external => pauseManagerG[calledContract] expect address;
    function _.compliance() external => complianceG[calledContract] expect address;
    function _.isTokenPaused(address token) external => tokenPausedG[calledContract][token] expect bool;
    function _.checkIsCompliant(address token, address account) external
        => complianceCheck(calledContract, token, account) expect void;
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
persistent ghost mapping(address => address) pauseManagerG;
persistent ghost mapping(address => address) complianceG;
persistent ghost mapping(address => mapping(address => bool)) tokenPausedG;
/// Per compliance module, token and account
persistent ghost mapping(address => mapping(address => mapping(address => bool))) rejectedG;

function complianceCheck(address module, address token, address account) {
    if (rejectedG[module][token][account]) {
        revert();
    }
}

definition isHandler(method f) returns bool = f.selector == sig:handleBStockPause(address).selector;

/// The token's own pause manager reports a pause
definition isPaused(address token) returns bool = tokenPausedG[pauseManagerG[token]][token];
/// The token's own compliance module rejects the market
definition isRejected(address token, address market) returns bool = rejectedG[complianceG[token]][token][market];

/// Every setter reverts for a caller the ACM denies (BStockPauseSentinel.sol:118, :137). The handler is in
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

/// The handler reverts for anyone who is not a trusted keeper, whatever the ACM says (BStockPauseSentinel.sol:85)
rule onlyTrustedKeepersHandle(env e, address market) {
    bool trusted = trustedKeepers(e.msg.sender);
    handleBStockPause@withrevert(e, market);
    assert !trusted => lastReverted;
}

rule onlyTrustedKeepersHandleSatisfy(env e, address market) {
    mathint calls0 = brakeCallsG;
    handleBStockPause@withrevert(e, market);
    satisfy !lastReverted && !aclAllowedG[e.msg.sender] && brakeCallsG == calls0 + 1;
}

/// The handler goes through only for a monitored market whose token has a pause manager
/// (BStockPauseSentinel.sol:165, :168)
rule onlyMonitoredMarketsAreHandled(env e, address market) {
    bool monitored = isMarketMonitored(market);
    handleBStockPause@withrevert(e, market);
    assert !lastReverted => monitored && pauseManagerG[marketUnderlyingG[market]] != 0;
}

/// A market just added is handled
rule onlyMonitoredMarketsAreHandledSatisfy(env e1, env e2, address market) {
    bool monitored0 = isMarketMonitored(market);
    mathint calls0 = brakeCallsG;
    setMarketMonitored(e1, market, true);
    handleBStockPause@withrevert(e2, market);
    satisfy !lastReverted && !monitored0 && brakeCallsG == calls0 + 1;
}

/// No function but the handler calls EBrake (BStockPauseSentinel.sol:171)
rule onlyTheHandlerBrakes(env e, method f, calldataarg args) {
    mathint calls0 = brakeCallsG;
    f(e, args);
    assert brakeCallsG != calls0 => isHandler(f);
}

rule onlyTheHandlerBrakesSatisfy(env e, address market) {
    mathint calls0 = brakeCallsG;
    handleBStockPause(e, market);
    satisfy brakeCallsG == calls0 + 1;
}

/// The handler sets the market's factor to 0 exactly when the token is paused or the compliance check reverts for the
/// market, with one EBrake call; otherwise it calls nothing (BStockPauseSentinel.sol:169 to :171, :230)
rule factorIsZeroedExactlyOnBlock(env e, address market) {
    address token = marketUnderlyingG[market];
    address brake = EBRAKE();
    mathint calls0 = brakeCallsG;
    mathint cuts0 = factorCutsG[brake][market][0];
    handleBStockPause@withrevert(e, market);
    bool ran = !lastReverted;
    mathint expected = isPaused(token) || isRejected(token, market) ? 1 : 0;
    assert ran => factorCutsG[brake][market][0] - cuts0 == expected;
    assert ran => brakeCallsG - calls0 == expected;
}

/// The token is not paused, only the compliance check rejects the market
rule factorIsZeroedExactlyOnBlockSatisfy(env e, address market) {
    address token = marketUnderlyingG[market];
    mathint cuts0 = factorCutsG[EBRAKE()][market][0];
    handleBStockPause@withrevert(e, market);
    satisfy !lastReverted && !isPaused(token) && isRejected(token, market)
        && factorCutsG[EBRAKE()][market][0] == cuts0 + 1;
}

definition listLength() returns uint256 = currentContract.monitoredMarkets._inner._values.length;
definition listAt(uint256 i) returns bytes32 = currentContract.monitoredMarkets._inner._values[i];
definition indexOf(bytes32 entry) returns uint256 = currentContract.monitoredMarkets._inner._indexes[entry];

/// A removal moves the last entry of the list into the freed slot, so it relies on that entry's index
function assumeLastEntryIsIndexed() {
    if (listLength() != 0) {
        requireInvariant listedEntryIsIndexed(assert_uint256(listLength() - 1));
    }
}

/// Every entry of the monitored list is indexed at its own slot, so no market is listed twice and every listed market
/// is monitored (EnumerableSetUpgradeable.sol:67, :70, :100, :102)
invariant listedEntryIsIndexed(uint256 i)
    i < listLength() => indexOf(listAt(i)) == i + 1
{
    preserved setMarketMonitored(address market, bool monitored) with (env e) {
        assumeLastEntryIsIndexed();
    }
}

/// The first of three markets is removed and the last one takes its slot
rule listedEntryIsIndexedSatisfy(env e, address market) {
    requireInvariant listedEntryIsIndexed(0);
    assumeLastEntryIsIndexed();
    uint256 length0 = listLength();
    bytes32 first0 = listAt(0);
    bytes32 last0 = listAt(2);
    setMarketMonitored(e, market, false);
    satisfy length0 == 3 && listLength() == 2 && first0 != last0 && listAt(0) == last0 && indexOf(last0) == 1;
}

/// `setMarketMonitored` stores exactly the flag it is given for the market it names and leaves every other market
/// alone (BStockPauseSentinel.sol:141 to :145)
rule marketIsStoredAsAsked(env e, address market, bool monitored, address other) {
    assumeLastEntryIsIndexed();
    bool other0 = isMarketMonitored(other);
    setMarketMonitored(e, market, monitored);
    assert isMarketMonitored(market) == monitored;
    assert other != market => isMarketMonitored(other) == other0;
}

/// One monitored market is removed and another one stays
rule marketIsStoredAsAskedSatisfy(env e, address market, bool monitored, address other) {
    assumeLastEntryIsIndexed();
    bool market0 = isMarketMonitored(market);
    setMarketMonitored(e, market, monitored);
    satisfy market0 && !isMarketMonitored(market) && isMarketMonitored(other);
}

/// No function but `setMarketMonitored` changes which markets are monitored
rule onlyTheSetterChangesMarkets(env e, method f, calldataarg args, address market) filtered { f -> !f.isView } {
    bool monitored0 = isMarketMonitored(market);
    f(e, args);
    assert isMarketMonitored(market) != monitored0
        => f.selector == sig:setMarketMonitored(address,bool).selector;
}

rule onlyTheSetterChangesMarketsSatisfy(env e, address market) {
    bool monitored0 = isMarketMonitored(market);
    setMarketMonitored(e, market, true);
    satisfy !monitored0 && isMarketMonitored(market);
}
