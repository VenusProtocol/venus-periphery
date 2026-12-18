import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager deactivation, for `deactivatePosition` and the two closes that end in it, and the valuation
 * getters anyone can call.
 *
 * The maximum leverage, ceiling division, treasury gross up and close amounts are any value: they do not decide what a
 * deactivation leaves or what a getter writes. Their arithmetic is in the RelativePositionManager math specs.
 */

methods {
    function RelativePositionManager._getMaxLeverage(address, address) internal returns (uint256) => NONDET;
    function RelativePositionManager.ceilDiv(uint256, uint256) internal returns (uint256) => NONDET;
    function RelativePositionManager._applyTreasuryGrossup(uint256, uint256) internal returns (uint256) => NONDET;
    function RelativePositionManager._getProportionalCloseAmounts(IRelativePositionManager.Position storage, uint256)
        internal returns (uint256, uint256, uint256, uint256, uint256) => NONDET;
}

// ---------------------------------------------------------------- deactivation

/// A position with short debt cannot be deactivated (RelativePositionManager.sol:1086)
rule deactivationNeedsNoDebt(env e, address long, address short) {
    // Scenario under test
    require coreDebtG[short][accountOf(e.msg.sender, long, short)] != 0;
    deactivatePosition@withrevert(e, long, short);
    assert lastReverted;
}

rule deactivationNeedsNoDebtSatisfy(env e, address long, address short) {
    uint256 debt0 = coreDebtG[short][accountOf(e.msg.sender, long, short)];
    uint256 principal0 = principalOf(e.msg.sender, long, short);
    deactivatePosition(e, long, short);
    satisfy debt0 == 0 && principal0 != 0;
}

/// Deactivation, alone or after a full close, ends with no short debt, the position inactive and its principal zero
/// (RelativePositionManager.sol:1086 to :1095)
rule deactivationClearsPosition(env e, method f, address long, address short) filtered { f -> isDeactivateCall(f) } {
    userCall(e, f, long, short);
    assert coreDebtG[short][accountOf(e.msg.sender, long, short)] == 0;
    assert !activeOf(e.msg.sender, long, short);
    assert principalOf(e.msg.sender, long, short) == 0;
}

rule deactivationClearsPositionSatisfy(env e, method f, address long, address short) filtered {
    f -> isDeactivateCall(f)
} {
    bool active0 = activeOf(e.msg.sender, long, short);
    uint256 principal0 = principalOf(e.msg.sender, long, short);
    userCall(e, f, long, short);
    satisfy active0 && principal0 != 0 && principalOf(e.msg.sender, long, short) == 0;
}

/// It redeems every long and settlement vToken the account holds (RelativePositionManager.sol:1100 to :1112)
rule deactivationRedeemsEverything(env e, method f, address long, address short) filtered { f -> isDeactivateCall(f) } {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    userCall(e, f, long, short);
    assert tokenBalanceG[long][account] == 0;
    assert tokenBalanceG[dsa][account] == 0;
}

rule deactivationRedeemsEverythingSatisfy(env e, method f, address long, address short) filtered {
    f -> isDeactivateCall(f)
} {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    uint256 long0 = tokenBalanceG[long][account];
    uint256 dsa0 = tokenBalanceG[dsa][account];
    userCall(e, f, long, short);
    satisfy dsa != long && long0 != 0 && dsa0 != 0;
}

/// All the long and settlement asset the markets pay for a deactivation reaches the caller. Holds at a treasury percent
/// of 0, the live value (RelativePositionManager.sol:1351)
rule deactivationPaysCaller(env e, address long, address short) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    address longAsset = coreUnderlyingG[long];
    address dsaAsset = coreUnderlyingG[dsa];
    mathint callerLong0 = tokenBalanceG[longAsset][e.msg.sender];
    mathint callerDsa0 = tokenBalanceG[dsaAsset][e.msg.sender];
    mathint marketLong0 = tokenBalanceG[longAsset][long];
    mathint marketDsa0 = tokenBalanceG[dsaAsset][dsa];
    deactivatePosition(e, long, short);
    assert tokenBalanceG[longAsset][e.msg.sender] - callerLong0 == marketLong0 - tokenBalanceG[longAsset][long];
    assert tokenBalanceG[dsaAsset][e.msg.sender] - callerDsa0 == marketDsa0 - tokenBalanceG[dsaAsset][dsa];
}

rule deactivationPaysCallerSatisfy(env e, address long, address short) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    uint256 callerLong0 = tokenBalanceG[coreUnderlyingG[long]][e.msg.sender];
    uint256 callerDsa0 = tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender];
    deactivatePosition(e, long, short);
    satisfy dsa != long && tokenBalanceG[coreUnderlyingG[long]][e.msg.sender] > callerLong0
        && tokenBalanceG[coreUnderlyingG[dsa]][e.msg.sender] > callerDsa0;
}

/// The account leaves the settlement market when it differs from the long market, and no market otherwise
/// (RelativePositionManager.sol:1110)
rule deactivationExitsDsaMarket(env e, address long, address short) {
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint exits0 = exitMarketCountG;
    deactivatePosition(e, long, short);
    assert dsa != long => !coreMemberG[account][dsa] && exitMarketCountG == exits0 + 1;
    assert dsa == long => exitMarketCountG == exits0;
}

rule deactivationExitsDsaMarketSatisfy(env e, address long, address short) {
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    bool member0 = coreMemberG[account][dsa];
    deactivatePosition(e, long, short);
    satisfy dsa != long && member0 && !coreMemberG[account][dsa];
}

// ---------------------------------------------------------------- valuations

/// The getters anyone can call may lower a position's stored principal and write nothing else of it. They move no
/// token, change no debt beyond the block's interest, and call into no account
/// (RelativePositionManager.sol:695 to :770)
rule gettersOnlyLowerPrincipal(
    env e, method f, calldataarg args, address user, address long, address short, address token, address who
) filtered { f -> isAccruingGetter(f) } {
    IRelativePositionManager.Position before = getPosition(user, long, short);
    uint256 balance0 = tokenBalanceG[token][who];
    uint256 debt0 = coreDebtG[token][who];
    mathint calls0 = enterCountG + exitCountG + exitMarketCountG + genericCallCountG;
    f(e, args);
    IRelativePositionManager.Position after = getPosition(user, long, short);
    assert after.suppliedPrincipalVTokens <= before.suppliedPrincipalVTokens;
    assert after.user == before.user && after.longVToken == before.longVToken
        && after.shortVToken == before.shortVToken && after.positionAccount == before.positionAccount
        && after.isActive == before.isActive && after.dsaIndex == before.dsaIndex && after.dsaVToken == before.dsaVToken
        && after.effectiveLeverage == before.effectiveLeverage && after.cycleId == before.cycleId;
    assert tokenBalanceG[token][who] == balance0 && coreDebtG[token][who] == debt0;
    assert enterCountG + exitCountG + exitMarketCountG + genericCallCountG == calls0;
}

rule gettersOnlyLowerPrincipalSatisfy(
    env e, method f, calldataarg args, address user, address long, address short
) filtered { f -> isAccruingGetter(f) } {
    uint256 principal0 = principalOf(user, long, short);
    f(e, args);
    satisfy principalOf(user, long, short) < principal0 && principalOf(user, long, short) != 0;
}

/// With one market for long and principal, every valuation first lowers stored principal to the account's vToken
/// balance if it is above it, and leaves it alone otherwise (RelativePositionManager.sol:1719)
rule valuationCapsPrincipal(env e, address user, address long, address short, bool ofPrincipal) {
    uint256 principal0 = principalOf(user, long, short);
    uint256 vTokens = tokenBalanceG[long][accountOf(user, long, short)];
    // Scenario under test: one market for both. The position's own market fields match the pair it is stored under
    // (RelativePositionManagerState.spec)
    require dsaOf(user, long, short) == long
        && currentContract.positions[user][long][short].longVToken == long;
    if (ofPrincipal) {
        getSuppliedPrincipalBalance(e, user, long, short);
    } else {
        getLongCollateralBalance(e, user, long, short);
    }
    assert principalOf(user, long, short) == (principal0 > vTokens ? vTokens : principal0);
}

/// vTokens were seized from the account
rule valuationCapsPrincipalSatisfy(env e, address user, address long, address short, bool ofPrincipal) {
    uint256 principal0 = principalOf(user, long, short);
    if (ofPrincipal) {
        getSuppliedPrincipalBalance(e, user, long, short);
    } else {
        getLongCollateralBalance(e, user, long, short);
    }
    satisfy dsaOf(user, long, short) == long && principalOf(user, long, short) < principal0
        && principalOf(user, long, short) != 0;
}

/// With different markets, long collateral is the account's whole long balance and principal its whole settlement
/// balance, and neither valuation writes the stored principal (RelativePositionManager.sol:1760, :1785)
rule valuationOfSeparateMarkets(env e, address user, address long, address short) {
    address account = accountOf(user, long, short);
    address dsa = dsaOf(user, long, short);
    uint256 principal0 = principalOf(user, long, short);
    // Scenario under test: two markets. The position's own market fields match the pair it is stored under
    // (RelativePositionManagerState.spec)
    require dsa != long && currentContract.positions[user][long][short].longVToken == long;
    uint256 longValue = getLongCollateralBalance(e, user, long, short);
    uint256 principalValue = getSuppliedPrincipalBalance(e, user, long, short);
    assert longValue == tokenBalanceG[long][account] * coreRateG[long] / 10^18;
    assert principalValue == tokenBalanceG[dsa][account] * coreRateG[dsa] / 10^18;
    assert principalOf(user, long, short) == principal0;
}

rule valuationOfSeparateMarketsSatisfy(env e, address user, address long, address short) {
    uint256 longValue = getLongCollateralBalance(e, user, long, short);
    uint256 principalValue = getSuppliedPrincipalBalance(e, user, long, short);
    satisfy dsaOf(user, long, short) != long && longValue != 0 && principalValue != 0 && longValue != principalValue;
}
