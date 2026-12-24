import "AcmSummary.spec";
import "CoreChecks.spec";
import "SwapHelperSummary.spec";

/*
 * Everything RelativePositionManager calls: Core pool, tokens and SwapHelper (shared models), plus the clones and the
 * PositionAccount calls modelled here.
 *
 * - A clone address is any nonzero function of implementation and salt. Deploying at an address already used reverts,
 *   as CREATE2 does. No rule relies on two salts giving two addresses.
 * - An account takes calls from the manager only, can be initialized once, keeps its owner and markets afterwards, and
 *   sends dust only to its owner, as checked on the real code in PositionAccount.spec.
 * - A leverage call may fail, or leave any value in: the account's vTokens of the collateral market, its debt in the
 *   borrowed market, and the two underlying balances of the account, the markets, SwapHelper and
 *   LeverageStrategiesManager. It touches no other holder. The account may become a member of the borrowed market, as
 *   Core does on a first borrow. The arguments are recorded.
 * - `genericCalls` may leave any token balance and any debt.
 * - The manager's own swap is a raw call with calldata the user chose. It reaches SwapHelper's `multicall`, or changes
 *   nothing: every other SwapHelper function that writes rejects callers other than its owner and itself.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function LEVERAGE_MANAGER() external returns (address) envfree;
    function POSITION_ACCOUNT_IMPLEMENTATION() external returns (address) envfree;
    function isPositionAccountImplementationLocked() external returns (bool) envfree;
    function proportionalCloseTolerance() external returns (uint256) envfree;
    function dsaVTokenIndexCounter() external returns (uint8) envfree;
    function dsaVTokens(uint8) external returns (address) envfree;
    function isDsaVTokenActive(address) external returns (bool) envfree;
    function getPosition(address, address, address) external
        returns (IRelativePositionManager.Position memory) envfree;
    function isPartiallyPaused() external returns (bool) envfree;
    function isCompletelyPaused() external returns (bool) envfree;

    function _.vBNB() external => vBNBG expect address;
    function _.swapHelper() external => swapHelperModel expect address;
    function _.oracle() external => coreOracleG expect address;
    function _.getUnderlyingPrice(address vToken) external => corePriceG[vToken] expect uint256;

    function ClonesUpgradeable.cloneDeterministic(address implementation, bytes32 salt) internal returns (address)
        => cloneDeploy(implementation, salt);
    function ClonesUpgradeable.predictDeterministicAddress(address implementation, bytes32 salt, address) internal
        returns (address) => cloneAddressG(implementation, salt);

    function _.initialize(address owner, address longVToken, address shortVToken) external
        => accountInitialize(calledContract, owner, longVToken, shortVToken) expect void;
    function _.enterLeverage(
        address collateral, uint256 seed, address borrowed, uint256 amount, uint256 minOut, bytes
    ) external with (env e)
        => accountEnter(calledContract, e.msg.sender, collateral, seed, borrowed, amount, minOut) expect void;
    function _.exitLeverage(
        address collateral, uint256 redeemed, address borrowed, uint256 amount, uint256 minOut, bytes
    ) external with (env e)
        => accountExit(calledContract, e.msg.sender, false, collateral, redeemed, borrowed, amount, minOut) expect void;
    function _.exitSingleAssetLeverage(address market, uint256 amount) external with (env e)
        => accountExit(calledContract, e.msg.sender, true, market, 0, market, amount, 0) expect void;
    function _.exitMarket(address vToken) external with (env e)
        => accountExitMarket(calledContract, e.msg.sender, vToken) expect void;
    function _.transferDustToOwner(address token) external with (env e)
        => accountDust(calledContract, e.msg.sender, token) expect void;
    function _.genericCalls(address[], bytes[]) external with (env e)
        => accountGeneric(calledContract, e.msg.sender) expect void;

    unresolved external in RelativePositionManager._ => DISPATCH [
        SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)
    ] default NONDET;
}

persistent ghost address vBNBG;
persistent ghost address coreOracleG;
persistent ghost mapping(address => uint256) corePriceG;

// ---------------------------------------------------------------- clones and account fields

persistent ghost cloneAddressG(address, bytes32) returns address {
    axiom forall address i. forall bytes32 s. cloneAddressG(i, s) != 0;
}

ghost mapping(address => bool) cloneDeployedG {
    init_state axiom forall address a. !cloneDeployedG[a];
}
/// Implementation and salt each clone was deployed with
ghost mapping(address => address) cloneImplementationG;
ghost mapping(address => bytes32) cloneSaltG;

ghost mapping(address => address) accountOwnerG {
    init_state axiom forall address a. accountOwnerG[a] == 0;
}
ghost mapping(address => address) accountLongG;
ghost mapping(address => address) accountShortG;

function cloneDeploy(address implementation, bytes32 salt) returns address {
    address account = cloneAddressG(implementation, salt);
    if (cloneDeployedG[account]) {
        revert();
    }
    // A CREATE2 address is never that of a contract that already exists
    require account != currentContract && account != swapHelperModel && account != currentContract.LEVERAGE_MANAGER;
    cloneDeployedG[account] = true;
    cloneImplementationG[account] = implementation;
    cloneSaltG[account] = salt;
    return account;
}

function accountInitialize(address account, address owner, address longVToken, address shortVToken) {
    if (accountOwnerG[account] != 0 || owner == 0 || longVToken == 0 || shortVToken == 0) {
        revert();
    }
    accountOwnerG[account] = owner;
    accountLongG[account] = longVToken;
    accountShortG[account] = shortVToken;
    coreDelegateG[account][currentContract] = true;
    coreDelegateG[account][currentContract.LEVERAGE_MANAGER] = true;
}

// ---------------------------------------------------------------- account calls

ghost mathint enterCountG;
ghost address enterAccountG;
ghost address enterCollateralG;
ghost uint256 enterSeedG;
ghost address enterBorrowedG;
ghost uint256 enterAmountG;
ghost uint256 enterMinOutG;

/// Exit calls so far, and the arguments of each by its position in the sequence
ghost mathint exitCountG;
ghost mapping(mathint => bool) exitSingleAssetG;
ghost mapping(mathint => address) exitAccountG;
ghost mapping(mathint => address) exitCollateralG;
ghost mapping(mathint => uint256) exitRedeemG;
ghost mapping(mathint => address) exitBorrowedG;
ghost mapping(mathint => uint256) exitAmountG;
ghost mapping(mathint => uint256) exitMinOutG;
/// Sum of the repay amounts asked for
ghost mathint exitAmountSumG;

ghost mathint exitMarketCountG;
ghost mathint genericCallCountG;

function accountEntry(address caller) {
    bool fails;
    if (fails || caller != currentContract) {
        revert();
    }
}

function anyBalance(address token, address holder) {
    uint256 value;
    tokenBalanceG[token][holder] = value;
}

function accountMoved(address account, address collateral, address borrowed) {
    uint256 debt;
    bool entered;
    address manager = currentContract.LEVERAGE_MANAGER;
    anyBalance(collateral, account);
    coreDebtG[borrowed][account] = debt;
    if (entered) {
        coreMemberG[account][borrowed] = true;
    }
    anyBalance(coreUnderlyingG[collateral], account);
    anyBalance(coreUnderlyingG[collateral], collateral);
    anyBalance(coreUnderlyingG[collateral], swapHelperModel);
    anyBalance(coreUnderlyingG[collateral], manager);
    anyBalance(coreUnderlyingG[borrowed], account);
    anyBalance(coreUnderlyingG[borrowed], borrowed);
    anyBalance(coreUnderlyingG[borrowed], swapHelperModel);
    anyBalance(coreUnderlyingG[borrowed], manager);
    coreMoved(collateral);
    coreMoved(borrowed);
}

function accountEnter(
    address account, address caller, address collateral, uint256 seed, address borrowed, uint256 amount, uint256 minOut
) {
    accountEntry(caller);
    enterCountG = enterCountG + 1;
    enterAccountG = account;
    enterCollateralG = collateral;
    enterSeedG = seed;
    enterBorrowedG = borrowed;
    enterAmountG = amount;
    enterMinOutG = minOut;
    coreMemberG[account][collateral] = true;
    accountMoved(account, collateral, borrowed);
}

function accountExit(
    address account, address caller, bool singleAsset, address collateral, uint256 redeemed, address borrowed,
    uint256 amount, uint256 minOut
) {
    accountEntry(caller);
    exitSingleAssetG[exitCountG] = singleAsset;
    exitAccountG[exitCountG] = account;
    exitCollateralG[exitCountG] = collateral;
    exitRedeemG[exitCountG] = redeemed;
    exitBorrowedG[exitCountG] = borrowed;
    exitAmountG[exitCountG] = amount;
    exitMinOutG[exitCountG] = minOut;
    exitAmountSumG = exitAmountSumG + amount;
    exitCountG = exitCountG + 1;
    accountMoved(account, collateral, borrowed);
}

function accountExitMarket(address account, address caller, address vToken) {
    accountEntry(caller);
    exitMarketCountG = exitMarketCountG + 1;
    coreMemberG[account][vToken] = false;
}

function accountDust(address account, address caller, address token) {
    accountEntry(caller);
    if (tokenBalanceG[token][account] != 0) {
        tokenTransfer(token, account, accountOwnerG[account], tokenBalanceG[token][account]);
    }
}

function accountGeneric(address account, address caller) {
    accountEntry(caller);
    genericCallCountG = genericCallCountG + 1;
    havoc tokenBalanceG;
    havoc coreDebtG;
}

// ---------------------------------------------------------------- functions by kind

/// Functions a position owner calls. All of them act on the position of `msg.sender` for the two markets passed.
definition isUserCall(method f) returns bool =
    isOpenCall(f) || isCloseCall(f) || isDeactivateCall(f)
    || f.selector == sig:supplyPrincipal(address,address,uint256).selector
    || f.selector == sig:withdrawPrincipal(address,address,uint256).selector;

definition isOpenCall(method f) returns bool =
    f.selector == sig:activateAndOpenPosition(address,address,uint8,uint256,uint256,uint256,uint256,bytes).selector
    || f.selector == sig:scalePosition(address,address,uint256,uint256,uint256,bytes).selector;

definition isCloseCall(method f) returns bool =
    f.selector == sig:closeWithProfit(address,address,uint256,uint256,uint256,bytes,uint256,uint256,bytes).selector
    || f.selector
        == sig:closeWithLoss(address,address,uint256,uint256,uint256,uint256,bytes,uint256,uint256,bytes).selector;

definition isDeactivateCall(method f) returns bool =
    f.selector == sig:deactivatePosition(address,address).selector
    || f.selector == sig:closeWithProfitAndDeactivate(
        address,address,IRelativePositionManager.CloseWithProfitParams).selector
    || f.selector == sig:closeWithLossAndDeactivate(
        address,address,IRelativePositionManager.CloseWithLossParams).selector;

/// Getters that are not view: they accrue interest and may lower the stored principal
definition isAccruingGetter(method f) returns bool =
    f.selector == sig:getUtilizationInfo(address,address,address).selector
    || f.selector == sig:getAvailableShortCapacity(address,address,address).selector
    || f.selector == sig:getLongCollateralBalance(address,address,address).selector
    || f.selector == sig:getSuppliedPrincipalBalance(address,address,address).selector;

/// Gated by the owner or the pending owner instead of the ACM
definition isOwnerCall(method f) returns bool =
    f.selector == sig:setAccessControlManager(address).selector
    || f.selector == sig:transferOwnership(address).selector
    || f.selector == sig:renounceOwnership().selector
    || f.selector == sig:acceptOwnership().selector;

/// Everything else that can write must be gated by the ACM; `initialize` can be called once, by anyone
definition isAcmGated(method f) returns bool =
    f.contract == currentContract && !f.isView && !isUserCall(f) && !isAccruingGetter(f) && !isOwnerCall(f)
    && f.selector != sig:initialize(address).selector;

/// Runs one user function on the given pair, every other argument being any value
function userCall(env e, method f, address longVToken, address shortVToken) {
    uint256 a; uint256 b; uint256 c; uint256 d; uint256 g; uint256 h;
    uint8 dsaIndex;
    bytes data1; bytes data2;
    if (f.selector
        == sig:activateAndOpenPosition(address,address,uint8,uint256,uint256,uint256,uint256,bytes).selector) {
        activateAndOpenPosition(e, longVToken, shortVToken, dsaIndex, a, b, c, d, data1);
    } else if (f.selector == sig:scalePosition(address,address,uint256,uint256,uint256,bytes).selector) {
        scalePosition(e, longVToken, shortVToken, a, b, c, data1);
    } else if (f.selector == sig:supplyPrincipal(address,address,uint256).selector) {
        supplyPrincipal(e, longVToken, shortVToken, a);
    } else if (f.selector == sig:withdrawPrincipal(address,address,uint256).selector) {
        withdrawPrincipal(e, longVToken, shortVToken, a);
    } else if (f.selector
        == sig:closeWithProfit(address,address,uint256,uint256,uint256,bytes,uint256,uint256,bytes).selector) {
        closeWithProfit(e, longVToken, shortVToken, a, b, c, data1, d, g, data2);
    } else if (f.selector
        == sig:closeWithLoss(address,address,uint256,uint256,uint256,uint256,bytes,uint256,uint256,bytes).selector) {
        closeWithLoss(e, longVToken, shortVToken, a, b, c, d, data1, g, h, data2);
    } else if (f.selector == sig:deactivatePosition(address,address).selector) {
        deactivatePosition(e, longVToken, shortVToken);
    } else if (f.selector == sig:closeWithProfitAndDeactivate(
        address,address,IRelativePositionManager.CloseWithProfitParams).selector) {
        IRelativePositionManager.CloseWithProfitParams profitParams;
        closeWithProfitAndDeactivate(e, longVToken, shortVToken, profitParams);
    } else if (f.selector == sig:closeWithLossAndDeactivate(
        address,address,IRelativePositionManager.CloseWithLossParams).selector) {
        IRelativePositionManager.CloseWithLossParams lossParams;
        closeWithLossAndDeactivate(e, longVToken, shortVToken, lossParams);
    } else {
        // `isUserCall` lists no other function
        require false;
    }
}

// ---------------------------------------------------------------- position state

definition accountOf(address user, address longVToken, address shortVToken) returns address =
    currentContract.positions[user][longVToken][shortVToken].positionAccount;
definition dsaOf(address user, address longVToken, address shortVToken) returns address =
    currentContract.positions[user][longVToken][shortVToken].dsaVToken;
definition principalOf(address user, address longVToken, address shortVToken) returns uint256 =
    currentContract.positions[user][longVToken][shortVToken].suppliedPrincipalVTokens;
definition activeOf(address user, address longVToken, address shortVToken) returns bool =
    currentContract.positions[user][longVToken][shortVToken].isActive;

/// Facts about the token under each of two markets
function requireUnrelatedMarkets(address a, address b) {
    // No two Core markets share an underlying
    require coreUnderlyingG[a] == coreUnderlyingG[b] => a == b;
    // No Core market has a Core vToken as underlying
    require coreUnderlyingG[a] != a && coreUnderlyingG[a] != b && coreUnderlyingG[b] != a;
}

function requireOutsider(address who, address market) {
    // A market or its token is neither an account, nor a caller, nor one of the contracts here
    require who != market && who != coreUnderlyingG[market];
    require market != currentContract && market != swapHelperModel && market != currentContract.LEVERAGE_MANAGER;
    require coreUnderlyingG[market] != currentContract && coreUnderlyingG[market] != swapHelperModel;
}

/// Facts that hold between transactions for the caller and its position in one pair
function requirePosition(env e, address longVToken, address shortVToken) {
    address user = e.msg.sender;
    address account = accountOf(user, longVToken, shortVToken);
    address dsa = dsaOf(user, longVToken, shortVToken);

    // The manager never calls itself, and neither SwapHelper nor LeverageStrategiesManager calls the manager
    require user != currentContract && user != swapHelperModel && user != currentContract.LEVERAGE_MANAGER;
    // The manager was deployed with two other contracts as its comptroller and leverage manager
    require currentContract.LEVERAGE_MANAGER != currentContract && currentContract.LEVERAGE_MANAGER != swapHelperModel;

    // Checked in RelativePositionManagerState.spec: an account is the caller's own clone, for this pair
    require account != 0 => cloneDeployedG[account] && accountOwnerG[account] == user
        && currentContract.positions[user][longVToken][shortVToken].user == user
        && currentContract.positions[user][longVToken][shortVToken].longVToken == longVToken
        && currentContract.positions[user][longVToken][shortVToken].shortVToken == shortVToken;
    // Checked in RelativePositionManagerState.spec: an active position has an account, two markets, and a settlement
    // market from the list, which holds no zero address
    require activeOf(user, longVToken, shortVToken) => account != 0 && longVToken != shortVToken && dsa != 0;

    // A clone is a contract of its own, and its owner called the manager before the clone existed
    require account != currentContract && account != swapHelperModel
        && account != currentContract.LEVERAGE_MANAGER && account != user;

    requireUnrelatedMarkets(longVToken, shortVToken);
    requireOutsider(user, longVToken);
    requireOutsider(user, shortVToken);
    // Account and settlement market are zero until the first activation
    if (dsa != 0) {
        requireUnrelatedMarkets(longVToken, dsa);
        requireUnrelatedMarkets(shortVToken, dsa);
        requireOutsider(user, dsa);
    }
    if (account != 0) {
        requireOutsider(account, longVToken);
        requireOutsider(account, shortVToken);
        requireOutsider(account, dsa);
    }
}
