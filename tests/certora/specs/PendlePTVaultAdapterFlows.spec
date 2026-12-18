import "../helpers/PendlePTVaultAdapterSummary.spec";

/*
 * Pendle adapter: what a deposit, a withdrawal and a redemption at maturity move, for whom, and when they are allowed.
 *
 * The adapter may already hold any token or native BNB when a call starts. The Core market, the Pendle market and the
 * router are modelled in PendlePTVaultAdapterSummary.spec; tokens are plain ERC20s. The token a user pays in or takes
 * out is any token, the PT, the SY and the vToken included. The conf's `optimistic_fallback` is about the plain BNB
 * refund to the user only: it cannot enter the adapter again, because every user call holds the reentrancy lock
 * (`noReentry` below).
 */

methods {
    function paused() external returns (bool) envfree;
}

definition ptOf(address market) returns address = currentContract.markets[market].pt;
definition syOf(address market) returns address = currentContract.markets[market].sy;
definition ytOf(address market) returns address = currentContract.markets[market].yt;
definition vTokenOf(address market) returns address = currentContract.markets[market].vToken;
definition maturityOf(address market) returns uint256 = currentContract.markets[market].maturity;

definition isUserCall(method f) returns bool =
    f.selector == sig:deposit(
        address,uint256,PendlePTVaultAdapter.ApproxParams,PendlePTVaultAdapter.TokenInput,PendlePTVaultAdapter.LimitOrderData
    ).selector
    || f.selector == sig:depositNative(
        address,uint256,PendlePTVaultAdapter.ApproxParams,PendlePTVaultAdapter.TokenInput,PendlePTVaultAdapter.LimitOrderData
    ).selector
    || f.selector == sig:withdraw(
        address,uint256,PendlePTVaultAdapter.TokenOutput,PendlePTVaultAdapter.LimitOrderData
    ).selector
    || f.selector == sig:redeemAtMaturity(address,uint256,PendlePTVaultAdapter.TokenOutput).selector;

function flowSetup(env e, address market) {
    address pt = ptOf(market);
    address vToken = vTokenOf(market);
    // The adapter never calls itself, and the Pendle router and the Core market never call the adapter
    require e.msg.sender != currentContract && e.msg.sender != pendleRouter && e.msg.sender != vToken;
    // Registered tokens are the ones the Pendle market reports, and the vToken's underlying is the PT:
    // `configMatchesPendle` in PendlePTVaultAdapterAccess.spec
    require pt != 0 => pt == pendlePtG[market] && syOf(market) == pendleSyG[market] && coreUnderlyingG[vToken] == pt;
    // The Core market, the router and the adapter are different contracts
    require vToken != currentContract && vToken != pendleRouter;
    // A Core market is never its own underlying, and the PT and SY of a Pendle market are different contracts
    require vToken != pt && syOf(market) != pt;
    // No allowance to the router is left between calls: `noAllowanceIsLeft` below
    require tokenAllowanceG[routerInTokenG][currentContract][pendleRouter] == 0;
}

// ---------------------------------------------------------------- reentrancy lock

/// While one user call runs, all four user calls revert (PendlePTVaultAdapter.sol:139, :188, :237, :271)
rule noReentry(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    // Scenario under test: a user call is running (2 is the guard's entered value)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

/// With the lock open the call goes through and opens the lock again
rule noReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    f(e, args);
    satisfy currentContract._status == 1;
}

// ---------------------------------------------------------------- allowances

/// No call leaves an allowance behind: whatever the adapter approves for the router or a market is 0 again at the end
/// (PendlePTVaultAdapter.sol:420, :470, :513, :541)
rule noAllowanceIsLeft(env e, method f, calldataarg args, address token, address spender) filtered { f -> !f.isView } {
    // Holds before the first call, since a new adapter has approved nothing
    require tokenAllowanceG[token][currentContract][spender] == 0;
    f(e, args);
    assert tokenAllowanceG[token][currentContract][spender] == 0;
}

/// Only the four user calls approve anything, so the reachability check runs on them
rule noAllowanceIsLeftSatisfy(env e, method f, calldataarg args, address token) filtered { f -> isUserCall(f) } {
    uint256 routerHeld0 = tokenBalanceG[token][pendleRouter];
    f(e, args);
    satisfy tokenBalanceG[token][pendleRouter] != routerHeld0
        && tokenAllowanceG[token][currentContract][pendleRouter] == 0;
}

// ---------------------------------------------------------------- deposit

/// A token deposit goes through only for a registered market while the adapter is not paused
/// (PendlePTVaultAdapter.sol:139)
rule depositNeedsOpenMarket(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    bool paused0 = paused();
    address pt0 = ptOf(market);
    deposit(e, market, minPtOut, guess, input, limit);
    assert !paused0;
    assert pt0 != 0;
}

rule depositNeedsOpenMarketSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    bool paused0 = paused();
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy !paused0 && routerPtOutG != 0;
}

/// A token deposit goes through only for a nonzero amount of a named token, and only when all of it arrives
/// (PendlePTVaultAdapter.sol:140, :141, :157)
rule depositNeedsExactInput(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    deposit(e, market, minPtOut, guess, input, limit);
    assert input.netTokenIn != 0;
    assert input.tokenIn != 0;
    // Nothing was lost on the way in
    assert pullFeeG[input.tokenIn] == 0;
}

/// Another token does lose a part on transfer
rule depositNeedsExactInputSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address other;
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy input.netTokenIn > 1 && pullFeeG[other] != 0;
}

/// A token deposit buys PT from the market the user named, and has it sent to the adapter
/// (PendlePTVaultAdapter.sol:411)
rule depositBuysForTheAdapter(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    deposit(e, market, minPtOut, guess, input, limit);
    assert routerReceiverG == currentContract;
    assert routerSourceG == market;
}

rule depositBuysForTheAdapterSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy routerReceiverG == currentContract && routerSourceG == market && routerPtOutG != 0;
}

/// A token deposit asks the router for at least the user's minimum PT (PendlePTVaultAdapter.sol:414)
rule depositAsksForTheUsersMinimum(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    deposit(e, market, minPtOut, guess, input, limit);
    assert routerMinOutG == minPtOut;
}

rule depositAsksForTheUsersMinimumSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy routerMinOutG == minPtOut && minPtOut > 1 && routerPtOutG == minPtOut;
}

/// All PT that a token deposit gets goes into the Core market, and the vTokens minted for it go to the user, who is
/// told the exact nonzero number (PendlePTVaultAdapter.sol:162, :165, :460 to :468). Input the router left unspent is
/// part of it when the input is the PT itself
rule depositMintsAllPtToTheUser(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    address vToken = vTokenOf(market);
    uint256 marketPt0 = tokenBalanceG[pt][vToken];
    mathint minted0 = coreMintedG[vToken][e.msg.sender];

    uint256 returned = deposit(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[pt][vToken] - marketPt0
        == routerPtOutG + (input.tokenIn == pt ? input.netTokenIn - routerPulledG : 0);
    assert coreMintedG[vToken][e.msg.sender] - minted0 == to_mathint(returned);
    assert returned != 0;
}

/// The adapter already held PT, which stays out of the mint
rule depositMintsAllPtToTheUserSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    uint256 held0 = tokenBalanceG[pt][currentContract];
    uint256 marketPt0 = tokenBalanceG[pt][vTokenOf(market)];
    uint256 returned = deposit(e, market, minPtOut, guess, input, limit);
    satisfy held0 != 0 && returned != 0 && routerPtOutG != 0
        && tokenBalanceG[pt][vTokenOf(market)] == marketPt0 + routerPtOutG && input.tokenIn != pt;
}

/// A token deposit leaves every token balance of the adapter as it was and never lowers its BNB: nothing it already
/// held is used, no token of the user stays (PendlePTVaultAdapter.sol:169 to :171)
rule depositLeavesAdapterBalances(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 native0 = nativeBalances[currentContract];

    deposit(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[token][currentContract] == held0;
    // The router may have sent BNB, the adapter never sends any
    assert nativeBalances[currentContract] >= native0;
}

/// The adapter already held the SY, and the router left more of it
rule depositLeavesAdapterBalancesSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy token == syOf(market) && held0 != 0 && routerSyOutG != 0 && tokenBalanceG[token][currentContract] == held0;
}

/// A token deposit costs the user only the input the router spent, and gives them the SY the router left and the minted
/// vTokens. An input that is the PT itself is spent in full, since the unspent part is minted
/// (PendlePTVaultAdapter.sol:165 to :171)
rule depositReturnsTheRestToTheUser(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];

    uint256 minted = deposit(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[token][e.msg.sender] - user0
        == (token == syOf(market) ? routerSyOutG : 0)
        + (token == vTokenOf(market) ? minted : 0)
        - (token == input.tokenIn ? (token == ptOf(market) ? input.netTokenIn : routerPulledG) : 0);
}

/// The router spent only part of the input
rule depositReturnsTheRestToTheUserSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy token == input.tokenIn && token != ptOf(market) && token != syOf(market) && token != vTokenOf(market)
        && routerPulledG != 0 && tokenBalanceG[token][e.msg.sender] < user0
        && tokenBalanceG[token][e.msg.sender] > user0 - input.netTokenIn;
}

/// A token deposit changes no token balance, vTokens included, of anyone but the user, the adapter, the router and
/// the Core market
rule depositLeavesOtherAccounts(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    // Scenario under test: an account that takes no part in the deposit
    require other != e.msg.sender && other != currentContract && other != pendleRouter && other != vTokenOf(market);
    uint256 other0 = tokenBalanceG[token][other];
    deposit(e, market, minPtOut, guess, input, limit);
    assert tokenBalanceG[token][other] == other0;
}

/// Another account already held the same vToken
rule depositLeavesOtherAccountsSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    uint256 other0 = tokenBalanceG[token][other];
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    deposit(e, market, minPtOut, guess, input, limit);
    satisfy token == vTokenOf(market) && other != e.msg.sender && other0 != 0 && tokenBalanceG[token][other] == other0
        && tokenBalanceG[token][e.msg.sender] > user0;
}

// ---------------------------------------------------------------- depositNative

/// A BNB deposit goes through only for a registered market while the adapter is not paused
/// (PendlePTVaultAdapter.sol:187, :189)
rule nativeDepositNeedsOpenMarket(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    bool paused0 = paused();
    address pt0 = ptOf(market);
    depositNative(e, market, minPtOut, guess, input, limit);
    assert !paused0;
    assert pt0 != 0;
}

rule nativeDepositNeedsOpenMarketSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    bool paused0 = paused();
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy !paused0 && routerPtOutG != 0;
}

/// A BNB deposit goes through only when the named input is BNB and its amount is the nonzero value sent
/// (PendlePTVaultAdapter.sol:192, :193, :203)
rule nativeDepositNeedsExactInput(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    depositNative(e, market, minPtOut, guess, input, limit);
    assert e.msg.value != 0;
    assert input.netTokenIn == e.msg.value;
    assert input.tokenIn == 0;
}

rule nativeDepositNeedsExactInputSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy input.netTokenIn == e.msg.value && e.msg.value > 1;
}

/// A BNB deposit buys PT from the market the user named, and has it sent to the adapter (PendlePTVaultAdapter.sol:441)
rule nativeDepositBuysForTheAdapter(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    depositNative(e, market, minPtOut, guess, input, limit);
    assert routerReceiverG == currentContract;
    assert routerSourceG == market;
}

rule nativeDepositBuysForTheAdapterSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy routerReceiverG == currentContract && routerSourceG == market && routerPtOutG != 0;
}

/// A BNB deposit asks the router for at least the user's minimum PT (PendlePTVaultAdapter.sol:444)
rule nativeDepositAsksForTheUsersMinimum(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    depositNative(e, market, minPtOut, guess, input, limit);
    assert routerMinOutG == minPtOut;
}

rule nativeDepositAsksForTheUsersMinimumSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy routerMinOutG == minPtOut && minPtOut > 1 && routerPtOutG == minPtOut;
}

/// All PT that a BNB deposit gets goes into the Core market, and the vTokens minted for it go to the user, who is
/// told the exact nonzero number (PendlePTVaultAdapter.sol:208, :211, :460 to :468)
rule nativeDepositMintsAllPtToTheUser(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    address vToken = vTokenOf(market);
    uint256 marketPt0 = tokenBalanceG[pt][vToken];
    mathint minted0 = coreMintedG[vToken][e.msg.sender];

    uint256 returned = depositNative(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[pt][vToken] - marketPt0 == to_mathint(routerPtOutG);
    assert coreMintedG[vToken][e.msg.sender] - minted0 == to_mathint(returned);
    assert returned != 0;
}

/// The adapter already held PT, which stays out of the mint
rule nativeDepositMintsAllPtToTheUserSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    uint256 held0 = tokenBalanceG[pt][currentContract];
    uint256 marketPt0 = tokenBalanceG[pt][vTokenOf(market)];
    uint256 returned = depositNative(e, market, minPtOut, guess, input, limit);
    satisfy held0 != 0 && returned != 0 && routerPtOutG != 0
        && tokenBalanceG[pt][vTokenOf(market)] == marketPt0 + routerPtOutG;
}

/// A BNB deposit leaves every token balance and the BNB balance of the adapter as they were: nothing it already held is
/// used, nothing of the user's stays (PendlePTVaultAdapter.sol:215 to :219)
rule nativeDepositLeavesAdapterBalances(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 native0 = nativeBalances[currentContract];

    depositNative(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[token][currentContract] == held0;
    // All BNB that came back went out again
    assert nativeBalances[currentContract] == native0;
}

/// The adapter already held the SY, and the router left more of it
rule nativeDepositLeavesAdapterBalancesSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy token == syOf(market) && held0 != 0 && routerSyOutG != 0 && routerNativeOutG != 0
        && tokenBalanceG[token][currentContract] == held0;
}

/// A BNB deposit gives the user the SY and the BNB the router left and the minted vTokens, and takes no token from them
/// (PendlePTVaultAdapter.sol:211 to :219)
rule nativeDepositReturnsTheRestToTheUser(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    uint256 native0 = nativeBalances[e.msg.sender];

    uint256 minted = depositNative(e, market, minPtOut, guess, input, limit);

    assert tokenBalanceG[token][e.msg.sender] - user0
        == (token == syOf(market) ? routerSyOutG : 0)
        + (token == vTokenOf(market) ? minted : 0);
    assert nativeBalances[e.msg.sender] == native0 - e.msg.value + routerNativeOutG;
}

/// The router left both SY and BNB
rule nativeDepositReturnsTheRestToTheUserSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    uint256 native0 = nativeBalances[e.msg.sender];
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy token == syOf(market) && tokenBalanceG[token][e.msg.sender] > user0 && routerNativeOutG != 0
        && nativeBalances[e.msg.sender] > native0 - e.msg.value;
}

/// A BNB deposit changes no token balance, vTokens included, of anyone but the user, the adapter, the router and the
/// Core market
rule nativeDepositLeavesOtherAccounts(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    // Scenario under test: an account that takes no part in the deposit
    require other != e.msg.sender && other != currentContract && other != pendleRouter && other != vTokenOf(market);
    uint256 other0 = tokenBalanceG[token][other];
    depositNative(e, market, minPtOut, guess, input, limit);
    assert tokenBalanceG[token][other] == other0;
}

/// Another account already held the same vToken
rule nativeDepositLeavesOtherAccountsSatisfy(
    env e, address market, uint256 minPtOut, PendlePTVaultAdapter.ApproxParams guess,
    PendlePTVaultAdapter.TokenInput input, PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    uint256 other0 = tokenBalanceG[token][other];
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    depositNative(e, market, minPtOut, guess, input, limit);
    satisfy token == vTokenOf(market) && other != e.msg.sender && other0 != 0 && tokenBalanceG[token][other] == other0
        && tokenBalanceG[token][e.msg.sender] > user0;
}

// ---------------------------------------------------------------- withdraw

/// A withdrawal goes through only for a registered market, while not paused, before the PT matures, and for
/// a nonzero number of vTokens (PendlePTVaultAdapter.sol:236, :238, :239, :242)
rule withdrawOnlyBeforeMaturity(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    bool paused0 = paused();
    address pt0 = ptOf(market);
    uint256 maturity0 = maturityOf(market);
    withdraw(e, market, vTokens, output, limit);
    assert !paused0;
    assert pt0 != 0;
    assert e.block.timestamp < maturity0;
    assert vTokens != 0;
}

/// The last second before maturity
rule withdrawOnlyBeforeMaturitySatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    withdraw(e, market, vTokens, output, limit);
    satisfy e.block.timestamp + 1 == to_mathint(maturityOf(market)) && routerPulledG != 0;
}

/// A withdrawal hands the router exactly the PT its own redeem paid, on the market the user named, with the user as the
/// receiver of the output (PendlePTVaultAdapter.sol:251, :505)
rule withdrawSellsForTheUser(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    uint256 marketPt0 = tokenBalanceG[pt][vTokenOf(market)];
    withdraw(e, market, vTokens, output, limit);
    assert routerReceiverG == e.msg.sender;
    assert routerSourceG == market;
    assert to_mathint(routerPtInG) == marketPt0 - tokenBalanceG[pt][vTokenOf(market)];
}

/// The adapter already held PT, which stays out of the sale
rule withdrawSellsForTheUserSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[ptOf(market)][currentContract];
    withdraw(e, market, vTokens, output, limit);
    satisfy held0 != 0 && routerPtInG != 0 && routerPaidG != 0 && routerReceiverG == e.msg.sender;
}

/// A withdrawal asks the router for the user's output token and at least the user's minimum of it
/// (PendlePTVaultAdapter.sol:505 to :511)
rule withdrawAsksForTheUsersMinimum(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    withdraw(e, market, vTokens, output, limit);
    assert routerMinOutG == output.minTokenOut;
    assert routerAskedTokenG == output.tokenOut;
}

rule withdrawAsksForTheUsersMinimumSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit
) {
    flowSetup(e, market);
    withdraw(e, market, vTokens, output, limit);
    satisfy routerMinOutG == output.minTokenOut && output.minTokenOut > 1 && output.tokenOut != 0
        && routerPaidG == output.minTokenOut;
}

/// A withdrawal leaves every token and BNB balance of the adapter as it was (PendlePTVaultAdapter.sol:258)
rule withdrawLeavesAdapterBalances(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 native0 = nativeBalances[currentContract];
    withdraw(e, market, vTokens, output, limit);
    assert tokenBalanceG[token][currentContract] == held0;
    assert nativeBalances[currentContract] == native0;
}

/// The adapter already held PT, and the router left a part of the new PT
rule withdrawLeavesAdapterBalancesSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    withdraw(e, market, vTokens, output, limit);
    satisfy token == ptOf(market) && held0 != 0 && routerPulledG != 0 && routerPulledG < routerPtInG
        && tokenBalanceG[token][currentContract] == held0;
}

/// A withdrawal burns exactly the named vTokens of the user, and gives the user the output and the PT the router did
/// not take (PendlePTVaultAdapter.sol:250 to :258)
rule withdrawPaysTheUser(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    address vToken = vTokenOf(market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    uint256 marketPt0 = tokenBalanceG[pt][vToken];

    withdraw(e, market, vTokens, output, limit);

    mathint redeemed = marketPt0 - tokenBalanceG[pt][vToken];
    assert tokenBalanceG[token][e.msg.sender] - user0
        == (token == routerOutTokenG ? routerPaidG : 0)
        + (token == pt ? redeemed - routerPulledG : 0)
        - (token == vToken ? vTokens : 0);
}

/// Output in another token, and some PT left over
rule withdrawPaysTheUserSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    withdraw(e, market, vTokens, output, limit);
    satisfy token == ptOf(market) && routerOutTokenG != token && routerPaidG != 0 && routerPulledG != 0
        && tokenBalanceG[token][e.msg.sender] > user0;
}

/// A withdrawal changes no token balance, vTokens included, of anyone but the user, the adapter, the router and the
/// Core market. Holds at a treasury percent of 0, the live value
rule withdrawLeavesOtherAccounts(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    // Scenario under test: an account that takes no part in the call
    require other != e.msg.sender && other != currentContract && other != pendleRouter && other != vTokenOf(market);
    uint256 other0 = tokenBalanceG[token][other];
    withdraw(e, market, vTokens, output, limit);
    assert tokenBalanceG[token][other] == other0;
}

/// Another account already held the same vToken
rule withdrawLeavesOtherAccountsSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    PendlePTVaultAdapter.LimitOrderData limit,
    address token, address other
) {
    flowSetup(e, market);
    uint256 other0 = tokenBalanceG[token][other];
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    withdraw(e, market, vTokens, output, limit);
    satisfy token == vTokenOf(market) && other != e.msg.sender && other0 != 0 && tokenBalanceG[token][other] == other0
        && tokenBalanceG[token][e.msg.sender] < user0;
}

// ---------------------------------------------------------------- redeemAtMaturity

/// A redemption at maturity goes through only for a registered market, while not paused, from the second the PT
/// matures on, and for a nonzero number of vTokens (PendlePTVaultAdapter.sol:270, :272, :273, :276)
rule redeemOnlyFromMaturity(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    bool paused0 = paused();
    address pt0 = ptOf(market);
    uint256 maturity0 = maturityOf(market);
    redeemAtMaturity(e, market, vTokens, output);
    assert !paused0;
    assert pt0 != 0;
    assert e.block.timestamp >= maturity0;
    assert vTokens != 0;
}

/// The first second of maturity
rule redeemOnlyFromMaturitySatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    flowSetup(e, market);
    redeemAtMaturity(e, market, vTokens, output);
    satisfy e.block.timestamp == maturityOf(market) && routerPulledG != 0;
}

/// A redemption at maturity hands the router exactly the PT its own redeem paid, for the YT of the market the user
/// named, with the user as the receiver of the output (PendlePTVaultAdapter.sol:286, :534)
rule redeemSellsForTheUser(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    uint256 marketPt0 = tokenBalanceG[pt][vTokenOf(market)];
    redeemAtMaturity(e, market, vTokens, output);
    assert routerReceiverG == e.msg.sender;
    assert routerSourceG == ytOf(market);
    assert to_mathint(routerPtInG) == marketPt0 - tokenBalanceG[pt][vTokenOf(market)];
}

/// The adapter already held PT, which stays out of the sale
rule redeemSellsForTheUserSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[ptOf(market)][currentContract];
    redeemAtMaturity(e, market, vTokens, output);
    satisfy held0 != 0 && routerPtInG != 0 && routerPaidG != 0 && routerReceiverG == e.msg.sender;
}

/// A redemption at maturity asks the router for the user's output token and at least the user's minimum of it
/// (PendlePTVaultAdapter.sol:534 to :539)
rule redeemAsksForTheUsersMinimum(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    redeemAtMaturity(e, market, vTokens, output);
    assert routerMinOutG == output.minTokenOut;
    assert routerAskedTokenG == output.tokenOut;
}

rule redeemAsksForTheUsersMinimumSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output
) {
    flowSetup(e, market);
    redeemAtMaturity(e, market, vTokens, output);
    satisfy routerMinOutG == output.minTokenOut && output.minTokenOut > 1 && output.tokenOut != 0
        && routerPaidG == output.minTokenOut;
}

/// A redemption at maturity leaves every token and BNB balance of the adapter as it was (PendlePTVaultAdapter.sol:293)
rule redeemLeavesAdapterBalances(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 native0 = nativeBalances[currentContract];
    redeemAtMaturity(e, market, vTokens, output);
    assert tokenBalanceG[token][currentContract] == held0;
    assert nativeBalances[currentContract] == native0;
}

/// The adapter already held PT, and the router left a part of the new PT
rule redeemLeavesAdapterBalancesSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token
) {
    flowSetup(e, market);
    uint256 held0 = tokenBalanceG[token][currentContract];
    redeemAtMaturity(e, market, vTokens, output);
    satisfy token == ptOf(market) && held0 != 0 && routerPulledG != 0 && routerPulledG < routerPtInG
        && tokenBalanceG[token][currentContract] == held0;
}

/// A redemption at maturity burns exactly the named vTokens of the user, and gives the user the output and the PT the
/// router did not take (PendlePTVaultAdapter.sol:285 to :293)
rule redeemPaysTheUser(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token
) {
    flowSetup(e, market);
    address pt = ptOf(market);
    address vToken = vTokenOf(market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    uint256 marketPt0 = tokenBalanceG[pt][vToken];

    redeemAtMaturity(e, market, vTokens, output);

    mathint redeemed = marketPt0 - tokenBalanceG[pt][vToken];
    assert tokenBalanceG[token][e.msg.sender] - user0
        == (token == routerOutTokenG ? routerPaidG : 0)
        + (token == pt ? redeemed - routerPulledG : 0)
        - (token == vToken ? vTokens : 0);
}

/// Output in another token, and some PT left over
rule redeemPaysTheUserSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token
) {
    flowSetup(e, market);
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    redeemAtMaturity(e, market, vTokens, output);
    satisfy token == ptOf(market) && routerOutTokenG != token && routerPaidG != 0 && routerPulledG != 0
        && tokenBalanceG[token][e.msg.sender] > user0;
}

/// A redemption at maturity changes no token balance, vTokens included, of anyone but the user, the adapter, the
/// router and the Core market. Holds at a treasury percent of 0, the live value
rule redeemLeavesOtherAccounts(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token, address other
) {
    flowSetup(e, market);
    // Scenario under test: an account that takes no part in the call
    require other != e.msg.sender && other != currentContract && other != pendleRouter && other != vTokenOf(market);
    uint256 other0 = tokenBalanceG[token][other];
    redeemAtMaturity(e, market, vTokens, output);
    assert tokenBalanceG[token][other] == other0;
}

/// Another account already held the same vToken
rule redeemLeavesOtherAccountsSatisfy(
    env e, address market, uint256 vTokens, PendlePTVaultAdapter.TokenOutput output,
    address token, address other
) {
    flowSetup(e, market);
    uint256 other0 = tokenBalanceG[token][other];
    uint256 user0 = tokenBalanceG[token][e.msg.sender];
    redeemAtMaturity(e, market, vTokens, output);
    satisfy token == vTokenOf(market) && other != e.msg.sender && other0 != 0 && tokenBalanceG[token][other] == other0
        && tokenBalanceG[token][e.msg.sender] < user0;
}
