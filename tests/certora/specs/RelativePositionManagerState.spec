import "../helpers/RelativePositionManagerSummary.spec";

using RelativePositionManagerHarness as keys;

/*
 * RelativePositionManager storage: position accounts, position fields, the account implementation, the close tolerance
 * and the list of settlement (DSA) markets, over every function.
 *
 * Valuations, leverage limits and close amounts are any value here: these facts do not read them, and the code
 * replaced writes nothing but a position's stored principal. The duplicate check in `addDSAVToken` is a loop unrolled
 * three times, so additions are checked on lists of up to three markets.
 */

methods {
    function keys.accountSalt(address, address, address) external returns (bytes32) envfree;
    function getPositionAccountAddress(address, address, address) external returns (address) envfree;

    function RelativePositionManager._getUtilizationInfo(IRelativePositionManager.Position storage) internal
        returns (IRelativePositionManager.UtilizationInfo memory) => anyUtilization();
    function RelativePositionManager._calculateMaxBorrowAllowed(IRelativePositionManager.Position storage) internal
        returns (uint256) => NONDET;
    function RelativePositionManager._getProportionalCloseAmounts(IRelativePositionManager.Position storage, uint256)
        internal returns (uint256, uint256, uint256, uint256, uint256) => NONDET;
    function RelativePositionManager._getLongCollateralBalance(IRelativePositionManager.Position storage) internal
        returns (uint256) => NONDET;
    function RelativePositionManager._getSuppliedPrincipalBalance(IRelativePositionManager.Position storage) internal
        returns (uint256) => NONDET;
    function RelativePositionManager._getMaxLeverage(address, address) internal returns (uint256) => NONDET;
    function RelativePositionManager._applyTreasuryGrossup(uint256, uint256) internal returns (uint256) => NONDET;
}

function anyUtilization() returns IRelativePositionManager.UtilizationInfo {
    IRelativePositionManager.UtilizationInfo utilization;
    return utilization;
}

// ---------------------------------------------------------------- position accounts

/// The account implementation is set exactly when it is locked (RelativePositionManager.sol:175 to :179)
invariant implementationIsLockedOnceSet()
    isPositionAccountImplementationLocked() <=> POSITION_ACCOUNT_IMPLEMENTATION() != 0
    filtered { f -> f.contract == currentContract }

rule implementationIsLockedOnceSetSatisfy(env e, address implementation) {
    bool locked0 = isPositionAccountImplementationLocked();
    setPositionAccountImplementation(e, implementation);
    satisfy !locked0 && isPositionAccountImplementationLocked();
}

/// The setter stores exactly the implementation it is given (RelativePositionManager.sol:179)
rule implementationIsStoredAsAsked(env e, address implementation) {
    setPositionAccountImplementation(e, implementation);
    assert POSITION_ACCOUNT_IMPLEMENTATION() == implementation;
}

rule implementationIsStoredAsAskedSatisfy(env e, address implementation) {
    address implementation0 = POSITION_ACCOUNT_IMPLEMENTATION();
    setPositionAccountImplementation(e, implementation);
    satisfy implementation0 == 0 && POSITION_ACCOUNT_IMPLEMENTATION() == implementation && implementation != 0;
}

/// Once set, the account implementation never changes and stays locked
rule implementationNeverChanges(env e, method f, calldataarg args) filtered { f -> f.contract == currentContract } {
    requireInvariant implementationIsLockedOnceSet();
    address implementation0 = POSITION_ACCOUNT_IMPLEMENTATION();
    f(e, args);
    assert implementation0 != 0
        => POSITION_ACCOUNT_IMPLEMENTATION() == implementation0 && isPositionAccountImplementationLocked();
}

rule implementationNeverChangesSatisfy(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && !f.isView
        && f.selector != sig:setPositionAccountImplementation(address).selector
} {
    f(e, args);
    satisfy POSITION_ACCOUNT_IMPLEMENTATION() != 0;
}

/// A position account is a clone of the manager's implementation, and both the position and the clone carry the owner
/// and the two markets the position is stored under (RelativePositionManager.sol:1131 to :1141)
invariant accountMatchesItsPosition(address user, address longVToken, address shortVToken)
    accountOf(user, longVToken, shortVToken) != 0 =>
        isCloneFor(accountOf(user, longVToken, shortVToken), user, longVToken, shortVToken)
        && currentContract.positions[user][longVToken][shortVToken].user == user
        && currentContract.positions[user][longVToken][shortVToken].longVToken == longVToken
        && currentContract.positions[user][longVToken][shortVToken].shortVToken == shortVToken
    filtered { f -> f.contract == currentContract }
    {
        preserved {
            requireInvariant implementationIsLockedOnceSet();
        }
    }

definition isCloneFor(address account, address user, address longVToken, address shortVToken) returns bool =
    cloneDeployedG[account]
    && cloneImplementationG[account] == currentContract.POSITION_ACCOUNT_IMPLEMENTATION
    && currentContract.POSITION_ACCOUNT_IMPLEMENTATION != 0
    && account == cloneAddressG(cloneImplementationG[account], cloneSaltG[account])
    && accountOwnerG[account] == user
    && accountLongG[account] == longVToken
    && accountShortG[account] == shortVToken;

rule accountMatchesItsPositionSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account0 == 0 && accountOf(e.msg.sender, long, short) != 0;
}

/// The clone's salt is the hash of owner, long market and short market (RelativePositionManager.sol:1130)
rule newAccountUsesKeyAsSalt(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    address account = accountOf(e.msg.sender, long, short);
    assert account0 == 0 => cloneSaltG[account] == keys.accountSalt(e.msg.sender, long, short);
}

rule newAccountUsesKeyAsSaltSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    address account = accountOf(e.msg.sender, long, short);
    satisfy account0 == 0 && cloneSaltG[account] == keys.accountSalt(e.msg.sender, long, short);
}

/// `getPositionAccountAddress` names the account before it is deployed (RelativePositionManager.sol:657)
rule accountAddressIsPredicted(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    address predicted = getPositionAccountAddress(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    assert account0 == 0 => accountOf(e.msg.sender, long, short) == predicted;
}

rule accountAddressIsPredictedSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    address predicted = getPositionAccountAddress(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account0 == 0 && accountOf(e.msg.sender, long, short) == predicted;
}

/// A position's account never changes once it is set
rule accountNeverChanges(env e, method f, calldataarg args, address user, address long, address short) filtered {
    f -> f.contract == currentContract
} {
    address account0 = accountOf(user, long, short);
    f(e, args);
    assert account0 != 0 => accountOf(user, long, short) == account0;
}

/// A second activation reuses the account
rule accountNeverChangesSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    address account0 = accountOf(e.msg.sender, long, short);
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy account0 != 0 && accountOf(e.msg.sender, long, short) == account0;
}

// ---------------------------------------------------------------- active positions

/// An active position has an account, two different markets, the listed settlement market its index names, and a
/// leverage of at least 1 (RelativePositionManager.sol:789 to :817)
invariant activePositionIsWellFormed(address user, address longVToken, address shortVToken)
    activeOf(user, longVToken, shortVToken) =>
        accountOf(user, longVToken, shortVToken) != 0
        && longVToken != shortVToken
        && currentContract.positions[user][longVToken][shortVToken].dsaIndex < dsaVTokenIndexCounter()
        && dsaOf(user, longVToken, shortVToken)
            == dsaVTokens(currentContract.positions[user][longVToken][shortVToken].dsaIndex)
        && currentContract.positions[user][longVToken][shortVToken].effectiveLeverage >= 10^18
    filtered { f -> f.contract == currentContract }

rule activePositionIsWellFormedSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy activeOf(e.msg.sender, long, short)
        && currentContract.positions[e.msg.sender][long][short].effectiveLeverage > 10^18;
}

/// `cycleId` rises by one when a position goes from inactive to active, and never moves otherwise
/// (RelativePositionManager.sol:813)
rule cycleCountsActivations(env e, method f, calldataarg args, address user, address long, address short) filtered {
    f -> f.contract == currentContract
} {
    mathint cycle0 = currentContract.positions[user][long][short].cycleId;
    bool active0 = activeOf(user, long, short);
    f(e, args);
    bool activated = !active0 && activeOf(user, long, short);
    assert currentContract.positions[user][long][short].cycleId == cycle0 + (activated ? 1 : 0);
}

/// A third activation
rule cycleCountsActivationsSatisfy(
    env e, address long, address short, uint8 index, uint256 principal, uint256 leverage, uint256 amount,
    uint256 minOut, bytes data
) {
    mathint cycle0 = currentContract.positions[e.msg.sender][long][short].cycleId;
    activateAndOpenPosition(e, long, short, index, principal, leverage, amount, minOut, data);
    satisfy cycle0 == 2 && currentContract.positions[e.msg.sender][long][short].cycleId == 3;
}

// ---------------------------------------------------------------- close tolerance

/// `initialize` leaves the close tolerance between 1 and 10000 basis points (RelativePositionManager.sol:105)
rule initializeSetsTolerance(env e, address acm) {
    initialize(e, acm);
    assert proportionalCloseTolerance() >= 1 && proportionalCloseTolerance() <= 10000;
}

rule initializeSetsToleranceSatisfy(env e, address acm) {
    uint256 tolerance0 = proportionalCloseTolerance();
    initialize(e, acm);
    satisfy tolerance0 == 0 && proportionalCloseTolerance() != 0;
}

/// No function moves the close tolerance out of that range (RelativePositionManager.sol:193)
rule toleranceStaysInRange(env e, method f, calldataarg args) filtered { f -> f.contract == currentContract } {
    // `initializeSetsTolerance` shows where the range starts; this rule carries it over every later call
    require proportionalCloseTolerance() >= 1 && proportionalCloseTolerance() <= 10000;
    f(e, args);
    assert proportionalCloseTolerance() >= 1 && proportionalCloseTolerance() <= 10000;
}

rule toleranceStaysInRangeSatisfy(env e, uint256 tolerance) {
    uint256 tolerance0 = proportionalCloseTolerance();
    setProportionalCloseTolerance(e, tolerance);
    satisfy tolerance0 == 100 && proportionalCloseTolerance() == 10000;
}

/// The setter stores exactly the tolerance it is given (RelativePositionManager.sol:199)
rule toleranceIsStoredAsAsked(env e, uint256 tolerance) {
    setProportionalCloseTolerance(e, tolerance);
    assert proportionalCloseTolerance() == tolerance;
}

/// The tolerance goes from 100 to 50 basis points
rule toleranceIsStoredAsAskedSatisfy(env e, uint256 tolerance) {
    uint256 tolerance0 = proportionalCloseTolerance();
    setProportionalCloseTolerance(e, tolerance);
    satisfy tolerance0 == 100 && proportionalCloseTolerance() == 50;
}

/// Only the setter and the one time `initialize` change the close tolerance
rule onlyTheSetterChangesTolerance(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract
        && f.selector != sig:setProportionalCloseTolerance(uint256).selector
        && f.selector != sig:initialize(address).selector
} {
    uint256 tolerance0 = proportionalCloseTolerance();
    f(e, args);
    assert proportionalCloseTolerance() == tolerance0;
}

/// Another admin call goes through and the tolerance stays
rule onlyTheSetterChangesToleranceSatisfy(env e, address added) {
    uint256 tolerance0 = proportionalCloseTolerance();
    addDSAVToken(e, added);
    satisfy isDsaVTokenActive(added) && tolerance0 == 100 && proportionalCloseTolerance() == 100;
}

// ---------------------------------------------------------------- settlement markets

/// No listed settlement market is the zero address (RelativePositionManager.sol:214)
invariant listedDsaIsNonzero(uint8 i)
    i < dsaVTokenIndexCounter() => dsaVTokens(i) != 0
    filtered { f -> f.contract == currentContract }

rule listedDsaIsNonzeroSatisfy(env e, address market) {
    uint8 count0 = dsaVTokenIndexCounter();
    addDSAVToken(e, market);
    satisfy count0 == 1 && dsaVTokens(count0) == market && dsaVTokens(0) != 0;
}

/// Two listed settlement markets are never the same (RelativePositionManager.sol:218 to :226)
invariant listedDsasAreDistinct(uint8 i, uint8 j)
    i < j && j < dsaVTokenIndexCounter() => dsaVTokens(i) != dsaVTokens(j)
    filtered { f -> f.contract == currentContract }

rule listedDsasAreDistinctSatisfy(env e, address market) {
    addDSAVToken(e, market);
    satisfy dsaVTokenIndexCounter() == 3 && dsaVTokens(0) != dsaVTokens(1) && dsaVTokens(1) != dsaVTokens(2);
}

/// The list never shrinks and a listed entry never changes
rule dsaListOnlyGrows(env e, method f, calldataarg args, uint8 i) filtered { f -> f.contract == currentContract } {
    uint8 count0 = dsaVTokenIndexCounter();
    address entry0 = dsaVTokens(i);
    f(e, args);
    assert dsaVTokenIndexCounter() >= count0;
    assert i < count0 => dsaVTokens(i) == entry0;
}

rule dsaListOnlyGrowsSatisfy(env e, address market) {
    uint8 count0 = dsaVTokenIndexCounter();
    addDSAVToken(e, market);
    satisfy count0 == 2 && dsaVTokenIndexCounter() == 3;
}

/// Setting a flag stores the value asked for on the market at that index, adding a market turns its flag on, and
/// neither touches another market's flag (RelativePositionManager.sol:225 and :247)
rule dsaFlagsChangeOnlyAsAsked(env e, bool adds, uint8 index, bool active, address added, address market) {
    bool flag0 = isDsaVTokenActive(market);
    if (adds) {
        addDSAVToken(e, added);
        assert isDsaVTokenActive(market) == (market == added ? true : flag0);
    } else {
        address target = dsaVTokens(index);
        setDSAVTokenActive(e, index, active);
        assert isDsaVTokenActive(market) == (market == target ? active : flag0);
    }
}

/// One market is turned off while another stays on
rule dsaFlagsChangeOnlyAsAskedSatisfy(env e, uint8 index, address other) {
    address target = dsaVTokens(index);
    bool target0 = isDsaVTokenActive(target);
    setDSAVTokenActive(e, index, false);
    satisfy target0 && !isDsaVTokenActive(target) && other != target && isDsaVTokenActive(other);
}

/// No other function changes any market's flag
rule dsaFlagsKeptByOtherFunctions(env e, method f, calldataarg args, address market) filtered {
    f -> f.contract == currentContract
        && f.selector != sig:addDSAVToken(address).selector
        && f.selector != sig:setDSAVTokenActive(uint8,bool).selector
} {
    bool flag0 = isDsaVTokenActive(market);
    f(e, args);
    assert isDsaVTokenActive(market) == flag0;
}

/// A position is scaled after its settlement market was turned off, and the market stays off
rule dsaFlagsKeptByOtherFunctionsSatisfy(
    env e, address long, address short, uint256 principal, uint256 amount, uint256 minOut, bytes data
) {
    address dsa = dsaOf(e.msg.sender, long, short);
    bool flag0 = isDsaVTokenActive(dsa);
    scalePosition(e, long, short, principal, amount, minOut, data);
    satisfy !flag0 && !isDsaVTokenActive(dsa) && dsa != 0 && activeOf(e.msg.sender, long, short);
}
