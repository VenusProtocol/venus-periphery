import "../helpers/PendlePTVaultAdapterSummary.spec";

/*
 * Pendle adapter: `initialize` runs once, the market registry, who can change it, who can pause and who can sweep.
 *
 * The registry is the `markets` mapping plus `marketList`. `listIndexG` remembers where each market was written in
 * the list. Everything the adapter calls is modelled in PendlePTVaultAdapterSummary.spec. The conf's
 * `optimistic_fallback` is about plain BNB sends to unknown addresses only.
 */

methods {
    function paused() external returns (bool) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;
    function getMarketCount() external returns (uint256) envfree;
}

/// Last position of `marketList` each market was written to
ghost mapping(address => uint256) listIndexG;

hook Sstore currentContract.marketList[INDEX uint256 i] address market {
    listIndexG[market] = i;
}

definition ptOf(address market) returns address = currentContract.markets[market].pt;

/// Gated by the ACM
definition isAcmGated(method f) returns bool =
    f.selector == sig:addMarket(address,address).selector
    || f.selector == sig:pause().selector
    || f.selector == sig:unpause().selector;

/// Gated by the owner or the pending owner
definition isOwnerCall(method f) returns bool =
    f.selector == sig:sweepTokens(address,address,uint256).selector
    || f.selector == sig:sweepNative(address,uint256).selector
    || f.selector == sig:setAccessControlManager(address).selector
    || f.selector == sig:transferOwnership(address).selector
    || f.selector == sig:renounceOwnership().selector
    || f.selector == sig:acceptOwnership().selector;

// ---------------------------------------------------------------- initialize

/// After one `initialize`, another one reverts whoever calls it (PendlePTVaultAdapter.sol:119)
rule initializeRunsOnce(env e1, env e2, address acm1, address acm2) {
    initialize(e1, acm1);
    // Every later transaction finds the proxy's code in place (the proxy initializes itself in its constructor)
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, acm2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e, address acm) {
    uint8 version = currentContract._initialized;
    initialize(e, acm);
    satisfy version == 0 && currentContract._initialized != 0;
}

// ---------------------------------------------------------------- registry

/// A registered market holds the tokens and expiry its Pendle market reports, and a vToken whose underlying is that PT
/// (PendlePTVaultAdapter.sol:314 to :328)
invariant configMatchesPendle(address market)
    ptOf(market) != 0 => (
        ptOf(market) == pendlePtG[market]
        && currentContract.markets[market].sy == pendleSyG[market]
        && currentContract.markets[market].yt == pendleYtG[market]
        && currentContract.markets[market].maturity == pendleExpiryG[market]
        && currentContract.markets[market].vToken != 0
        && coreUnderlyingG[currentContract.markets[market].vToken] == ptOf(market)
    );

/// Every entry of `marketList` is a registered market, at the one position recorded for it, so no market is listed
/// twice (PendlePTVaultAdapter.sol:307, :330)
invariant listedMarketIsRegisteredOnce(uint256 i)
    i < currentContract.marketList.length => (
        ptOf(currentContract.marketList[i]) != 0
        && listIndexG[currentContract.marketList[i]] == i
    );

/// Every registered market is in `marketList` (PendlePTVaultAdapter.sol:330)
invariant registeredMarketIsListed(address market)
    ptOf(market) != 0 => (
        listIndexG[market] < currentContract.marketList.length
        && currentContract.marketList[listIndexG[market]] == market
    );

/// The three invariants hold together on a list of two different markets
rule registryInvariantsSatisfy(env e, address market, address vToken) {
    requireInvariant configMatchesPendle(market);
    requireInvariant listedMarketIsRegisteredOnce(0);
    requireInvariant listedMarketIsRegisteredOnce(1);
    requireInvariant registeredMarketIsListed(market);
    addMarket(e, market, vToken);
    satisfy getMarketCount() == 2 && currentContract.marketList[1] == market && ptOf(market) == pendlePtG[market]
        && currentContract.marketList[0] != market && ptOf(currentContract.marketList[0]) != 0;
}

/// `addMarket` goes through only for an unregistered market that has not matured and a nonzero listed vToken with the
/// market's PT as underlying (PendlePTVaultAdapter.sol:305 to :320)
rule addMarketNeedsValidMarket(env e, address market, address vToken) {
    address pt0 = ptOf(market);
    addMarket@withrevert(e, market, vToken);
    assert !lastReverted => market != 0 && vToken != 0 && pt0 == 0;
    assert !lastReverted => coreListedG[vToken] && coreUnderlyingG[vToken] == pendlePtG[market];
    assert !lastReverted => e.block.timestamp < pendleExpiryG[market];
}

/// The last second before maturity is still accepted
rule addMarketNeedsValidMarketSatisfy(env e, address market, address vToken) {
    addMarket@withrevert(e, market, vToken);
    satisfy !lastReverted && e.block.timestamp + 1 == to_mathint(pendleExpiryG[market]);
}

/// `addMarket` stores the named vToken and appends the market to the list (PendlePTVaultAdapter.sol:322 to :330)
rule addMarketRegisters(env e, address market, address vToken) {
    uint256 count0 = getMarketCount();
    addMarket(e, market, vToken);
    assert ptOf(market) == pendlePtG[market];
    assert currentContract.markets[market].vToken == vToken;
    assert getMarketCount() == count0 + 1;
    assert currentContract.marketList[count0] == market;
}

rule addMarketRegistersSatisfy(env e, address market, address vToken) {
    uint256 count0 = getMarketCount();
    addMarket(e, market, vToken);
    satisfy count0 != 0 && currentContract.markets[market].vToken == vToken;
}

/// No call changes the configuration of a registered market (PendlePTVaultAdapter.sol:307)
rule registeredConfigNeverChanges(env e, method f, calldataarg args, address market) filtered { f -> !f.isView } {
    address pt0 = ptOf(market);
    address sy0 = currentContract.markets[market].sy;
    address yt0 = currentContract.markets[market].yt;
    address vToken0 = currentContract.markets[market].vToken;
    uint256 maturity0 = currentContract.markets[market].maturity;
    // Scenario under test: the market is registered
    require pt0 != 0;
    f(e, args);
    assert ptOf(market) == pt0;
    assert currentContract.markets[market].sy == sy0 && currentContract.markets[market].yt == yt0;
    assert currentContract.markets[market].vToken == vToken0 && currentContract.markets[market].maturity == maturity0;
}

/// Another market is added while this one is registered
rule registeredConfigNeverChangesSatisfy(env e, address market, address other, address vToken) {
    address pt0 = ptOf(market);
    addMarket(e, other, vToken);
    satisfy pt0 != 0 && other != market && ptOf(market) == pt0;
}

/// Only `addMarket` registers a market
rule onlyAddMarketRegisters(env e, method f, calldataarg args, address market) filtered { f -> !f.isView } {
    address pt0 = ptOf(market);
    f(e, args);
    assert pt0 == 0 && ptOf(market) != 0 => f.selector == sig:addMarket(address,address).selector;
}

rule onlyAddMarketRegistersSatisfy(env e, calldataarg args, address market) {
    address pt0 = ptOf(market);
    addMarket(e, args);
    satisfy pt0 == 0 && ptOf(market) != 0;
}

// ---------------------------------------------------------------- roles

/// `addMarket`, `pause` and `unpause` revert for a caller the ACM denies (PendlePTVaultAdapter.sol:304, :337, :343)
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered { f -> isAcmGated(f) } {
    // Scenario under test: the ACM denies the caller
    require !aclAllowedG[e.msg.sender];
    f@withrevert(e, args);
    assert lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered { f -> isAcmGated(f) } {
    f@withrevert(e, args);
    satisfy !lastReverted && aclAllowedG[e.msg.sender] && e.msg.sender != owner();
}

/// Both sweeps and the ownership calls reject every caller but the owner; only the pending owner can accept ownership
/// (PendlePTVaultAdapter.sol:348, :356)
rule ownerCallsRejectOtherCallers(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    address allowed = f.selector == sig:acceptOwnership().selector ? pendingOwner() : owner();
    f@withrevert(e, args);
    assert e.msg.sender != allowed => lastReverted;
}

rule ownerCallsRejectOtherCallersSatisfy(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    f@withrevert(e, args);
    satisfy !lastReverted && !aclAllowedG[e.msg.sender];
}

/// The adapter becomes paused only through `pause` and unpaused only through `unpause`, or through `initialize`, which
/// runs once and starts it unpaused (PendlePTVaultAdapter.sol:336 to :345)
rule onlyPauseCallsChangePause(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    bool paused0 = paused();
    f(e, args);
    assert !paused0 && paused() => f.selector == sig:pause().selector;
    assert paused0 && !paused()
        => f.selector == sig:unpause().selector || f.selector == sig:initialize(address).selector;
}

/// Paused and unpaused again
rule onlyPauseCallsChangePauseSatisfy(env e) {
    bool paused0 = paused();
    pause(e);
    bool paused1 = paused();
    unpause(e);
    satisfy !paused0 && paused1 && !paused();
}
