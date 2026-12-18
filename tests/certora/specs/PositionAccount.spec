import "../helpers/CoreChecks.spec";

/*
 * PositionAccount: who may call it, what `initialize` sets, that its owner and markets never change, who its delegates
 * are, what it forwards to LeverageStrategiesManager, and where dust goes.
 *
 * A clone runs this code on its own storage, so the rules take the contract in any storage state.
 * LeverageStrategiesManager is replaced by a recorder of the arguments it gets. A target of `genericCalls` may change any other contract and any
 * balance; a call back into the account is one of the calls the rules here already cover.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function RELATIVE_POSITION_MANAGER() external returns (address) envfree;
    function LEVERAGE_MANAGER() external returns (address) envfree;
    function owner() external returns (address) envfree;
    function longVToken() external returns (address) envfree;
    function shortVToken() external returns (address) envfree;

    function _.updateDelegate(address delegate, bool approved) external with (env e)
        => updateDelegateAt(calledContract, e.msg.sender, delegate, approved) expect void;
    function _.exitMarket(address vToken) external with (env e)
        => exitMarketAt(calledContract, e.msg.sender, vToken) expect uint256;
    function _.enterLeverage(
        address collateral, uint256 seed, address borrowed, uint256 amount, uint256 minOut, bytes
    ) external with (env e)
        => leverageCall(calledContract, e.msg.sender, 1, collateral, seed, borrowed, amount, minOut) expect void;
    function _.exitLeverage(
        address collateral, uint256 redeemed, address borrowed, uint256 amount, uint256 minOut, bytes
    ) external with (env e)
        => leverageCall(calledContract, e.msg.sender, 2, collateral, redeemed, borrowed, amount, minOut) expect void;
    function _.exitSingleAssetLeverage(address market, uint256 amount) external with (env e)
        => leverageCall(calledContract, e.msg.sender, 3, market, 0, market, amount, 0) expect void;

    unresolved external in PositionAccount._ => DISPATCH [] default HAVOC_ECF;
}

/// Comptroller => account => delegate
ghost mapping(address => mapping(address => mapping(address => bool))) delegateAtG;
ghost mathint exitCallsG;
ghost address exitAtG;
ghost address exitedByG;
ghost address exitedMarketG;
ghost uint256 exitCodeG;

ghost mathint leverageCallsG;
ghost address leverageAtG;
ghost address leverageFromG;
ghost mathint leverageKindG;
ghost address leverageCollateralG;
ghost uint256 leverageSeedOrRedeemG;
ghost address leverageBorrowedG;
ghost uint256 leverageAmountG;
ghost uint256 leverageMinOutG;

function updateDelegateAt(address comptroller, address account, address delegate, bool approved) {
    coreMayFail();
    delegateAtG[comptroller][account][delegate] = approved;
}

function exitMarketAt(address comptroller, address account, address vToken) returns uint256 {
    uint256 code;
    coreMayFail();
    exitCallsG = exitCallsG + 1;
    exitAtG = comptroller;
    exitedByG = account;
    exitedMarketG = vToken;
    exitCodeG = code;
    return code;
}

function leverageCall(
    address target, address from, mathint kind, address collateral, uint256 seedOrRedeem, address borrowed,
    uint256 amount, uint256 minOut
) {
    coreMayFail();
    leverageCallsG = leverageCallsG + 1;
    leverageAtG = target;
    leverageFromG = from;
    leverageKindG = kind;
    leverageCollateralG = collateral;
    leverageSeedOrRedeemG = seedOrRedeem;
    leverageBorrowedG = borrowed;
    leverageAmountG = amount;
    leverageMinOutG = minOut;
}

definition isInitialize(method f) returns bool = f.selector == sig:initialize(address,address,address).selector;

definition isGenericCalls(method f) returns bool = f.selector == sig:genericCalls(address[],bytes[]).selector;

// ---------------------------------------------------------------- who may call

/// Every function that can write, except `initialize`, reverts for any caller but the manager (PositionAccount.sol:120)
rule onlyManagerMayCall(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && !f.isView && !isInitialize(f)
} {
    address manager = RELATIVE_POSITION_MANAGER();
    f@withrevert(e, args);
    assert e.msg.sender != manager => lastReverted;
}

rule onlyManagerMayCallSatisfy(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && !f.isView && !isInitialize(f)
} {
    address manager = RELATIVE_POSITION_MANAGER();
    f@withrevert(e, args);
    satisfy !lastReverted && e.msg.sender == manager;
}

// ---------------------------------------------------------------- initialize

/// `initialize` stores the owner and both markets, none of them zero, and makes both managers delegates of the account
/// in the comptroller (PositionAccount.sol:161)
rule initializeSetsFieldsAndDelegates(env e, address user, address longMarket, address shortMarket) {
    initialize(e, user, longMarket, shortMarket);
    assert owner() == user && longVToken() == longMarket && shortVToken() == shortMarket;
    assert user != 0 && longMarket != 0 && shortMarket != 0;
    assert delegateAtG[COMPTROLLER()][currentContract][RELATIVE_POSITION_MANAGER()];
    assert delegateAtG[COMPTROLLER()][currentContract][LEVERAGE_MANAGER()];
}

rule initializeSetsFieldsAndDelegatesSatisfy(env e, address user, address longMarket, address shortMarket) {
    bool delegated = delegateAtG[COMPTROLLER()][currentContract][RELATIVE_POSITION_MANAGER()];
    initialize(e, user, longMarket, shortMarket);
    satisfy !delegated && longMarket != shortMarket && RELATIVE_POSITION_MANAGER() != LEVERAGE_MANAGER();
}

/// No call makes an address other than the two managers a delegate of the account, or changes a delegation of any other
/// account, and no function but `initialize` changes a delegation at all (PositionAccount.sol:171, :172).
/// `genericCalls` is not among the functions checked: governance chooses its targets and calldata, so it can call
/// `updateDelegate` as the account with any delegate.
rule onlyManagersBecomeDelegates(
    env e, method f, calldataarg args, address comptroller, address account, address delegate
) filtered { f -> f.contract == currentContract && !isGenericCalls(f) } {
    bool delegated0 = delegateAtG[comptroller][account][delegate];
    f(e, args);
    bool managerOfThisAccount = comptroller == COMPTROLLER() && account == currentContract
        && (delegate == RELATIVE_POSITION_MANAGER() || delegate == LEVERAGE_MANAGER());
    assert !isInitialize(f) || !managerOfThisAccount => delegateAtG[comptroller][account][delegate] == delegated0;
}

/// Another address is a delegate of another account, and not of this one
rule onlyManagersBecomeDelegatesSatisfy(env e, method f, calldataarg args, address account, address delegate)
    filtered { f -> f.contract == currentContract && !f.isView && !isGenericCalls(f) }
{
    f(e, args);
    satisfy delegate != RELATIVE_POSITION_MANAGER() && delegate != LEVERAGE_MANAGER()
        && !delegateAtG[COMPTROLLER()][currentContract][delegate]
        && account != currentContract && delegateAtG[COMPTROLLER()][account][delegate];
}

/// After one `initialize`, another one reverts whoever calls it
rule initializeRunsOnce(env e1, env e2, address u1, address l1, address s1, address u2, address l2, address s2) {
    initialize(e1, u1, l1, s1);
    // Every later transaction finds the clone's code in place (cloned before it is initialized)
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, u2, l2, s2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e, address u, address l, address s) {
    uint8 version = currentContract._initialized;
    initialize(e, u, l, s);
    satisfy version == 0 && currentContract._initialized != 0;
}

/// Once the account is initialized, no function changes its owner or either market
rule fieldsNeverChange(env e, method f, calldataarg args) filtered { f -> f.contract == currentContract } {
    address owner0 = owner();
    address long0 = longVToken();
    address short0 = shortVToken();
    // Scenario under test: the manager initializes the clone in the transaction that deploys it
    require currentContract._initialized != 0 && !currentContract._initializing;
    // The clone has code
    require nativeCodesize[currentContract] != 0;
    f@withrevert(e, args);
    assert owner() == owner0 && longVToken() == long0 && shortVToken() == short0;
}

rule fieldsNeverChangeSatisfy(env e, method f, calldataarg args) filtered {
    f -> f.contract == currentContract && !isInitialize(f)
} {
    // Scenario under test: the account is initialized
    require currentContract._initialized != 0;
    f(e, args);
    satisfy owner() != 0 && longVToken() != shortVToken();
}

// ---------------------------------------------------------------- forwarded calls

/// `enterLeverage` makes one call to LeverageStrategiesManager, as the account, with the same amounts and markets
/// (PositionAccount.sol:187)
rule enterLeverageForwards(
    env e, address collateral, uint256 seed, address borrowed, uint256 amount, uint256 minOut, bytes data
) {
    mathint calls0 = leverageCallsG;
    enterLeverage(e, collateral, seed, borrowed, amount, minOut, data);
    assert leverageCallsG == calls0 + 1 && leverageKindG == 1;
    assert leverageAtG == LEVERAGE_MANAGER() && leverageFromG == currentContract;
    assert leverageCollateralG == collateral && leverageBorrowedG == borrowed;
    assert leverageSeedOrRedeemG == seed && leverageAmountG == amount && leverageMinOutG == minOut;
}

rule enterLeverageForwardsSatisfy(
    env e, address collateral, uint256 seed, address borrowed, uint256 amount, uint256 minOut, bytes data
) {
    enterLeverage(e, collateral, seed, borrowed, amount, minOut, data);
    satisfy collateral != borrowed && amount != 0 && minOut != 0 && amount != minOut;
}

/// Same for `exitLeverage`
rule exitLeverageForwards(
    env e, address collateral, uint256 redeemed, address borrowed, uint256 amount, uint256 minOut, bytes data
) {
    mathint calls0 = leverageCallsG;
    exitLeverage(e, collateral, redeemed, borrowed, amount, minOut, data);
    assert leverageCallsG == calls0 + 1 && leverageKindG == 2;
    assert leverageAtG == LEVERAGE_MANAGER() && leverageFromG == currentContract;
    assert leverageCollateralG == collateral && leverageBorrowedG == borrowed;
    assert leverageSeedOrRedeemG == redeemed && leverageAmountG == amount && leverageMinOutG == minOut;
}

rule exitLeverageForwardsSatisfy(
    env e, address collateral, uint256 redeemed, address borrowed, uint256 amount, uint256 minOut, bytes data
) {
    exitLeverage(e, collateral, redeemed, borrowed, amount, minOut, data);
    satisfy collateral != borrowed && redeemed != 0 && amount != 0 && redeemed != amount;
}

/// Same for `exitSingleAssetLeverage`
rule exitSingleAssetLeverageForwards(env e, address market, uint256 amount) {
    mathint calls0 = leverageCallsG;
    exitSingleAssetLeverage(e, market, amount);
    assert leverageCallsG == calls0 + 1 && leverageKindG == 3;
    assert leverageAtG == LEVERAGE_MANAGER() && leverageFromG == currentContract;
    assert leverageCollateralG == market && leverageAmountG == amount;
}

rule exitSingleAssetLeverageForwardsSatisfy(env e, address market, uint256 amount) {
    exitSingleAssetLeverage(e, market, amount);
    satisfy market != 0 && amount != 0;
}

/// `exitMarket` exits the named market for the account and reverts when the comptroller refuses
rule exitMarketNeedsSuccess(env e, address vToken) {
    mathint calls0 = exitCallsG;
    exitMarket(e, vToken);
    assert exitCallsG == calls0 + 1 && exitAtG == COMPTROLLER();
    assert exitedByG == currentContract && exitedMarketG == vToken;
    assert exitCodeG == 0;
}

rule exitMarketNeedsSuccessSatisfy(env e, address vToken) {
    exitMarket(e, vToken);
    satisfy vToken != 0 && vToken != longVToken();
}

// ---------------------------------------------------------------- dust

/// `transferDustToOwner` sends the account's whole balance of the token to its owner and moves nothing else
/// (PositionAccount.sol:287)
rule dustGoesToOwner(env e, address token, address anyToken, address anyHolder) {
    address to = owner();
    // The owner called the manager before this account existed
    require to != currentContract;
    uint256 held = tokenBalanceG[token][currentContract];
    uint256 owned = tokenBalanceG[token][to];
    uint256 other = tokenBalanceG[anyToken][anyHolder];
    transferDustToOwner(e, token);
    assert tokenBalanceG[token][currentContract] == 0;
    assert tokenBalanceG[token][to] == owned + held;
    assert anyToken != token || (anyHolder != to && anyHolder != currentContract)
        => tokenBalanceG[anyToken][anyHolder] == other;
}

rule dustGoesToOwnerSatisfy(env e, address token) {
    uint256 held = tokenBalanceG[token][currentContract];
    transferDustToOwner(e, token);
    satisfy held != 0 && owner() != currentContract && tokenBalanceG[token][owner()] > held;
}
