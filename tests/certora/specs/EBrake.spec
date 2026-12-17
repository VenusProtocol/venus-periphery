import "../helpers/EBrakeOwner.spec";
import "../helpers/InitializeOnce.spec";
import "../helpers/EBrakeSummary.spec";

/*
 * EBrake: no call loosens a comptroller or a Hub, every tightening call needs the ACM, and the recorded factors and
 * caps are the ones in force before the first lowering since the last reset.
 *
 * Comptrollers, vTokens and Hubs are the models in EBrakeSummary.spec, which write whatever EBrake asks for. The rules
 * hold for both values of IS_REMOTE_CHAIN. Pool loops cover pools 0 to 2 and batches up to 3 markets and 3 actions,
 * the loop bound.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function IS_REMOTE_CHAIN() external returns (bool) envfree;
}

use rule accessManagerChangesOnlyByOwner;
use rule accessManagerChangesOnlyByOwnerSatisfy;
use rule initializeRunsOnce;
use rule initializeRunsOnceSatisfy;

definition isFactorReset(method f) returns bool =
    f.selector == sig:resetCFSnapshot(address).selector
    || f.selector == sig:resetCFSnapshot(address,uint96).selector;

/// The comptroller a market belongs to, and the one EBrake takes for the Core Diamond
definition ownComptroller(address market) returns address = marketComptrollerG[market];
definition isIsolated(address market) returns bool = IS_REMOTE_CHAIN() || ownComptroller(market) != COMPTROLLER();

definition savedFactor(address market, uint96 poolId) returns uint256 =
    currentContract.marketStates[market].poolCFs[poolId];
definition savedThreshold(address market, uint96 poolId) returns uint256 =
    currentContract.marketStates[market].poolLTs[poolId];

function assumeListedByOwnComptroller(address market, uint96 poolId) {
    // A comptroller lists only vTokens that point back to it
    require listedG[COMPTROLLER()][poolId][market] => ownComptroller(market) == COMPTROLLER();
}

// ---------------------------------------------------------------- access

/// Every function that changes state reverts for a caller the ACM denies (EBrake.sol:83 to :359). The owner's calls are
/// in `accessManagerChangesOnlyByOwner`; `initialize` runs once, in the proxy's deployment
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

// ---------------------------------------------------------------- no call loosens anything

/// No call raises a borrow or supply cap on any comptroller (EBrake.sol:254, :288). View functions are filtered here
/// and below: they change nothing
rule capsNeverRise(env e, method f, calldataarg args, address comptroller, address market) filtered {
    f -> !f.isView
} {
    uint256 borrow0 = borrowCapG[comptroller][market];
    uint256 supply0 = supplyCapG[comptroller][market];
    f(e, args);
    assert borrowCapG[comptroller][market] <= borrow0;
    assert supplyCapG[comptroller][market] <= supply0;
}

/// Two markets in one batch, only the second is lowered
rule capsNeverRiseSatisfy(env e, address[] markets, uint256[] caps) {
    address c = ownComptroller(markets[0]);
    uint256 first0 = borrowCapG[c][markets[0]];
    uint256 second0 = borrowCapG[c][markets[1]];
    setMarketBorrowCaps(e, markets, caps);
    satisfy markets.length == 2 && markets[0] != markets[1] && caps[1] != 0
        && borrowCapG[c][markets[0]] == first0 && borrowCapG[c][markets[1]] < second0;
}

/// No call raises a collateral factor in any pool (EBrake.sol:201, :218, :233)
rule factorsNeverRise(env e, method f, calldataarg args, address comptroller, uint96 poolId, address market) filtered {
    f -> !f.isView
} {
    uint256 factor0 = factorG[comptroller][poolId][market];
    f(e, args);
    assert factorG[comptroller][poolId][market] <= factor0;
}

/// One call leaves a pool that is already lower alone, and lowers the next one
rule factorsNeverRiseSatisfy(env e, address market, uint256 newFactor) {
    address c = COMPTROLLER();
    uint256 first0 = factorG[c][0][market];
    uint256 second0 = factorG[c][1][market];
    decreaseCF(e, market, newFactor);
    satisfy first0 != 0 && first0 < newFactor && factorG[c][0][market] == first0
        && second0 > newFactor && factorG[c][1][market] == newFactor;
}

/// No call changes a liquidation threshold (EBrake.sol:206, :220, :237)
rule thresholdsNeverChange(env e, method f, calldataarg args, address comptroller, uint96 poolId, address market)
filtered {
    f -> !f.isView
} {
    uint256 threshold0 = thresholdG[comptroller][poolId][market];
    f(e, args);
    assert thresholdG[comptroller][poolId][market] == threshold0;
}

/// A factor drops to zero on a comptroller other than COMPTROLLER, the threshold stays
rule thresholdsNeverChangeSatisfy(env e, address market) {
    address c = ownComptroller(market);
    uint256 factor0 = factorG[c][0][market];
    decreaseCF(e, market, 0);
    satisfy c != COMPTROLLER() && factor0 != 0 && factorG[c][0][market] == 0 && thresholdG[c][0][market] > factor0;
}

/// No call clears the pause of any action on any market (EBrake.sol:90, :407)
rule actionPausesNeverClear(env e, method f, calldataarg args, address comptroller, address market, mathint action)
filtered {
    f -> !f.isView
} {
    bool paused0 = actionPausedG[comptroller][market][action];
    f(e, args);
    assert paused0 => actionPausedG[comptroller][market][action];
}

/// Pausing an action that is already paused keeps it
rule actionPausesNeverClearSatisfy(env e, address market) {
    address c = ownComptroller(market);
    bool mint0 = actionPausedG[c][market][0];
    bool borrow0 = actionPausedG[c][market][2];
    pauseBorrow(e, market);
    satisfy mint0 && borrow0 && actionPausedG[c][market][0] && actionPausedG[c][market][2];
}

/// Only MINT (0), REDEEM (1), BORROW (2) and TRANSFER (6) can get paused (EBrake.sol:441)
rule onlyFourActionsCanBePaused(env e, method f, calldataarg args, address comptroller, address market, mathint action)
filtered {
    f -> !f.isView
} {
    bool paused0 = actionPausedG[comptroller][market][action];
    f(e, args);
    assert actionPausedG[comptroller][market][action] != paused0
        => action == 0 || action == 1 || action == 2 || action == 6;
}

/// One batch pauses two actions on two markets
rule onlyFourActionsCanBePausedSatisfy(env e, address[] markets, IComptroller.Action[] actions) {
    address c = ownComptroller(markets[0]);
    bool transfer0 = actionPausedG[c][markets[1]][6];
    bool redeem0 = actionPausedG[c][markets[0]][1];
    pauseActions(e, markets, actions);
    satisfy markets.length == 2 && actions.length == 2 && markets[0] != markets[1] && !transfer0 && !redeem0
        && actionPausedG[c][markets[1]][6] && actionPausedG[c][markets[0]][1];
}

/// No call unpauses flash loans or adds an account to the flash loan whitelist (EBrake.sol:131, :154)
rule flashLoansNeverLoosen(env e, method f, calldataarg args, address comptroller, address account) filtered {
    f -> !f.isView
} {
    bool paused0 = flashPausedG[comptroller];
    bool allowed0 = flashAllowedG[comptroller][account];
    f(e, args);
    assert paused0 => flashPausedG[comptroller];
    assert flashAllowedG[comptroller][account] => allowed0;
}

rule flashLoansNeverLoosenSatisfy(env e1, env e2, address account) {
    address c = COMPTROLLER();
    bool paused0 = flashPausedG[c];
    bool allowed0 = flashAllowedG[c][account];
    pauseFlashLoan(e1);
    revokeFlashLoanAccess(e2, account);
    satisfy !paused0 && allowed0 && flashPausedG[c] && !flashAllowedG[c][account];
}

/// No call allows borrowing of a market in a pool (EBrake.sol:139)
rule poolBorrowNeverEnabled(env e, method f, calldataarg args, address comptroller, uint96 poolId, address market)
filtered {
    f -> !f.isView
} {
    bool allowed0 = poolBorrowG[comptroller][poolId][market];
    f(e, args);
    assert poolBorrowG[comptroller][poolId][market] => allowed0;
}

rule poolBorrowNeverEnabledSatisfy(env e, uint96 poolId, address market) {
    bool allowed0 = poolBorrowG[COMPTROLLER()][poolId][market];
    disablePoolBorrow(e, poolId, market);
    satisfy allowed0 && !poolBorrowG[COMPTROLLER()][poolId][market];
}

/// No call clears the pause of a Hub, a yield group or a resource (EBrake.sol:165, :177, :189)
rule hubPausesNeverClear(env e, method f, calldataarg args, address hub, address group, address resource) filtered {
    f -> !f.isView
} {
    bool hub0 = hubPausedG[hub];
    bool group0 = groupPausedG[hub][group];
    bool resource0 = resourcePausedG[group][resource];
    f(e, args);
    assert hub0 => hubPausedG[hub];
    assert group0 => groupPausedG[hub][group];
    assert resource0 => resourcePausedG[group][resource];
}

rule hubPausesNeverClearSatisfy(env e1, env e2, address hub, address group, address resource) {
    bool hub0 = hubPausedG[hub];
    bool resource0 = resourcePausedG[group][resource];
    pauseHub(e1, hub);
    pauseHubResource(e2, group, resource);
    satisfy hub0 && hubPausedG[hub] && !resource0 && resourcePausedG[group][resource];
}

// ---------------------------------------------------------------- the calls reach their target

/// 0: supply, 1: redeem, 2: borrow, 6: transfer, the comptroller's action numbers
function pauseOne(env e, mathint action, address market) {
    // The four single action calls
    require action == 0 || action == 1 || action == 2 || action == 6;
    if (action == 0) {
        pauseSupply(e, market);
    } else if (action == 1) {
        pauseRedeem(e, market);
    } else if (action == 2) {
        pauseBorrow(e, market);
    } else {
        pauseTransfer(e, market);
    }
}

/// A single action call pauses that action of that market on the market's own comptroller, and no other flag
/// (EBrake.sol:95 to :120, :407)
rule singlePauseHitsOnlyItsAction(env e, mathint action, address market, address anyC, address anyM, mathint anyA) {
    bool other0 = actionPausedG[anyC][anyM][anyA];
    pauseOne(e, action, market);
    assert actionPausedG[ownComptroller(market)][market][action];
    assert anyC != ownComptroller(market) || anyM != market || anyA != action
        => actionPausedG[anyC][anyM][anyA] == other0;
}

rule singlePauseHitsOnlyItsActionSatisfy(env e, mathint action, address market) {
    address c = ownComptroller(market);
    bool paused0 = actionPausedG[c][market][action];
    pauseOne(e, action, market);
    satisfy action == 6 && c != COMPTROLLER() && !paused0 && actionPausedG[c][market][6]
        && !actionPausedG[c][market][0];
}

/// Whether a batch of up to 3 names the market, or the action number
definition namesMarket(address[] markets, address market) returns bool =
    (markets.length > 0 && markets[0] == market) || (markets.length > 1 && markets[1] == market)
    || (markets.length > 2 && markets[2] == market);
definition namesAction(IComptroller.Action[] actions, mathint action) returns bool =
    (actions.length > 0 && to_mathint(actions[0]) == action) || (actions.length > 1 && to_mathint(actions[1]) == action)
    || (actions.length > 2 && to_mathint(actions[2]) == action);

/// `pauseActions` pauses every action it names on every market it names, on the comptroller those markets belong to,
/// and changes no other flag (EBrake.sol:90)
rule pauseBatchHitsExactlyItsTargets(
    env e, address[] markets, IComptroller.Action[] actions, address anyC, address anyM, mathint anyA
) {
    bool paused0 = actionPausedG[anyC][anyM][anyA];
    pauseActions(e, markets, actions);
    bool named = anyC == ownComptroller(anyM) && namesMarket(markets, anyM) && namesAction(actions, anyA);
    assert actionPausedG[anyC][anyM][anyA] == (named ? true : paused0);
}

/// Two markets outside the Core comptroller, two actions: the last pair gets paused
rule pauseBatchHitsExactlyItsTargetsSatisfy(env e, address[] markets, IComptroller.Action[] actions) {
    address c = ownComptroller(markets[1]);
    bool paused0 = actionPausedG[c][markets[1]][2];
    pauseActions(e, markets, actions);
    satisfy markets.length == 2 && actions.length == 2 && markets[0] != markets[1] && c != COMPTROLLER()
        && to_mathint(actions[0]) == 0 && to_mathint(actions[1]) == 2 && !paused0 && actionPausedG[c][markets[1]][2];
}

/// The three switches of the Core comptroller. 0: flash loans, 1: flash loan access of one account, 2: borrowing of one
/// market in one pool
function coreSwitch(env e, mathint kind, address account, uint96 poolId, address market) {
    require kind == 0 || kind == 1 || kind == 2;
    if (kind == 0) {
        pauseFlashLoan(e);
    } else if (kind == 1) {
        revokeFlashLoanAccess(e, account);
    } else {
        disablePoolBorrow(e, poolId, market);
    }
}

/// Each switch ends off for the target it names on COMPTROLLER, and no other switch changes
/// (EBrake.sol:122 to :157)
rule coreSwitchHitsOnlyItsTarget(
    env e, mathint kind, address account, uint96 poolId, address market,
    address anyC, address anyAccount, uint96 anyPool, address anyM
) {
    bool paused0 = flashPausedG[anyC];
    bool allowed0 = flashAllowedG[anyC][anyAccount];
    bool borrow0 = poolBorrowG[anyC][anyPool][anyM];
    coreSwitch(e, kind, account, poolId, market);
    bool core = anyC == COMPTROLLER();
    assert flashPausedG[anyC] == (core && kind == 0 ? true : paused0);
    assert flashAllowedG[anyC][anyAccount] == (core && kind == 1 && anyAccount == account ? false : allowed0);
    assert poolBorrowG[anyC][anyPool][anyM]
        == (core && kind == 2 && anyPool == poolId && anyM == market ? false : borrow0);
}

/// Borrowing of a market is turned off in pool 1 and stays on in pool 0
rule coreSwitchHitsOnlyItsTargetSatisfy(env e, mathint kind, address account, uint96 poolId, address market) {
    address c = COMPTROLLER();
    bool borrow0 = poolBorrowG[c][1][market];
    coreSwitch(e, kind, account, poolId, market);
    satisfy kind == 2 && borrow0 && !poolBorrowG[c][1][market] && poolBorrowG[c][0][market];
}

/// `decreaseCF` with a pool id leaves the named market at exactly the new factor in that pool, and changes no other
/// factor (EBrake.sol:237)
rule poolDecreaseSetsOnlyThatFactor(
    env e, address market, uint96 poolId, uint256 newFactor, address anyC, uint96 anyPool, address anyM
) {
    uint256 factor0 = factorG[anyC][anyPool][anyM];
    decreaseCF(e, market, poolId, newFactor);
    bool named = anyC == COMPTROLLER() && anyPool == poolId && anyM == market;
    assert factorG[anyC][anyPool][anyM] == (named ? newFactor : factor0);
}

/// Pool 1 is lowered to a nonzero factor, pool 0 stays above it
rule poolDecreaseSetsOnlyThatFactorSatisfy(env e, address market, uint96 poolId, uint256 newFactor) {
    address c = COMPTROLLER();
    uint256 factor0 = factorG[c][1][market];
    decreaseCF(e, market, poolId, newFactor);
    satisfy poolId == 1 && newFactor != 0 && factor0 > newFactor && factorG[c][1][market] == newFactor
        && factorG[c][0][market] > newFactor;
}

/// `decreaseCF` without a pool id leaves no listed pool of the market above the new factor (EBrake.sol:194)
rule decreaseLowersEveryListedPool(env e, address market, uint256 newFactor, uint96 poolId) {
    address c = ownComptroller(market);
    uint256 factor0 = factorG[c][poolId][market];
    decreaseCF(e, market, newFactor);
    // An isolated comptroller has pool 0 only; the Core Diamond has pools up to `lastPoolId`
    require isIsolated(market) ? poolId == 0 : poolId <= lastPoolG[c];
    assert listedG[c][poolId][market]
        => factorG[c][poolId][market] == (factor0 < newFactor ? factor0 : newFactor);
}

rule decreaseLowersEveryListedPoolSatisfy(env e, address market, uint256 newFactor) {
    address c = ownComptroller(market);
    uint256 last0 = factorG[c][2][market];
    decreaseCF(e, market, newFactor);
    satisfy !isIsolated(market) && lastPoolG[c] == 2 && newFactor != 0 && last0 > newFactor
        && factorG[c][2][market] == newFactor;
}

/// `pauseHub` pauses the named Hub and `pauseHubYieldGroup` the group on the Hub it reports to (EBrake.sol:165, :177)
rule hubPauseHitsItsTarget(env e, bool whole, address target) {
    if (whole) {
        pauseHub(e, target);
    } else {
        pauseHubYieldGroup(e, target);
    }
    assert whole => hubPausedG[target];
    assert !whole => groupPausedG[groupHubG[target]][target];
}

rule hubPauseHitsItsTargetSatisfy(env e, address group) {
    bool paused0 = groupPausedG[groupHubG[group]][group];
    pauseHubYieldGroup(e, group);
    satisfy !paused0 && groupPausedG[groupHubG[group]][group];
}

/// `pauseHubResource` pauses the named resource in the named yield group (EBrake.sol:189)
rule resourcePauseHitsItsTarget(env e, address group, address resource) {
    pauseHubResource(e, group, resource);
    assert resourcePausedG[group][resource];
}

rule resourcePauseHitsItsTargetSatisfy(env e, address group, address resource) {
    bool paused0 = resourcePausedG[group][resource];
    pauseHubResource(e, group, resource);
    satisfy !paused0 && resourcePausedG[group][resource];
}

function batch(env e, mathint kind, address[] markets, uint256[] caps, IComptroller.Action[] actions) {
    if (kind == 0) {
        pauseActions(e, markets, actions);
    } else if (kind == 1) {
        setMarketBorrowCaps(e, markets, caps);
    } else {
        setMarketSupplyCaps(e, markets, caps);
    }
}

/// A batch goes through only when all its markets share one comptroller (EBrake.sol:416)
rule batchSharesOneComptroller(
    env e, mathint kind, address[] markets, uint256[] caps, IComptroller.Action[] actions, uint256 i
) {
    batch(e, kind, markets, caps, actions);
    assert i < markets.length => ownComptroller(markets[i]) == ownComptroller(markets[0]);
}

rule batchSharesOneComptrollerSatisfy(
    env e, mathint kind, address[] markets, uint256[] caps, IComptroller.Action[] actions
) {
    batch(e, kind, markets, caps, actions);
    satisfy kind == 0 && markets.length == 3 && markets[0] != markets[1] && markets[1] != markets[2];
}

/// Whether a later entry of the batch names the same market as entry `i`, in a batch of up to 3
definition isNamedLater(address[] markets, uint256 i) returns bool =
    (i < 1 && markets.length > 1 && markets[1] == markets[i])
    || (i < 2 && markets.length > 2 && markets[2] == markets[i]);

/// After a cap batch every market in it has the cap asked for it on its own comptroller, also when the cap already had
/// that value and the comptroller is not called. The comptrollers write the list in order, so for a market named more
/// than once its last entry counts (EBrake.sol:270, :304)
rule capBatchSetsEveryCap(env e, bool isSupply, address[] markets, uint256[] caps, uint256 i) {
    // Any one entry that is the last to name its market
    require i < markets.length && !isNamedLater(markets, i);
    if (isSupply) {
        setMarketSupplyCaps(e, markets, caps);
    } else {
        setMarketBorrowCaps(e, markets, caps);
    }
    assert liveCap(isSupply, markets[i]) == caps[i];
}

/// Three supply caps: one stays equal, and one market is named twice and ends at its second cap
rule capBatchSetsEveryCapSatisfy(env e, address[] markets, uint256[] caps) {
    uint256 first0 = liveCap(true, markets[0]);
    uint256 second0 = liveCap(true, markets[1]);
    setMarketSupplyCaps(e, markets, caps);
    satisfy markets.length == 3 && markets[0] != markets[1] && markets[2] == markets[1]
        && caps[0] == first0 && caps[1] < caps[2] && caps[2] < second0 && liveCap(true, markets[1]) == caps[2];
}

/// Borrow caps of two markets on a comptroller other than COMPTROLLER, both lowered
rule capBatchSetsEveryCapBorrowSatisfy(env e, address[] markets, uint256[] caps) {
    uint256 first0 = liveCap(false, markets[0]);
    uint256 second0 = liveCap(false, markets[1]);
    setMarketBorrowCaps(e, markets, caps);
    satisfy markets.length == 2 && markets[0] != markets[1] && ownComptroller(markets[0]) != COMPTROLLER()
        && caps[0] != 0 && liveCap(false, markets[0]) < first0 && liveCap(false, markets[1]) < second0;
}

// ---------------------------------------------------------------- recorded factors

/// A market and pool without a recorded factor has no recorded threshold either (EBrake.sol:326, :340, :388)
invariant noFactorNoThreshold(address market, uint96 poolId)
    savedFactor(market, poolId) == 0 => savedThreshold(market, poolId) == 0;

/// A reset clears what an earlier call recorded
rule noFactorNoThresholdSatisfy(env e, address market, uint96 poolId) {
    requireInvariant noFactorNoThreshold(market, poolId);
    uint256 threshold0 = savedThreshold(market, poolId);
    resetCFSnapshot(e, market, poolId);
    satisfy threshold0 != 0 && savedFactor(market, poolId) == 0 && savedThreshold(market, poolId) == 0;
}

/// Lowering a factor records the replaced factor and the threshold then, unless an earlier lowering already did
/// (EBrake.sol:205, :219, :236, :388)
rule firstFactorLoweringIsRecorded(env e, method f, calldataarg args, address market, uint96 poolId) filtered {
    f -> !f.isView
} {
    assumeListedByOwnComptroller(market, poolId);
    address c = ownComptroller(market);
    uint256 factor0 = factorG[c][poolId][market];
    uint256 threshold0 = thresholdG[c][poolId][market];
    uint256 saved0 = savedFactor(market, poolId);
    uint256 savedThreshold0 = savedThreshold(market, poolId);
    f(e, args);
    bool lowered = factorG[c][poolId][market] < factor0;
    assert lowered => savedFactor(market, poolId) == (saved0 == 0 ? factor0 : saved0);
    assert lowered => savedThreshold(market, poolId) == (saved0 == 0 ? threshold0 : savedThreshold0);
}

/// Two lowerings in a row: the first value stays
rule firstFactorLoweringIsRecordedSatisfy(
    env e1, env e2, address market, uint96 poolId, uint256 first, uint256 second
) {
    address c = ownComptroller(market);
    uint256 factor0 = factorG[c][poolId][market];
    uint256 saved0 = savedFactor(market, poolId);
    decreaseCF(e1, market, first);
    uint256 factor1 = factorG[c][poolId][market];
    decreaseCF(e2, market, poolId, second);
    satisfy saved0 == 0 && factor1 < factor0 && factorG[c][poolId][market] < factor1
        && savedFactor(market, poolId) == factor0;
}

/// A recorded factor appears only when that factor is lowered, and goes away only through a reset. The threshold
/// recorded with it moves at the same moments (EBrake.sol:320, :326, :340, :388)
rule factorRecordChangesOnlyByLoweringOrReset(env e, method f, calldataarg args, address market, uint96 poolId)
filtered {
    f -> !f.isView
} {
    assumeListedByOwnComptroller(market, poolId);
    address c = ownComptroller(market);
    uint256 factor0 = factorG[c][poolId][market];
    uint256 saved0 = savedFactor(market, poolId);
    uint256 savedThreshold0 = savedThreshold(market, poolId);
    f(e, args);
    uint256 saved1 = savedFactor(market, poolId);
    bool changed = saved1 != saved0 || savedThreshold(market, poolId) != savedThreshold0;
    assert changed && isFactorReset(f) => saved1 == 0;
    assert changed && !isFactorReset(f) => saved0 == 0 && factorG[c][poolId][market] < factor0;
}

rule factorRecordChangesOnlyByLoweringOrResetSatisfy(env e, address market, uint96 poolId) {
    uint256 saved0 = savedFactor(market, poolId);
    uint256 other0 = savedFactor(market, 1);
    resetCFSnapshot(e, market, poolId);
    satisfy poolId == 0 && saved0 != 0 && savedFactor(market, 0) == 0
        && other0 != 0 && savedFactor(market, 1) == other0;
}

/// The reset of a whole market clears every pool the market can have, and no other market (EBrake.sol:320, :326)
rule marketResetClearsEveryPool(env e, address market, uint96 poolId, address other, uint96 otherPool) {
    uint256 other0 = savedFactor(other, otherPool);
    uint256 otherThreshold0 = savedThreshold(other, otherPool);
    resetCFSnapshot(e, market);
    // An isolated comptroller has pool 0 only; the Core Diamond has pools up to `lastPoolId`
    require isIsolated(market) ? poolId == 0 : poolId <= lastPoolG[COMPTROLLER()];
    assert savedFactor(market, poolId) == 0 && savedThreshold(market, poolId) == 0;
    assert other != market
        => savedFactor(other, otherPool) == other0 && savedThreshold(other, otherPool) == otherThreshold0;
}

rule marketResetClearsEveryPoolSatisfy(env e, address market) {
    uint256 last0 = savedFactor(market, 2);
    resetCFSnapshot(e, market);
    satisfy !isIsolated(market) && last0 != 0 && savedFactor(market, 2) == 0;
}

// ---------------------------------------------------------------- recorded caps

definition liveCap(bool isSupply, address market) returns uint256 = isSupply
    ? supplyCapG[ownComptroller(market)][market] : borrowCapG[ownComptroller(market)][market];
definition savedCap(bool isSupply, address market) returns uint256 = isSupply
    ? currentContract.marketStates[market].supplyCap : currentContract.marketStates[market].borrowCap;
definition capIsSaved(bool isSupply, address market) returns bool = isSupply
    ? currentContract.marketStates[market].supplyCapSnapshotted
    : currentContract.marketStates[market].borrowCapSnapshotted;
definition isCapReset(bool isSupply, method f) returns bool = isSupply
    ? f.selector == sig:resetSupplyCapSnapshot(address).selector
    : f.selector == sig:resetBorrowCapSnapshot(address).selector;

/// A cap that is not flagged as recorded reads zero (EBrake.sol:265, :299, :352, :363)
invariant unsavedCapReadsZero(bool isSupply, address market)
    !capIsSaved(isSupply, market) => savedCap(isSupply, market) == 0;

rule unsavedCapReadsZeroSatisfy(env e, address market) {
    requireInvariant unsavedCapReadsZero(false, market);
    uint256 saved0 = savedCap(false, market);
    resetBorrowCapSnapshot(e, market);
    satisfy saved0 != 0 && !capIsSaved(false, market) && savedCap(false, market) == 0;
}

/// Lowering a cap records the replaced cap, unless an earlier lowering already did (EBrake.sol:263, :297)
rule firstCapLoweringIsRecorded(env e, method f, calldataarg args, bool isSupply, address market) filtered {
    f -> !f.isView
} {
    uint256 cap0 = liveCap(isSupply, market);
    uint256 saved0 = savedCap(isSupply, market);
    bool wasSaved = capIsSaved(isSupply, market);
    f(e, args);
    bool lowered = liveCap(isSupply, market) < cap0;
    assert lowered => capIsSaved(isSupply, market);
    assert lowered => savedCap(isSupply, market) == (wasSaved ? saved0 : cap0);
}

/// Two lowerings in a row: the first value stays
rule firstCapLoweringIsRecordedSatisfy(
    env e1, env e2, address[] markets, uint256[] first, uint256[] second
) {
    address market = markets[0];
    uint256 cap0 = liveCap(true, market);
    bool wasSaved = capIsSaved(true, market);
    setMarketSupplyCaps(e1, markets, first);
    uint256 cap1 = liveCap(true, market);
    setMarketSupplyCaps(e2, markets, second);
    satisfy markets.length == 1 && !wasSaved && cap1 < cap0 && liveCap(true, market) < cap1
        && savedCap(true, market) == cap0;
}

/// A recorded cap appears only as the cap in force before the call, and goes away only through its own reset
/// (EBrake.sol:263, :297, :352, :363)
rule capRecordChangesOnlyByLoweringOrReset(env e, method f, calldataarg args, bool isSupply, address market) filtered {
    f -> !f.isView
} {
    uint256 cap0 = liveCap(isSupply, market);
    uint256 saved0 = savedCap(isSupply, market);
    bool wasSaved = capIsSaved(isSupply, market);
    f(e, args);
    bool isSaved = capIsSaved(isSupply, market);
    bool changed = isSaved != wasSaved || savedCap(isSupply, market) != saved0;
    assert changed && isCapReset(isSupply, f) => !isSaved && savedCap(isSupply, market) == 0;
    assert changed && !isCapReset(isSupply, f)
        => !wasSaved && isSaved && savedCap(isSupply, market) == cap0 && cap0 != 0;
}

/// The reset of the supply cap keeps the recorded borrow cap
rule capRecordChangesOnlyByLoweringOrResetSatisfy(env e, address market) {
    uint256 supply0 = savedCap(true, market);
    uint256 borrow0 = savedCap(false, market);
    resetSupplyCapSnapshot(e, market);
    satisfy supply0 != 0 && borrow0 != 0 && savedCap(true, market) == 0 && savedCap(false, market) == borrow0;
}
