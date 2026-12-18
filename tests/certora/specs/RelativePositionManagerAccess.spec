import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager access: a user call touches only the caller's own position, account and wallet, the manager
 * keeps no token, admin calls move nothing, and every gate and pause holds.
 *
 * Leverage limits, close amounts and the treasury gross up are any value: they decide whether a call goes through,
 * not whom it touches. Their arithmetic is in the RelativePositionManager math specs.
 */

methods {
    function RelativePositionManager._getMaxLeverage(address, address) internal returns (uint256) => NONDET;
    function RelativePositionManager.ceilDiv(uint256, uint256) internal returns (uint256) => NONDET;
    function RelativePositionManager._applyTreasuryGrossup(uint256, uint256) internal returns (uint256) => NONDET;
    function RelativePositionManager._getProportionalCloseAmounts(IRelativePositionManager.Position storage, uint256)
        internal returns (uint256, uint256, uint256, uint256, uint256) => NONDET;
}

definition isPositionAccountCall(method f) returns bool =
    f.selector == sig:executePositionAccountCall(address,address[],bytes[]).selector;

function samePosition(IRelativePositionManager.Position a, IRelativePositionManager.Position b) returns bool {
    return a.user == b.user && a.longVToken == b.longVToken && a.shortVToken == b.shortVToken
        && a.positionAccount == b.positionAccount && a.isActive == b.isActive && a.dsaIndex == b.dsaIndex
        && a.dsaVToken == b.dsaVToken && a.suppliedPrincipalVTokens == b.suppliedPrincipalVTokens
        && a.effectiveLeverage == b.effectiveLeverage && a.cycleId == b.cycleId;
}

// ---------------------------------------------------------------- user calls

/// A user call writes no position but the caller's own for the two markets named, and never runs `genericCalls` on an
/// account
rule userCallsWriteOnlyTheCallersPosition(
    env e, method f, address long, address short, address user, address otherLong, address otherShort
) filtered { f -> isUserCall(f) } {
    IRelativePositionManager.Position before = getPosition(user, otherLong, otherShort);
    mathint generic0 = genericCallCountG;
    userCall(e, f, long, short);
    IRelativePositionManager.Position after = getPosition(user, otherLong, otherShort);
    assert user != e.msg.sender || otherLong != long || otherShort != short => samePosition(before, after);
    assert genericCallCountG == generic0;
}

/// The caller's other position is active too
rule userCallsWriteOnlyTheCallersPositionSatisfy(
    env e, method f, address long, address short, address otherShort
) filtered { f -> isUserCall(f) } {
    requirePosition(e, long, short);
    userCall(e, f, long, short);
    satisfy otherShort != short && activeOf(e.msg.sender, long, otherShort);
}

/// Addresses a user call may move tokens of, besides the manager: the caller, its account for the pair, SwapHelper,
/// LeverageStrategiesManager and the position's markets
definition isParty(env e, address long, address short, address who) returns bool =
    who == e.msg.sender || who == currentContract || who == accountOf(e.msg.sender, long, short)
    || who == swapHelperModel || who == currentContract.LEVERAGE_MANAGER
    || who == long || who == short || who == dsaOf(e.msg.sender, long, short);

/// A user call changes no token or vToken balance and no debt of anyone outside the operation, so payouts and account
/// dust reach only the caller. Holds at a treasury percent of 0, the live value (RelativePositionManager.sol:1294,
/// :1351)
rule userCallsMoveNobodyElsesAssets(
    env e, method f, address long, address short, address token, address who
) filtered { f -> isUserCall(f) } {
    requirePosition(e, long, short);
    uint256 balance0 = tokenBalanceG[token][who];
    uint256 debt0 = coreDebtG[token][who];
    userCall(e, f, long, short);
    // The same facts for the account and settlement market an activation sets
    requirePosition(e, long, short);
    assert !isParty(e, long, short, who) => tokenBalanceG[token][who] == balance0;
    assert who != accountOf(e.msg.sender, long, short) => coreDebtG[token][who] == debt0;
}

/// The caller's balance of some token changes, and an outsider holds the same token
rule userCallsMoveNobodyElsesAssetsSatisfy(
    env e, method f, address long, address short, address token, address who
) filtered { f -> isUserCall(f) } {
    requirePosition(e, long, short);
    uint256 balance0 = tokenBalanceG[token][e.msg.sender];
    userCall(e, f, long, short);
    requirePosition(e, long, short);
    satisfy tokenBalanceG[token][e.msg.sender] != balance0
        && !isParty(e, long, short, who) && tokenBalanceG[token][who] != 0;
}

/// A user call never lowers any token balance of the manager, and leaves it unchanged when the swap pays the
/// settlement asset it is meant to pay
rule managerKeepsNoTokens(env e, method f, address long, address short, address token) filtered { f -> isUserCall(f) } {
    requirePosition(e, long, short);
    uint256 balance0 = tokenBalanceG[token][currentContract];
    userCall(e, f, long, short);
    // The same facts for the account and settlement market an activation sets
    requirePosition(e, long, short);
    assert tokenBalanceG[token][currentContract] >= balance0;
    assert swapOutTokenG == coreUnderlyingG[dsaOf(e.msg.sender, long, short)]
        => tokenBalanceG[token][currentContract] == balance0;
}

/// The manager already held some of the settlement asset
rule managerKeepsNoTokensSatisfy(env e, method f, address long, address short) filtered { f -> isUserCall(f) } {
    requirePosition(e, long, short);
    userCall(e, f, long, short);
    requirePosition(e, long, short);
    satisfy swapOutTokenG == coreUnderlyingG[dsaOf(e.msg.sender, long, short)]
        && tokenBalanceG[swapOutTokenG][currentContract] != 0;
}

/// The manager mid-call rejects every user call and the admin account call, so nothing it calls can enter it again
rule noReentry(env e, method f, calldataarg args) filtered { f -> isUserCall(f) || isPositionAccountCall(f) } {
    // Scenario under test: a guarded call is running (2 is the guard's entered value)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

rule noReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) || isPositionAccountCall(f) } {
    f(e, args);
    satisfy currentContract._status == 1;
}

// ---------------------------------------------------------------- admin calls

/// No admin, owner or `initialize` call writes a position. Apart from `executePositionAccountCall`, none moves a token,
/// changes a debt or calls into an account (RelativePositionManager.sol:258)
rule adminCallsTouchNoPosition(
    env e, method f, calldataarg args, address user, address long, address short, address token, address who
) filtered { f -> f.contract == currentContract && !f.isView && !isUserCall(f) && !isAccruingGetter(f) } {
    IRelativePositionManager.Position before = getPosition(user, long, short);
    uint256 balance0 = tokenBalanceG[token][who];
    uint256 debt0 = coreDebtG[token][who];
    mathint calls0 = enterCountG + exitCountG + exitMarketCountG + genericCallCountG;
    f(e, args);
    IRelativePositionManager.Position after = getPosition(user, long, short);
    assert samePosition(before, after);
    assert !isPositionAccountCall(f) => tokenBalanceG[token][who] == balance0 && coreDebtG[token][who] == debt0
        && enterCountG + exitCountG + exitMarketCountG + genericCallCountG == calls0;
}

rule adminCallsTouchNoPositionSatisfy(env e, method f, calldataarg args, address user, address long, address short)
    filtered { f -> f.contract == currentContract && !f.isView && !isUserCall(f) && !isAccruingGetter(f) }
{
    f(e, args);
    satisfy activeOf(user, long, short) && principalOf(user, long, short) != 0;
}

/// Every function the ACM gates reverts for a caller the ACM denies (RelativePositionManager.sol:126 to :263)
rule deniedCallerIsRejected(env e, method f, calldataarg args) filtered { f -> isAcmGated(f) } {
    // Scenario under test: the ACM denies the caller
    require !aclAllowedG[e.msg.sender];
    f@withrevert(e, args);
    assert lastReverted;
}

rule deniedCallerIsRejectedSatisfy(env e, method f, calldataarg args) filtered { f -> isAcmGated(f) } {
    f@withrevert(e, args);
    satisfy !lastReverted && aclAllowedG[e.msg.sender];
}

/// The functions left to the owner reject every other caller; only the pending owner can accept ownership
rule ownerCallsRejectOtherCallers(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    address allowed = f.selector == sig:acceptOwnership().selector
        ? currentContract._pendingOwner : currentContract._owner;
    f@withrevert(e, args);
    assert e.msg.sender != allowed => lastReverted;
}

rule ownerCallsRejectOtherCallersSatisfy(env e, method f, calldataarg args) filtered { f -> isOwnerCall(f) } {
    f@withrevert(e, args);
    satisfy !lastReverted && !aclAllowedG[e.msg.sender];
}

/// After one `initialize`, another one reverts whoever calls it (RelativePositionManager.sol:102)
rule initializeRunsOnce(env e1, env e2, address acm1, address acm2) {
    initialize(e1, acm1);
    // The manager runs behind a proxy, which has code from the end of its own deployment on
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, acm2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e, address acm) {
    uint8 version = currentContract._initialized;
    initialize(e, acm);
    satisfy version == 0 && currentContract._initialized != 0;
}

// ---------------------------------------------------------------- pause

definition isPartialPause(method f) returns bool = f.selector == sig:partialPause().selector;
definition isPartialUnpause(method f) returns bool = f.selector == sig:partialUnpause().selector;
definition isCompletePause(method f) returns bool = f.selector == sig:completePause().selector;
definition isCompleteUnpause(method f) returns bool = f.selector == sig:completeUnpause().selector;

/// Each pause and unpause call leaves its own flag on or off and the other flag as it was, and no other function that
/// can write changes either flag (RelativePositionManager.sol:128, :138, :148, :158)
rule pauseFlagsFollowTheirCalls(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && !f.isView
} {
    bool partial0 = isPartiallyPaused();
    bool complete0 = isCompletelyPaused();
    f(e, args);
    assert isPartiallyPaused() == (isPartialPause(f) || (partial0 && !isPartialUnpause(f)));
    assert isCompletelyPaused() == (isCompletePause(f) || (complete0 && !isCompleteUnpause(f)));
}

/// Each of the four calls flips its flag while the other flag is on
rule pauseFlagsFollowTheirCallsSatisfy(env e, method f, calldataarg args) filtered {
    f -> isPartialPause(f) || isPartialUnpause(f) || isCompletePause(f) || isCompleteUnpause(f)
} {
    bool partial0 = isPartiallyPaused();
    bool complete0 = isCompletelyPaused();
    f(e, args);
    satisfy (isPartialPause(f) || isPartialUnpause(f))
        ? (isPartiallyPaused() != partial0 && complete0)
        : (isCompletelyPaused() != complete0 && partial0);
}

/// User functions that stay open under a partial pause
definition isOpenUnderPartialPause(method f) returns bool =
    isCloseCall(f) || f.selector == sig:supplyPrincipal(address,address,uint256).selector;

/// A partial pause blocks opening, scaling, withdrawing principal and all three ways to deactivate
/// (RelativePositionManager.sol:109)
rule partialPauseBlocks(env e, method f, calldataarg args) filtered {
    f -> isUserCall(f) && !isOpenUnderPartialPause(f)
} {
    // Scenario under test
    require isPartiallyPaused();
    f@withrevert(e, args);
    assert lastReverted;
}

rule partialPauseBlocksSatisfy(env e, method f, calldataarg args) filtered {
    f -> isUserCall(f) && !isOpenUnderPartialPause(f)
} {
    // Scenario under test
    require !isPartiallyPaused();
    f@withrevert(e, args);
    satisfy !lastReverted;
}

/// A complete pause blocks every user function (RelativePositionManager.sol:116)
rule completePauseBlocks(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    // Scenario under test
    require isCompletelyPaused();
    f@withrevert(e, args);
    assert lastReverted;
}

rule completePauseBlocksSatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    // Scenario under test
    require !isCompletelyPaused();
    f@withrevert(e, args);
    satisfy !lastReverted;
}

/// Supplying principal and both closes still go through under a partial pause
rule partialPauseLeavesClosesOpenSatisfy(env e, method f, calldataarg args) filtered {
    f -> isOpenUnderPartialPause(f)
} {
    // Scenario under test
    require isPartiallyPaused();
    f@withrevert(e, args);
    satisfy !lastReverted;
}
