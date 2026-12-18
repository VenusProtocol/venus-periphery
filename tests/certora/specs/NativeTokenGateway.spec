import "../helpers/NativeSummary.spec";

/*
 * NativeTokenGateway: who it acts for, where the BNB goes, what it keeps, and the sweeps.
 *
 * The gateway's own code, `receive` included, runs as deployed. The market, WBNB and tokens are the models in
 * CoreSummary.spec, NativeSummary.spec and TokenSummary.spec: the market may revert, return an error code, or pay and
 * charge as Core does. The gateway may already hold any token or BNB when a call starts.
 * A BNB payment to a caller moves the value or fails; `optimistic_fallback` (conf) takes the receiver's own code to
 * change nothing here, and every gateway call that moves funds is `nonReentrant`.
 */

methods {
    function owner() external returns (address) envfree;
    function wNativeToken() external returns (address) envfree;
    function vWNativeToken() external returns (address) envfree;

    // The gateway calls it only on the linked WBNB
    function _.withdraw(uint256) external => DISPATCHER(true);
}

definition wrapsBnb(method f) returns bool =
    f.selector == sig:wrapAndSupply(address).selector || f.selector == sig:wrapAndRepay().selector;

definition isUserCall(method f) returns bool =
    wrapsBnb(f)
    || f.selector == sig:redeemUnderlyingAndUnwrap(uint256).selector
    || f.selector == sig:redeemAndUnwrap(uint256).selector
    || f.selector == sig:borrowAndUnwrap(uint256).selector;

function gatewaySetup(env e) {
    address vToken = vWNativeToken();
    // The constructor reads the wrapped token from the market (NativeTokenGateway.sol:53)
    require coreUnderlyingG[vToken] == wbnbModel;
    // The market is a vToken, not the gateway or WBNB
    require vToken != currentContract && vToken != wbnbModel;
    // The caller is a user: none of these contracts ever calls the gateway's entry points
    require e.msg.sender != currentContract && e.msg.sender != wbnbModel && e.msg.sender != vToken;
}

// ---------------------------------------------------------------- lock

/// While a user call runs, all five user calls revert, so nothing the gateway pays or calls can enter one again
/// (NativeTokenGateway.sol:74, :97, :108, :119, :136)
rule noReentry(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    // Scenario under test: a user call is running (2 is the guard's entered value)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

/// With the lock open the call runs, and leaves it open
rule noReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    gatewaySetup(e);
    uint256 status0 = currentContract._status;
    f(e, args);
    satisfy status0 == 1 && currentContract._status == 1;
}

// ---------------------------------------------------------------- acts only for the caller

/// No user call changes a token balance, BNB balance or debt of anyone but the caller. The contracts the funds pass
/// through are named in the asserts; `wrapAndSupply` may also give vTokens to the minter it names. For the redeems this
/// holds at a treasury percent of 0, the live value (NativeTokenGateway.sol:122, :144, :208, :211)
rule userCallTouchesOnlyTheCaller(
    env e, method f, calldataarg args, address minter, address anyToken, address anyMarket, address anyone
) filtered { f -> isUserCall(f) } {
    gatewaySetup(e);
    uint256 held0 = tokenBalanceG[anyToken][anyone];
    uint256 native0 = nativeBalances[anyone];
    uint256 debt0 = coreDebtG[anyMarket][anyone];
    bool isSupply = f.selector == sig:wrapAndSupply(address).selector;

    if (isSupply) {
        wrapAndSupply(e, minter);
    } else {
        f(e, args);
    }

    assert anyone != e.msg.sender && anyone != currentContract && anyone != vWNativeToken()
        && !(isSupply && anyone == minter && anyToken == vWNativeToken())
        => tokenBalanceG[anyToken][anyone] == held0;
    assert anyone != e.msg.sender && anyone != currentContract && anyone != wbnbModel
        => nativeBalances[anyone] == native0;
    assert anyone != e.msg.sender || anyMarket != vWNativeToken() || isSupply => coreDebtG[anyMarket][anyone] == debt0;
}

/// BNB moves between WBNB and the caller
rule userCallTouchesOnlyTheCallerSatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    gatewaySetup(e);
    uint256 backing0 = nativeBalances[wbnbModel];
    f(e, args);
    satisfy nativeBalances[wbnbModel] != backing0;
}

/// A redeem pays the caller, in BNB, exactly what the market paid out, at a treasury percent of 0, the live value
/// (NativeTokenGateway.sol:215 to :219). The token form burns exactly the vTokens the caller named.
rule redeemPaysTheCaller(env e, bool underlyingForm, uint256 amount) {
    gatewaySetup(e);
    address vToken = vWNativeToken();
    mathint native0 = nativeBalances[e.msg.sender];
    mathint cash0 = tokenBalanceG[wbnbModel][vToken];
    mathint vTokens0 = tokenBalanceG[vToken][e.msg.sender];

    if (underlyingForm) {
        redeemUnderlyingAndUnwrap(e, amount);
    } else {
        redeemAndUnwrap(e, amount);
    }

    assert nativeBalances[e.msg.sender] - native0 == cash0 - tokenBalanceG[wbnbModel][vToken];
    assert !underlyingForm => vTokens0 - tokenBalanceG[vToken][e.msg.sender] == to_mathint(amount);
}

/// Both forms pay a nonzero amount
rule redeemPaysTheCallerUnderlyingSatisfy(env e, bool underlyingForm, uint256 amount) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    if (underlyingForm) {
        redeemUnderlyingAndUnwrap(e, amount);
    } else {
        redeemAndUnwrap(e, amount);
    }
    satisfy underlyingForm && to_mathint(nativeBalances[e.msg.sender]) > native0;
}

rule redeemPaysTheCallerVTokensSatisfy(env e, bool underlyingForm, uint256 amount) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    if (underlyingForm) {
        redeemUnderlyingAndUnwrap(e, amount);
    } else {
        redeemAndUnwrap(e, amount);
    }
    satisfy !underlyingForm && to_mathint(nativeBalances[e.msg.sender]) > native0;
}

/// The underlying form pays the caller the amount named: exactly that at a treasury percent of 0, never more at any
/// other (NativeTokenGateway.sol:98, :209)
rule redeemUnderlyingPaysTheAmountNamed(env e, uint256 amount) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    redeemUnderlyingAndUnwrap(e, amount);
    mathint paid = nativeBalances[e.msg.sender] - native0;
    assert coreTreasuryPercentG == 0 => paid == to_mathint(amount);
    assert paid <= to_mathint(amount);
}

/// The treasury percent is 0 and the vTokens burned are not the same number as the amount paid
rule redeemUnderlyingPaysTheAmountNamedSatisfy(env e, uint256 amount) {
    gatewaySetup(e);
    address vToken = vWNativeToken();
    mathint native0 = nativeBalances[e.msg.sender];
    mathint vTokens0 = tokenBalanceG[vToken][e.msg.sender];
    redeemUnderlyingAndUnwrap(e, amount);
    satisfy coreTreasuryPercentG == 0 && amount != 0 && nativeBalances[e.msg.sender] - native0 == to_mathint(amount)
        && vTokens0 - tokenBalanceG[vToken][e.msg.sender] != to_mathint(amount);
}

/// A borrow pays the caller exactly the amount in BNB and adds exactly that to the caller's debt
/// (NativeTokenGateway.sol:122 to :126)
rule borrowPaysTheCaller(env e, uint256 amount) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    mathint debt0 = coreDebtG[vWNativeToken()][e.msg.sender];

    borrowAndUnwrap(e, amount);

    assert nativeBalances[e.msg.sender] - native0 == to_mathint(amount);
    assert coreDebtG[vWNativeToken()][e.msg.sender] - debt0 == to_mathint(amount);
}

rule borrowPaysTheCallerSatisfy(env e, uint256 amount) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    borrowAndUnwrap(e, amount);
    satisfy to_mathint(nativeBalances[e.msg.sender]) > native0;
}

/// A repay costs the caller exactly the debt it clears: BNB above the debt comes back
/// (NativeTokenGateway.sol:144 to :157)
rule repayReturnsTheExcess(env e) {
    gatewaySetup(e);
    mathint native0 = nativeBalances[e.msg.sender];
    mathint debt0 = coreDebtG[vWNativeToken()][e.msg.sender];

    wrapAndRepay(e);

    mathint repaid = to_mathint(e.msg.value) > debt0 ? debt0 : to_mathint(e.msg.value);
    assert debt0 - coreDebtG[vWNativeToken()][e.msg.sender] == repaid;
    assert native0 - nativeBalances[e.msg.sender] == repaid;
}

/// A full repay with excess, and a partial one
rule repayReturnsTheExcessExcessSatisfy(env e) {
    gatewaySetup(e);
    mathint debt0 = coreDebtG[vWNativeToken()][e.msg.sender];
    wrapAndRepay(e);
    satisfy debt0 != 0 && to_mathint(e.msg.value) > debt0;
}

rule repayReturnsTheExcessPartialSatisfy(env e) {
    gatewaySetup(e);
    mathint debt0 = coreDebtG[vWNativeToken()][e.msg.sender];
    wrapAndRepay(e);
    satisfy to_mathint(e.msg.value) < debt0;
}

/// `wrapAndSupply` supplies the whole value sent, and every vToken minted goes to the nonzero minter named
/// (NativeTokenGateway.sol:75 to :83)
rule wrapAndSupplyMintsForTheMinter(env e, address minter, address anyone) {
    gatewaySetup(e);
    address vToken = vWNativeToken();
    mathint cash0 = tokenBalanceG[wbnbModel][vToken];
    mathint minted0 = coreMintedG[vToken][anyone];

    wrapAndSupply(e, minter);

    assert minter != 0;
    assert tokenBalanceG[wbnbModel][vToken] - cash0 == to_mathint(e.msg.value);
    assert anyone != minter => coreMintedG[vToken][anyone] == minted0;
}

/// The minter is someone else and receives vTokens
rule wrapAndSupplyMintsForTheMinterSatisfy(env e, address minter) {
    gatewaySetup(e);
    uint256 vTokens0 = tokenBalanceG[vWNativeToken()][minter];
    wrapAndSupply(e, minter);
    satisfy minter != e.msg.sender && tokenBalanceG[vWNativeToken()][minter] > vTokens0;
}

// ---------------------------------------------------------------- keeps nothing

/// Every user call leaves the gateway's balance of every token and its BNB exactly as they were
rule gatewayBalancesAreUnchanged(
    env e, method f, calldataarg args, address minter, address anyToken
) filtered { f -> isUserCall(f) } {
    gatewaySetup(e);
    // Scenario under test: the caller does not name the gateway itself as the minter
    require minter != currentContract;
    uint256 held0 = tokenBalanceG[anyToken][currentContract];
    uint256 native0 = nativeBalances[currentContract];

    if (f.selector == sig:wrapAndSupply(address).selector) {
        wrapAndSupply(e, minter);
    } else {
        f(e, args);
    }

    assert tokenBalanceG[anyToken][currentContract] == held0;
    assert nativeBalances[currentContract] == native0;
}

/// The gateway already held BNB and WBNB
rule gatewayBalancesAreUnchangedSatisfy(env e, method f, calldataarg args) filtered { f -> isUserCall(f) } {
    gatewaySetup(e);
    uint256 held0 = tokenBalanceG[wbnbModel][currentContract];
    uint256 native0 = nativeBalances[currentContract];
    uint256 backing0 = nativeBalances[wbnbModel];
    f(e, args);
    satisfy held0 != 0 && native0 != 0 && nativeBalances[wbnbModel] != backing0;
}

/// After a supply or a repay the market has no WBNB allowance left from the gateway (NativeTokenGateway.sol:86, :148)
rule marketAllowanceEndsAtZero(env e, method f, calldataarg args) filtered { f -> wrapsBnb(f) } {
    gatewaySetup(e);
    f(e, args);
    assert tokenAllowanceG[wbnbModel][currentContract][vWNativeToken()] == 0;
}

/// The market had an allowance when the call started
rule marketAllowanceEndsAtZeroSatisfy(env e, method f, calldataarg args) filtered { f -> wrapsBnb(f) } {
    gatewaySetup(e);
    uint256 allowance0 = tokenAllowanceG[wbnbModel][currentContract][vWNativeToken()];
    f(e, args);
    satisfy allowance0 != 0 && tokenAllowanceG[wbnbModel][currentContract][vWNativeToken()] == 0;
}

// ---------------------------------------------------------------- sweeps

/// Only the owner can sweep a token, and the gateway's whole balance goes to the owner (NativeTokenGateway.sol:183)
rule sweepTokenPaysOnlyTheOwner(env e, address token, address anyToken, address anyone) {
    address owner = owner();
    // The owner is the Normal Timelock, not the gateway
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

/// Only the owner can sweep BNB, and the gateway's whole balance goes to the owner (NativeTokenGateway.sol:167)
rule sweepNativePaysOnlyTheOwner(env e, address anyone) {
    address owner = owner();
    // The owner is the Normal Timelock, not the gateway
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
