import "../helpers/NativeSummary.spec";
import "../helpers/SwapHelperSummary.spec";

using VbnbModel as vbnbModel;

/*
 * SwapRouter: who it acts for, the output floor, the debt cap, what it keeps, the allowances it leaves, its reentrancy
 * lock, that `initialize` runs once, who can send it BNB, and the sweeps.
 *
 * The router's own code, `receive` included, runs as deployed. The markets, vBNB, WBNB and tokens are the models in
 * CoreSummary.spec, NativeSummary.spec and TokenSummary.spec. The swap pays any amount of one token, any token, to the
 * router or reverts (SwapHelperSummary.spec). The router may already hold any token or BNB when a call starts.
 *
 * The route is any calldata. Calldata for another SwapHelper function does nothing: the router is neither SwapHelper's
 * owner, pending owner nor SwapHelper itself, so it is rejected there or only reads.
 */

methods {
    function owner() external returns (address) envfree;
    function WRAPPED_NATIVE() external returns (address) envfree;

    // The router makes both calls only on addresses it knows to be WBNB and vBNB
    // (SwapRouter.sol:511 to :513, :549 to :552)
    function _.withdraw(uint256) external => DISPATCHER(true);
    function _.repayBorrowBehalf(address) external => DISPATCHER(true);

    unresolved external in SwapRouter.swapAndSupply(address, address, uint256, uint256, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
    unresolved external in SwapRouter.swapNativeAndSupply(address, uint256, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
    unresolved external in SwapRouter.swapAndRepay(address, address, uint256, uint256, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
    unresolved external in SwapRouter.swapNativeAndRepay(address, uint256, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
    unresolved external in SwapRouter.swapAndRepayFull(address, address, uint256, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
    unresolved external in SwapRouter.swapNativeAndRepayFull(address, bytes)
        => DISPATCH [SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)] default NONDET;
}

definition isSupply(method f) returns bool =
    f.selector == sig:swapAndSupply(address,address,uint256,uint256,bytes).selector
    || f.selector == sig:swapNativeAndSupply(address,uint256,bytes).selector;

definition isFullRepay(method f) returns bool =
    f.selector == sig:swapAndRepayFull(address,address,uint256,bytes).selector
    || f.selector == sig:swapNativeAndRepayFull(address,bytes).selector;

definition isRepay(method f) returns bool =
    f.selector == sig:swapAndRepay(address,address,uint256,uint256,bytes).selector
    || f.selector == sig:swapNativeAndRepay(address,uint256,bytes).selector
    || isFullRepay(f);

definition isNative(method f) returns bool =
    f.selector == sig:swapNativeAndSupply(address,uint256,bytes).selector
    || f.selector == sig:swapNativeAndRepay(address,uint256,bytes).selector
    || f.selector == sig:swapNativeAndRepayFull(address,bytes).selector;

/// The six user entry points with named arguments. The BNB forms ignore `tokenIn` and `amountIn`, the full repay forms
/// ignore `minOut`.
function userCall(env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data) {
    if (f.selector == sig:swapAndSupply(address,address,uint256,uint256,bytes).selector) {
        swapAndSupply(e, vToken, tokenIn, amountIn, minOut, data);
    } else if (f.selector == sig:swapNativeAndSupply(address,uint256,bytes).selector) {
        swapNativeAndSupply(e, vToken, minOut, data);
    } else if (f.selector == sig:swapAndRepay(address,address,uint256,uint256,bytes).selector) {
        swapAndRepay(e, vToken, tokenIn, amountIn, minOut, data);
    } else if (f.selector == sig:swapNativeAndRepay(address,uint256,bytes).selector) {
        swapNativeAndRepay(e, vToken, minOut, data);
    } else if (f.selector == sig:swapAndRepayFull(address,address,uint256,bytes).selector) {
        swapAndRepayFull(e, vToken, tokenIn, amountIn, data);
    } else {
        swapNativeAndRepayFull(e, vToken, data);
    }
}

/// Token the market takes: WBNB for vBNB, the underlying for every other market
function marketToken(address vToken) returns address {
    return vToken == vbnbModel ? wbnbModel : coreUnderlyingG[vToken];
}

/// Token the caller pays with
function inputToken(method f, address tokenIn) returns address {
    return isNative(f) ? wbnbModel : tokenIn;
}

function inputAmount(env e, method f, uint256 amountIn) returns mathint {
    return isNative(f) ? to_mathint(e.msg.value) : to_mathint(amountIn);
}

/// After a call: what it had to supply or repay with, the swap's payout or the input itself when no swap was needed
function outputAmount(env e, method f, address vToken, address tokenIn, uint256 amountIn) returns mathint {
    return inputToken(f, tokenIn) == marketToken(vToken) ? inputAmount(e, f, amountIn) : to_mathint(swapOutG);
}

function routerSetup(env e, address vToken) {
    // The caller is a user: none of these contracts ever calls the router's entry points
    require e.msg.sender != currentContract && e.msg.sender != swapHelperModel;
    require e.msg.sender != wbnbModel && e.msg.sender != vbnbModel && e.msg.sender != vToken;
    // Only vTokens are listed, and the router, SwapHelper and WBNB are not vTokens
    require vToken != currentContract && vToken != swapHelperModel && vToken != wbnbModel;
    // A market is never its own underlying
    require coreUnderlyingG[vToken] != vToken;
}

// ---------------------------------------------------------------- initialize

/// After one `initialize`, another one reverts whoever calls it (SwapRouter.sol:127)
rule initializeRunsOnce(env e1, env e2) {
    initialize(e1);
    // Every later transaction finds the proxy's code in place (the proxy initializes itself in its constructor)
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e) {
    uint8 version = currentContract._initialized;
    initialize(e);
    satisfy version == 0 && currentContract._initialized != 0;
}

// ---------------------------------------------------------------- reentrancy lock

/// While one swap function runs, all six revert (SwapRouter.sol:166, :202, :243, :283, :326, :361)
rule noReentry(env e, method f, calldataarg args) filtered { f -> isSupply(f) || isRepay(f) } {
    // Scenario under test: a swap function is running (2 is the guard's entered value)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

/// With the lock open the call goes through and opens the lock again
rule noReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isSupply(f) || isRepay(f) } {
    f(e, args);
    satisfy currentContract._status == 1;
}

// ---------------------------------------------------------------- acts only for the caller

/// No entry point changes a token balance, BNB balance or debt of anyone but the caller. The contracts the funds pass
/// through are named in the asserts. The caller's debt can change only in the named market (SwapRouter.sol:446, :478,
/// :524, :529, :552, :557, :567)
rule userCallTouchesOnlyTheCaller(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data,
    address anyToken, address anyMarket, address anyone
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    uint256 held0 = tokenBalanceG[anyToken][anyone];
    uint256 native0 = nativeBalances[anyone];
    uint256 debt0 = coreDebtG[anyMarket][anyone];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    assert anyone != e.msg.sender && anyone != currentContract && anyone != swapHelperModel && anyone != vToken
        => tokenBalanceG[anyToken][anyone] == held0;
    assert anyone != e.msg.sender && anyone != currentContract && anyone != wbnbModel && anyone != vbnbModel
        => nativeBalances[anyone] == native0;
    assert anyone != e.msg.sender || anyMarket != vToken || isSupply(f) => coreDebtG[anyMarket][anyone] == debt0;
}

/// Runs for a caller that never approved the router as a Core delegate, for vBNB and for another market. BNB paid
/// in for vBNB needs no swap.
rule userCallTouchesOnlyTheCallerVbnbSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    // Scenario under test: no delegation
    require !coreDelegateG[e.msg.sender][currentContract];
    mathint swaps0 = swapCountG;
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken == vbnbModel && (isNative(f) || swapCountG == swaps0 + 1);
}

rule userCallTouchesOnlyTheCallerOtherSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    // Scenario under test: no delegation
    require !coreDelegateG[e.msg.sender][currentContract];
    mathint swaps0 = swapCountG;
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && swapCountG == swaps0 + 1 && swapOutG != 0;
}

/// Every vToken a supply mints ends with the caller, vBNB included, and the market gets the whole output
/// (SwapRouter.sol:511 to :529)
rule supplyMintsEverythingToTheCaller(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) } {
    routerSetup(e, vToken);
    // Scenario under test: the caller does not pay in the market's own vToken, so only the mint moves that balance
    require inputToken(f, tokenIn) != vToken;
    address token = marketToken(vToken);
    uint256 vTokens0 = tokenBalanceG[vToken][e.msg.sender];
    mathint minted0 = coreMintedG[vToken][e.msg.sender] + coreMintedG[vToken][currentContract];
    uint256 cash0 = vToken == vbnbModel ? nativeBalances[vbnbModel] : tokenBalanceG[token][vToken];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    uint256 cash1 = vToken == vbnbModel ? nativeBalances[vbnbModel] : tokenBalanceG[token][vToken];
    assert tokenBalanceG[vToken][e.msg.sender] - vTokens0
        == coreMintedG[vToken][e.msg.sender] + coreMintedG[vToken][currentContract] - minted0;
    assert cash1 - cash0 == outputAmount(e, f, vToken, tokenIn, amountIn);
}

/// vTokens are minted, for vBNB and for another market
rule supplyMintsEverythingToTheCallerVbnbSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) } {
    routerSetup(e, vToken);
    uint256 vTokens0 = tokenBalanceG[vToken][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken == vbnbModel && tokenBalanceG[vToken][e.msg.sender] > vTokens0;
}

rule supplyMintsEverythingToTheCallerOtherSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) } {
    routerSetup(e, vToken);
    uint256 vTokens0 = tokenBalanceG[vToken][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && tokenBalanceG[vToken][e.msg.sender] > vTokens0;
}

// ---------------------------------------------------------------- repay

/// A repay lowers the caller's debt by the output, capped at the debt (SwapRouter.sol:547 to :557)
rule repayLowersTheCallersDebtByTheOutput(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    mathint output = outputAmount(e, f, vToken, tokenIn, amountIn);
    assert debt0 - coreDebtG[vToken][e.msg.sender] == (output > debt0 ? debt0 : output);
}

/// A repay of nonzero debt, for vBNB and for another market
rule repayLowersTheCallersDebtByTheOutputVbnbSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken == vbnbModel && to_mathint(coreDebtG[vToken][e.msg.sender]) < debt0;
}

rule repayLowersTheCallersDebtByTheOutputOtherSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && to_mathint(coreDebtG[vToken][e.msg.sender]) < debt0;
}

/// Output above the debt goes back to the caller in the market's token, WBNB for vBNB (SwapRouter.sol:563 to :567)
rule repayReturnsTheExcessToTheCaller(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    address token = marketToken(vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];
    mathint held0 = tokenBalanceG[token][e.msg.sender];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    mathint output = outputAmount(e, f, vToken, tokenIn, amountIn);
    mathint paid = !isNative(f) && tokenIn == token ? to_mathint(amountIn) : 0;
    assert tokenBalanceG[token][e.msg.sender] == held0 - paid + (output > debt0 ? output - debt0 : 0);
}

/// Nonzero excess, for vBNB and for another market
rule repayReturnsTheExcessToTheCallerVbnbSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    mathint held0 = tokenBalanceG[marketToken(vToken)][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken == vbnbModel && to_mathint(tokenBalanceG[marketToken(vToken)][e.msg.sender]) > held0;
}

rule repayReturnsTheExcessToTheCallerOtherSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isRepay(f) } {
    routerSetup(e, vToken);
    mathint held0 = tokenBalanceG[marketToken(vToken)][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && to_mathint(tokenBalanceG[marketToken(vToken)][e.msg.sender]) > held0;
}

/// A full repay goes through only when the output covers the caller's whole debt, and it leaves no debt
/// (SwapRouter.sol:340, :375)
rule fullRepayClearsTheDebt(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isFullRepay(f) } {
    routerSetup(e, vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    assert outputAmount(e, f, vToken, tokenIn, amountIn) >= debt0;
    assert coreDebtG[vToken][e.msg.sender] == 0;
}

/// The swap covers the debt with nothing to spare
rule fullRepayClearsTheDebtSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isFullRepay(f) } {
    routerSetup(e, vToken);
    mathint debt0 = coreDebtG[vToken][e.msg.sender];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy inputToken(f, tokenIn) != marketToken(vToken) && debt0 != 0 && to_mathint(swapOutG) == debt0;
}

// ---------------------------------------------------------------- market check and output floor

/// Every entry point goes through only for a market the Core comptroller lists (SwapRouter.sol:416 to :418)
rule userCallNeedsListedMarket(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    assert vToken != 0 && coreListedG[vToken];
}

rule userCallNeedsListedMarketSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    mathint swaps0 = swapCountG;
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy swapCountG == swaps0 + 1 && vToken != vbnbModel;
}

/// The output is nonzero, in the market's token, and at least the caller's minimum; a swap runs exactly when the input
/// is another token (SwapRouter.sol:470 to :493)
rule outputMeetsTheMinimum(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    mathint swaps0 = swapCountG;
    bool needsSwap = inputToken(f, tokenIn) != marketToken(vToken);

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    mathint output = outputAmount(e, f, vToken, tokenIn, amountIn);
    assert swapCountG == swaps0 + (needsSwap ? 1 : 0);
    assert needsSwap => swapOutTokenG == marketToken(vToken);
    assert output > 0;
    assert !isFullRepay(f) => output >= to_mathint(minOut);
}

/// The minimum is met with nothing to spare, after a swap and without one
rule outputMeetsTheMinimumSwapSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    mathint output = outputAmount(e, f, vToken, tokenIn, amountIn);
    satisfy inputToken(f, tokenIn) != marketToken(vToken) && minOut != 0 && output == to_mathint(minOut);
}

rule outputMeetsTheMinimumNoSwapSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    mathint output = outputAmount(e, f, vToken, tokenIn, amountIn);
    satisfy inputToken(f, tokenIn) == marketToken(vToken) && minOut != 0 && output == to_mathint(minOut);
}

// ---------------------------------------------------------------- keeps nothing

/// Every entry point leaves the router's balance of every token and its BNB exactly as they were, when the swap pays
/// out one token. Unused input sent back next to the output would stay in the router (SwapRouter.sol:488)
rule routerBalancesAreUnchanged(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data, address anyToken
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    uint256 held0 = tokenBalanceG[anyToken][currentContract];
    uint256 native0 = nativeBalances[currentContract];

    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);

    assert tokenBalanceG[anyToken][currentContract] == held0;
    assert nativeBalances[currentContract] == native0;
}

/// The router already held BNB and the market's token. BNB paid in for vBNB needs no swap.
rule routerBalancesAreUnchangedVbnbSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    uint256 held0 = tokenBalanceG[marketToken(vToken)][currentContract];
    uint256 native0 = nativeBalances[currentContract];
    mathint swaps0 = swapCountG;
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken == vbnbModel && (isNative(f) || swapCountG == swaps0 + 1) && held0 != 0 && native0 != 0;
}

rule routerBalancesAreUnchangedOtherSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    uint256 held0 = tokenBalanceG[marketToken(vToken)][currentContract];
    uint256 native0 = nativeBalances[currentContract];
    mathint swaps0 = swapCountG;
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && swapCountG == swaps0 + 1 && held0 != 0 && native0 != 0;
}

/// No call leaves an allowance behind: the market takes exactly what the router approves for it
/// (SwapRouter.sol:528, :529, :556, :557)
rule noAllowanceIsLeft(env e, method f, calldataarg args, address token, address spender) filtered { f -> !f.isView } {
    // Holds before the first call, since a new router has approved nothing
    require tokenAllowanceG[token][currentContract][spender] == 0;
    f(e, args);
    // No real token has 2^256 - 1 units, and a market holds at least what it just took. An allowance of exactly that
    // size counts as unlimited and is not used up
    require tokenBalanceG[token][spender] != max_uint256;
    assert tokenAllowanceG[token][currentContract][spender] == 0;
}

/// A market other than vBNB took a nonzero amount through its allowance
rule noAllowanceIsLeftSatisfy(
    env e, method f, address vToken, address tokenIn, uint256 amountIn, uint256 minOut, bytes data
) filtered { f -> isSupply(f) || isRepay(f) } {
    routerSetup(e, vToken);
    address token = marketToken(vToken);
    uint256 cash0 = tokenBalanceG[token][vToken];
    userCall(e, f, vToken, tokenIn, amountIn, minOut, data);
    satisfy vToken != vbnbModel && tokenBalanceG[token][vToken] > cash0
        && tokenAllowanceG[token][currentContract][vToken] == 0;
}

// ---------------------------------------------------------------- BNB sender and sweeps

/// A plain BNB transfer reverts unless it comes from WBNB (SwapRouter.sol:138)
rule bnbAcceptedOnlyFromWbnb(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && f.isFallback
} {
    f@withrevert(e, args);
    bool reverted = lastReverted;
    assert e.msg.sender != WRAPPED_NATIVE() => reverted;
}

rule bnbAcceptedOnlyFromWbnbSatisfy(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && f.isFallback
} {
    f@withrevert(e, args);
    satisfy !lastReverted && e.msg.value != 0;
}

/// Only the owner can sweep a token, and the router's whole balance goes to the owner (SwapRouter.sol:389)
rule sweepTokenPaysOnlyTheOwner(env e, address token, address anyToken, address anyone) {
    address owner = owner();
    // The owner is the Normal Timelock, not the router
    require owner != currentContract;
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 balance0 = tokenBalanceG[anyToken][anyone];

    sweepToken(e, token);

    assert e.msg.sender == owner;
    assert tokenBalanceG[anyToken][anyone] == balance0
        + (anyToken != token ? 0 : anyone == owner ? held0 : anyone == currentContract ? -held0 : 0);
}

rule sweepTokenPaysOnlyTheOwnerSatisfy(env e, address token) {
    uint256 held0 = tokenBalanceG[token][currentContract];
    sweepToken(e, token);
    satisfy held0 != 0 && tokenBalanceG[token][currentContract] == 0;
}

/// Only the owner can sweep BNB, and the router's whole balance goes to the owner (SwapRouter.sol:402)
rule sweepNativePaysOnlyTheOwner(env e, address anyone) {
    address owner = owner();
    // The owner is the Normal Timelock, not the router
    require owner != currentContract;
    uint256 held0 = nativeBalances[currentContract];
    uint256 balance0 = nativeBalances[anyone];

    sweepNative(e);

    assert e.msg.sender == owner;
    assert nativeBalances[anyone] == balance0 + (anyone == owner ? held0 : anyone == currentContract ? -held0 : 0);
}

rule sweepNativePaysOnlyTheOwnerSatisfy(env e) {
    uint256 held0 = nativeBalances[currentContract];
    sweepNative(e);
    satisfy held0 != 0 && nativeBalances[currentContract] == 0;
}
