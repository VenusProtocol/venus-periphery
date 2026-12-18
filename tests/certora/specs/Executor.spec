import "../helpers/EBrakeOwner.spec";
import "../helpers/InitializeOnce.spec";
import "../helpers/EBrakeSummary.spec";

using EBrake as eBrake;

/*
 * Executor: who can call it, for which markets, the limits of a cap adjust, and when and how a halt fires.
 *
 * The real EBrake is linked, so the limits it enforces are part of every rule; the comptroller behind both is the model
 * in EBrakeSummary.spec. A handler gets through EBrake only when the ACM allows the Executor there, as deployed.
 * The accrual reads of a vToken answer any value or revert. The rules hold for both comptroller types. Pool loops
 * cover pools 0 to 2, the loop bound.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function IS_CORE_POOL() external returns (bool) envfree;
    function EBrake.COMPTROLLER() external returns (address) envfree;
    function EBrake.IS_REMOTE_CHAIN() external returns (bool) envfree;

    function _.exchangeRateCurrent() external => accruedRate(calledContract) expect uint256;
    function _.totalSupply() external => marketSupplyG[calledContract] expect uint256;
    function _.totalBorrowsCurrent() external => accruedBorrows(calledContract) expect uint256;
}

use rule accessManagerChangesOnlyByOwner;
use rule accessManagerChangesOnlyByOwnerSatisfy;
use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;

persistent ghost mapping(address => bool) accrualRevertsG;
persistent ghost mapping(address => uint256) marketRateG;
persistent ghost mapping(address => uint256) marketSupplyG;
persistent ghost mapping(address => uint256) marketBorrowsG;

function accruedRate(address market) returns uint256 {
    if (accrualRevertsG[market]) {
        revert();
    }
    return marketRateG[market];
}

function accruedBorrows(address market) returns uint256 {
    if (accrualRevertsG[market]) {
        revert();
    }
    return marketBorrowsG[market];
}

definition isConfigured(address market) returns bool = currentContract._isConfigured[market];
definition isEnabled(address market) returns bool = currentContract.marketConfigs[market].enabled;

/// Action numbers of the comptroller
definition MINT() returns mathint = 0;
definition BORROW() returns mathint = 2;

function assumeDeployed(address market) {
    // Both contracts are deployed for the same comptroller (Executor and EBrake constructor arguments)
    require eBrake.COMPTROLLER() == COMPTROLLER() && eBrake.IS_REMOTE_CHAIN() == !IS_CORE_POOL();
    // A configured market was listed by COMPTROLLER, which lists only vTokens that point back to it
    require marketComptrollerG[market] == COMPTROLLER();
}

/// Pools the comptroller has: pool 0 only for an isolated one
definition poolExists(uint96 poolId) returns bool =
    IS_CORE_POOL() ? poolId <= lastPoolG[COMPTROLLER()] : poolId == 0;

// ---------------------------------------------------------------- access and configuration

/// Every function that changes state reverts for a caller the ACM denies (Executor.sol:81, :93, :125, :153, :181). The
/// owner's calls are in `accessManagerChangesOnlyByOwner`; `initialize` runs once, in the proxy's deployment
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f)
} {
    // Scenario under test: the ACM denies the caller
    require !aclAllowedG[e.msg.sender];
    f@withrevert(e, args);
    assert lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isOwnerCall(f) && !isInitialize(f)
} {
    f@withrevert(e, args);
    satisfy !lastReverted && aclAllowedG[e.msg.sender];
}

/// Runs one of the four handlers and returns whether it went through
function handlerRuns(env e, mathint which, address market, IExecutor.CapType capType, uint256 value) returns bool {
    if (which == 0) {
        handleLTVAdjust@withrevert(e, market, value);
        return !lastReverted;
    }
    if (which == 1) {
        handleCapAdjust@withrevert(e, market, capType, value);
        return !lastReverted;
    }
    if (which == 2) {
        handleSupplyCapExceeding@withrevert(e, market);
        return !lastReverted;
    }
    handleBorrowCapExceeding@withrevert(e, market);
    return !lastReverted;
}

definition isHandler(method f) returns bool =
    f.selector == sig:handleLTVAdjust(address,uint256).selector
    || f.selector == sig:handleCapAdjust(address,IExecutor.CapType,uint256).selector
    || f.selector == sig:handleSupplyCapExceeding(address).selector
    || f.selector == sig:handleBorrowCapExceeding(address).selector;

/// While a handler runs, all four handlers revert, so nothing a handler calls can enter one again
/// (Executor.sol:80, :92, :124, :152)
rule noReentry(env e, method f, calldataarg args) filtered { f -> isHandler(f) } {
    // Scenario under test: a handler is running (2 is the guard's entered value)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

/// With the lock open the handler runs, and leaves it open
rule noReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isHandler(f) } {
    uint256 status0 = currentContract._status;
    f(e, args);
    satisfy status0 == 1 && currentContract._status == 1;
}

/// Every handler reverts for a market that was never configured or is disabled (Executor.sol:207, :209)
rule handlersNeedConfiguredEnabledMarket(
    env e, mathint which, address market, IExecutor.CapType capType, uint256 value
) {
    bool configured = isConfigured(market);
    bool enabled = isEnabled(market);
    bool ran = handlerRuns(e, which, market, capType, value);
    assert ran => configured && enabled;
}

rule handlersNeedConfiguredEnabledMarketSatisfy(
    env e, mathint which, address market, IExecutor.CapType capType, uint256 value
) {
    assumeDeployed(market);
    bool ran = handlerRuns(e, which, market, capType, value);
    satisfy ran && which == 0 && value != 0 && factorG[COMPTROLLER()][0][market] == value;
}

/// A market becomes configured only while COMPTROLLER lists it, in the Core pool or in the isolated pool
/// (Executor.sol:185, :188). View functions are filtered: they change nothing
rule onlyListedMarketsGetConfigured(env e, method f, calldataarg args, address market) filtered { f -> !f.isView } {
    bool configured0 = isConfigured(market);
    f(e, args);
    assert !configured0 && isConfigured(market) => listedG[COMPTROLLER()][0][market];
}

rule onlyListedMarketsGetConfiguredSatisfy(env e, address market, IExecutor.MarketConfig config) {
    bool configured0 = isConfigured(market);
    setMarketConfig(e, market, config);
    satisfy !configured0 && isConfigured(market) && isEnabled(market) && listedG[COMPTROLLER()][0][market];
}

/// `setMarketConfig` stores exactly the config it is given and marks the market configured. Every other market keeps
/// its config and its flag (Executor.sol:192, :193)
rule setMarketConfigStoresGivenConfig(env e, address market, IExecutor.MarketConfig config, address other) {
    bool configured0 = isConfigured(other);
    bool enabled0 = isEnabled(other);
    uint256 minBorrow0 = currentContract.marketConfigs[other].minBorrowCap;
    uint256 minSupply0 = currentContract.marketConfigs[other].minSupplyCap;
    setMarketConfig(e, market, config);
    assert isConfigured(market);
    assert isEnabled(market) == config.enabled;
    assert currentContract.marketConfigs[market].minBorrowCap == config.minBorrowCap;
    assert currentContract.marketConfigs[market].minSupplyCap == config.minSupplyCap;
    assert other != market => isConfigured(other) == configured0 && isEnabled(other) == enabled0;
    assert other != market => currentContract.marketConfigs[other].minBorrowCap == minBorrow0
        && currentContract.marketConfigs[other].minSupplyCap == minSupply0;
}

/// An enabled market is disabled and gets new minimums, next to another enabled market. It stays configured
rule setMarketConfigStoresGivenConfigSatisfy(
    env e, address market, IExecutor.MarketConfig config, address other
) {
    bool enabled0 = isConfigured(market) && isEnabled(market);
    uint256 minBorrow0 = currentContract.marketConfigs[market].minBorrowCap;
    uint256 minSupply0 = currentContract.marketConfigs[market].minSupplyCap;
    setMarketConfig(e, market, config);
    satisfy enabled0 && isConfigured(market) && !isEnabled(market)
        && currentContract.marketConfigs[market].minBorrowCap > minBorrow0
        && currentContract.marketConfigs[market].minSupplyCap > minSupply0
        && other != market && isConfigured(other) && isEnabled(other);
}

/// Only `setMarketConfig` changes a market's config or its configured flag: every other function leaves both as they
/// were, for every market. View functions are filtered: they change nothing
rule onlySetMarketConfigChangesConfig(env e, method f, calldataarg args, address market) filtered {
    f -> !f.isView && f.selector != sig:setMarketConfig(address,IExecutor.MarketConfig).selector
} {
    bool configured0 = isConfigured(market);
    bool enabled0 = isEnabled(market);
    uint256 minBorrow0 = currentContract.marketConfigs[market].minBorrowCap;
    uint256 minSupply0 = currentContract.marketConfigs[market].minSupplyCap;
    f(e, args);
    assert isConfigured(market) == configured0 && isEnabled(market) == enabled0;
    assert currentContract.marketConfigs[market].minBorrowCap == minBorrow0;
    assert currentContract.marketConfigs[market].minSupplyCap == minSupply0;
}

/// A cap adjust lowers the cap of a configured market and its minimums stay
rule onlySetMarketConfigChangesConfigSatisfy(env e, address market, uint256 newCap) {
    assumeDeployed(market);
    uint256 borrow0 = borrowCapG[COMPTROLLER()][market];
    uint256 minBorrow0 = currentContract.marketConfigs[market].minBorrowCap;
    uint256 minSupply0 = currentContract.marketConfigs[market].minSupplyCap;
    handleCapAdjust(e, market, IExecutor.CapType.BORROW, newCap);
    satisfy newCap < borrow0 && borrowCapG[COMPTROLLER()][market] == newCap
        && minBorrow0 != 0 && currentContract.marketConfigs[market].minBorrowCap == minBorrow0
        && minSupply0 != 0 && currentContract.marketConfigs[market].minSupplyCap == minSupply0;
}

// ---------------------------------------------------------------- adjustments

/// A factor adjust leaves every listed pool of the market at the smaller of the old and the asked factor
/// (Executor.sol:87)
rule factorAdjustOnlyLowers(env e, address market, uint256 newFactor, uint96 poolId) {
    assumeDeployed(market);
    // Scope: pools the comptroller has
    require poolExists(poolId);
    address c = COMPTROLLER();
    uint256 factor0 = factorG[c][poolId][market];
    handleLTVAdjust(e, market, newFactor);
    assert listedG[c][poolId][market]
        => factorG[c][poolId][market] == (factor0 < newFactor ? factor0 : newFactor);
}

rule factorAdjustOnlyLowersSatisfy(env e, address market, uint256 newFactor) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    uint256 factor0 = factorG[c][1][market];
    handleLTVAdjust(e, market, newFactor);
    satisfy newFactor != 0 && factor0 > newFactor && factorG[c][1][market] == newFactor;
}

/// A borrow cap adjust ends at the asked cap, between the configured minimum and the cap before. The supply cap stays
/// (Executor.sol:105, :110)
rule borrowCapAdjustStaysInBounds(env e, address market, uint256 newCap) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    uint256 borrow0 = borrowCapG[c][market];
    uint256 supply0 = supplyCapG[c][market];
    handleCapAdjust(e, market, IExecutor.CapType.BORROW, newCap);
    uint256 borrow1 = borrowCapG[c][market];
    assert borrow1 == newCap && borrow1 <= borrow0;
    assert borrow1 >= currentContract.marketConfigs[market].minBorrowCap;
    assert supplyCapG[c][market] == supply0;
}

/// The cap is lowered exactly to the minimum
rule borrowCapAdjustStaysInBoundsSatisfy(env e, address market, uint256 newCap) {
    assumeDeployed(market);
    uint256 borrow0 = borrowCapG[COMPTROLLER()][market];
    handleCapAdjust(e, market, IExecutor.CapType.BORROW, newCap);
    satisfy newCap != 0 && newCap < borrow0 && newCap == currentContract.marketConfigs[market].minBorrowCap
        && borrowCapG[COMPTROLLER()][market] == newCap;
}

/// A supply cap adjust ends at the asked cap, between the configured minimum and the cap before. The borrow cap stays
/// (Executor.sol:113, :118)
rule supplyCapAdjustStaysInBounds(env e, address market, uint256 newCap) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    uint256 borrow0 = borrowCapG[c][market];
    uint256 supply0 = supplyCapG[c][market];
    handleCapAdjust(e, market, IExecutor.CapType.SUPPLY, newCap);
    uint256 supply1 = supplyCapG[c][market];
    assert supply1 == newCap && supply1 <= supply0;
    assert supply1 >= currentContract.marketConfigs[market].minSupplyCap;
    assert borrowCapG[c][market] == borrow0;
}

/// The cap is lowered exactly to the minimum
rule supplyCapAdjustStaysInBoundsSatisfy(env e, address market, uint256 newCap) {
    assumeDeployed(market);
    uint256 supply0 = supplyCapG[COMPTROLLER()][market];
    handleCapAdjust(e, market, IExecutor.CapType.SUPPLY, newCap);
    satisfy newCap != 0 && newCap < supply0 && newCap == currentContract.marketConfigs[market].minSupplyCap
        && supplyCapG[COMPTROLLER()][market] == newCap;
}

// ---------------------------------------------------------------- halts

/// A supply halt goes through only when the supply is at or past the cap, the cap is 0, or the accrual read reverts
/// (Executor.sol:136 to :144)
rule supplyHaltNeedsBreach(env e, address market) {
    uint256 cap = supplyCapG[COMPTROLLER()][market];
    mathint supplied = marketSupplyG[market] * marketRateG[market] / 10^18;
    handleSupplyCapExceeding@withrevert(e, market);
    assert !lastReverted => cap == 0 || accrualRevertsG[market] || supplied >= to_mathint(cap);
}

/// The supply sits exactly at the cap
rule supplyHaltNeedsBreachSatisfy(env e, address market) {
    assumeDeployed(market);
    uint256 cap = supplyCapG[COMPTROLLER()][market];
    handleSupplyCapExceeding@withrevert(e, market);
    satisfy !lastReverted && cap != 0 && !accrualRevertsG[market] && marketRateG[market] == 10^18
        && marketSupplyG[market] == cap;
}

/// A borrow halt goes through only when the borrows are at or past the cap, the cap is 0, or the accrual read reverts
/// (Executor.sol:161 to :168)
rule borrowHaltNeedsBreach(env e, address market) {
    uint256 cap = borrowCapG[COMPTROLLER()][market];
    handleBorrowCapExceeding@withrevert(e, market);
    assert !lastReverted => cap == 0 || accrualRevertsG[market] || marketBorrowsG[market] >= cap;
}

rule borrowHaltNeedsBreachSatisfy(env e, address market) {
    assumeDeployed(market);
    uint256 cap = borrowCapG[COMPTROLLER()][market];
    handleBorrowCapExceeding@withrevert(e, market);
    satisfy !lastReverted && cap != 0 && !accrualRevertsG[market] && marketBorrowsG[market] == cap;
}

/// A supply halt pauses MINT and zeroes the factor in every listed pool, and pauses no other action
/// (Executor.sol:146, :147)
rule supplyHaltPausesMintAndZeroesFactor(env e, address market, uint96 poolId, mathint other) {
    assumeDeployed(market);
    // Scope: pools the comptroller has
    require poolExists(poolId);
    address c = COMPTROLLER();
    bool other0 = actionPausedG[c][market][other];
    handleSupplyCapExceeding@withrevert(e, market);
    bool ran = !lastReverted;
    assert ran => actionPausedG[c][market][MINT()];
    assert ran && listedG[c][poolId][market] => factorG[c][poolId][market] == 0;
    assert other != MINT() => actionPausedG[c][market][other] == other0;
}

/// The accrual read reverts and the halt still applies
rule supplyHaltPausesMintAndZeroesFactorSatisfy(env e, address market) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    bool mint0 = actionPausedG[c][market][0];
    uint256 factor0 = factorG[c][0][market];
    uint256 cap = supplyCapG[c][market];
    handleSupplyCapExceeding@withrevert(e, market);
    satisfy !lastReverted && cap != 0 && accrualRevertsG[market] && !mint0 && factor0 != 0
        && actionPausedG[c][market][0] && factorG[c][0][market] == 0;
}

/// A borrow halt pauses BORROW and no other action, and changes no factor (Executor.sol:170)
rule borrowHaltPausesOnlyBorrow(env e, address market, uint96 poolId, mathint other) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    bool other0 = actionPausedG[c][market][other];
    uint256 factor0 = factorG[c][poolId][market];
    handleBorrowCapExceeding@withrevert(e, market);
    bool ran = !lastReverted;
    assert ran => actionPausedG[c][market][BORROW()];
    assert other != BORROW() => actionPausedG[c][market][other] == other0;
    assert factorG[c][poolId][market] == factor0;
}

/// The accrual read reverts and the halt still applies
rule borrowHaltPausesOnlyBorrowSatisfy(env e, address market) {
    assumeDeployed(market);
    address c = COMPTROLLER();
    bool borrow0 = actionPausedG[c][market][2];
    uint256 cap = borrowCapG[c][market];
    handleBorrowCapExceeding@withrevert(e, market);
    satisfy !lastReverted && cap != 0 && accrualRevertsG[market] && !borrow0 && actionPausedG[c][market][2];
}
