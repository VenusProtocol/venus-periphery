import "../helpers/LeverageStrategiesManagerSummary.spec";

/*
 * LeverageStrategiesManager: one `initialize`, who can start an operation, who can reach the flash loan callback,
 * the lock on the callback and the sweep, whose account and tokens a call can touch, and who can sweep.
 *
 * Runs with the real callback inside a modelled Core flash loan. The transient fields hold any value when a rule
 * starts, as they would after an earlier operation in the same transaction.
 */

methods {
    function runningCaller() external returns (address) envfree;
    function runningOperation() external returns (uint8) envfree;
}

definition isCallback(method f) returns bool =
    f.selector == sig:executeOperation(address[],uint256[],uint256[],address,address,bytes).selector;

/// The two functions with the reentrancy lock
definition isLocked(method f) returns bool = f.contract == currentContract
    && (isCallback(f) || f.selector == sig:sweepToken(address).selector);

/// Every state changing function of the manager except the callback, which has its own rules below and reverts for any
/// caller but the comptroller
definition isDirectCall(method f) returns bool = f.contract == currentContract && !f.isView && !isCallback(f);

/// An ordinary wallet: not the manager, the swap helper or a market
function isWallet(address account) returns bool {
    return account != currentContract && account != swapHelperModel && !coreListedG[account];
}

// ---------------------------------------------------------------- initialize

/// After one `initialize`, another one reverts whoever calls it (LeverageStrategiesManager.sol:87)
rule initializeRunsOnce(env e1, env e2) {
    initialize(e1);
    // Every later transaction finds the proxy's code in place
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e) {
    uint8 version = currentContract._initialized;
    initialize(e);
    satisfy version == 0 && currentContract._initialized != 0 && owner() == e.msg.sender;
}

// ---------------------------------------------------------------- delegation

/// Every operation reverts unless the caller has made the manager its delegate (LeverageStrategiesManager.sol:848).
/// The model's markets and flash loan do not check it themselves
rule operationNeedsTheCallersDelegation(env e, method f, calldataarg args) filtered { f -> isOperation(f) } {
    // Scenario under test: the caller has not approved the manager
    require !coreDelegateG[e.msg.sender][currentContract];
    f@withrevert(e, args);
    assert lastReverted;
}

rule operationNeedsTheCallersDelegationSatisfy(env e, method f, calldataarg args) filtered { f -> isOperation(f) } {
    f@withrevert(e, args);
    satisfy !lastReverted && coreDelegateG[e.msg.sender][currentContract] && flashAmountG != 0;
}

// ---------------------------------------------------------------- flash loan callback

/// The callback reverts for any caller but the comptroller (LeverageStrategiesManager.sol:368)
rule callbackRejectsOtherCallers(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    // Scenario under test
    require e.msg.sender != COMPTROLLER();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    assert lastReverted;
}

/// The comptroller gets through on a single asset enter
rule callbackRejectsOtherCallersSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    uint8 operation = runningOperation();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy !lastReverted && e.msg.sender == COMPTROLLER() && operation == 1 && amounts[0] != 0 && fees[0] != 0;
}

/// The callback reverts for a flash loan some other address started (LeverageStrategiesManager.sol:373)
rule callbackRejectsOtherInitiators(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    // Scenario under test
    require initiator != currentContract;
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    assert lastReverted;
}

/// The manager's own flash loan gets through on an enter with a swap
rule callbackRejectsOtherInitiatorsSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    noSwapYet();
    uint8 operation = runningOperation();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy !lastReverted && initiator == currentContract && operation == 2 && amounts[0] != 0 && swapOutG != 0;
}

/// The callback reverts when the flash loan is for an account other than the caller of the running operation
/// (LeverageStrategiesManager.sol:378)
rule callbackRejectsOtherAccounts(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    // Scenario under test
    require onBehalf != runningCaller();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    assert lastReverted;
}

/// The running caller gets through on an exit with a swap
rule callbackRejectsOtherAccountsSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    noSwapYet();
    address caller = runningCaller();
    uint8 operation = runningOperation();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy !lastReverted && onBehalf == caller && caller != 0 && operation == 4 && amounts[0] != 0 && swapOutG != 0;
}

/// The callback reverts unless the flash loan is in exactly one market (LeverageStrategiesManager.sol:383)
rule callbackRejectsOtherThanOneMarket(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    // Scenario under test
    require vTokens.length != 1 || amounts.length != 1 || fees.length != 1;
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    assert lastReverted;
}

/// One market gets through on an enter with a borrowed seed
rule callbackRejectsOtherThanOneMarketSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    noSwapYet();
    uint8 operation = runningOperation();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy !lastReverted && vTokens.length == 1 && operation == 3 && amounts[0] != 0 && swapOutG != 0;
}

/// The callback reverts when no operation was started in this transaction (LeverageStrategiesManager.sol:399)
rule callbackNeedsARunningOperation(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    // Scenario under test: the operation type is NONE
    require runningOperation() == 0;
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    assert lastReverted;
}

/// A running single asset exit gets through
rule callbackNeedsARunningOperationSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    uint8 operation = runningOperation();
    executeOperation@withrevert(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy !lastReverted && operation == 5 && amounts[0] != 0 && fees[0] != 0;
}

/// Nobody but the manager can take a Core flash loan that pays the manager and runs its callback, also after an earlier
/// operation left its transient fields set (LeverageStrategiesManager.sol:373)
rule outsideFlashLoanCannotReachTheManager(
    env e, address onBehalf, address[] vTokens, uint256[] amounts, bytes data
) {
    // Scenario under test: someone else asks Core for the flash loan
    require e.msg.sender != currentContract;
    flashLoanModel.executeFlashLoan@withrevert(e, onBehalf, currentContract, vTokens, amounts, data);
    assert lastReverted;
}

rule outsideFlashLoanCannotReachTheManagerSatisfy(
    env e, address onBehalf, address[] vTokens, uint256[] amounts, bytes data
) {
    flashLoanModel.executeFlashLoan@withrevert(e, onBehalf, currentContract, vTokens, amounts, data);
    satisfy !lastReverted && e.msg.sender == currentContract && amounts[0] != 0;
}

// ---------------------------------------------------------------- lock

/// The callback and the sweep revert while either of them is running, for any caller
/// (LeverageStrategiesManager.sol:366, :409)
rule callbackAndSweepRejectReentry(env e, method f, calldataarg args) filtered { f -> isLocked(f) } {
    // Scenario under test: a locked function is running (ReentrancyGuardUpgradeable `_ENTERED`)
    require currentContract._status == 2;
    f@withrevert(e, args);
    assert lastReverted;
}

/// With the lock open both go through, and leave it open again
rule callbackAndSweepRejectReentrySatisfy(env e, method f, calldataarg args) filtered { f -> isLocked(f) } {
    uint256 status0 = currentContract._status;
    f@withrevert(e, args);
    satisfy !lastReverted && status0 == 1 && currentContract._status == 1;
}

// ---------------------------------------------------------------- other accounts

/// No call changes the debt, the vTokens or the market membership of any account but the caller's
/// (LeverageStrategiesManager.sol:93 to :346)
rule noCallTouchesAnotherAccount(env e, method f, calldataarg args, address vToken, address account)
    filtered { f -> isDirectCall(f) }
{
    // Scenario under test: someone else's account
    require account != e.msg.sender;
    // Positions belong to users; the manager and the swap helper never hold one
    require account != currentContract && account != swapHelperModel;
    // No Core market has another Core market's vToken as its underlying
    require forall address market. coreUnderlyingG[market] != vToken;
    uint256 debt0 = coreDebtG[vToken][account];
    uint256 vTokens0 = tokenBalanceG[vToken][account];
    bool member0 = coreMemberG[account][vToken];

    f(e, args);

    assert coreDebtG[vToken][account] == debt0;
    assert tokenBalanceG[vToken][account] == vTokens0;
    assert coreMemberG[account][vToken] == member0;
}

/// The caller's own debt does change
rule noCallTouchesAnotherAccountSatisfy(env e, method f, calldataarg args, address vToken)
    filtered { f -> isOperation(f) }
{
    uint256 debt0 = coreDebtG[vToken][e.msg.sender];
    f(e, args);
    satisfy isWallet(e.msg.sender) && coreDebtG[vToken][e.msg.sender] != debt0;
}

/// The callback itself only touches the account of the caller of the running operation
/// (LeverageStrategiesManager.sol:388 to :398)
rule callbackTouchesOnlyTheRunningCaller(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data,
    address vToken, address account
) {
    // Scenario under test: someone else's account
    require account != runningCaller();
    // Positions belong to users; the manager and the swap helper never hold one
    require account != currentContract && account != swapHelperModel;
    // No Core market has another Core market's vToken as its underlying
    require forall address market. coreUnderlyingG[market] != vToken;
    uint256 debt0 = coreDebtG[vToken][account];
    uint256 vTokens0 = tokenBalanceG[vToken][account];
    bool member0 = coreMemberG[account][vToken];

    executeOperation(e, vTokens, amounts, fees, initiator, onBehalf, data);

    assert coreDebtG[vToken][account] == debt0;
    assert tokenBalanceG[vToken][account] == vTokens0;
    assert coreMemberG[account][vToken] == member0;
}

rule callbackTouchesOnlyTheRunningCallerSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] fees, address initiator, address onBehalf, bytes data
) {
    address caller = runningCaller();
    uint256 debt0 = coreDebtG[vTokens[0]][caller];
    executeOperation(e, vTokens, amounts, fees, initiator, onBehalf, data);
    satisfy isWallet(caller) && coreDebtG[vTokens[0]][caller] != debt0;
}

/// No call takes any token out of another user's wallet, also when that user has approved the manager
/// (LeverageStrategiesManager.sol:763)
rule noCallTakesFromAnotherWallet(env e, method f, calldataarg args, address token, address account)
    filtered { f -> isDirectCall(f) }
{
    // Scenario under test: someone else's wallet
    require account != e.msg.sender;
    // Markets and the swap helper pay out during an operation, and the manager passes tokens on
    require isWallet(account);
    uint256 held0 = tokenBalanceG[token][account];
    f(e, args);
    assert tokenBalanceG[token][account] >= held0;
}

/// The caller's own seed does leave its wallet
rule noCallTakesFromAnotherWalletSatisfy(env e, method f, calldataarg args, address token)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    uint256 held0 = tokenBalanceG[token][e.msg.sender];
    f(e, args);
    satisfy isWallet(e.msg.sender) && tokenBalanceG[token][e.msg.sender] < held0;
}

// ---------------------------------------------------------------- tokens already in the manager

/// No call but the owner's sweep lowers the manager's balance of any token. The exits need a treasury percent of 0
/// for this, which is the live value (LeverageStrategiesManager.sol:638, :705, :773)
rule onlySweepLowersTheManagersBalance(env e, method f, calldataarg args, address token)
    filtered { f -> isDirectCall(f) && f.selector != sig:sweepToken(address).selector }
{
    // With a treasury percent set, a redeem pays less than the amount asked for
    require isExit(f) => coreTreasuryPercentG == 0;
    // The manager never calls itself and is not a market
    require e.msg.sender != currentContract && !coreListedG[currentContract];
    uint256 held0 = tokenBalanceG[token][currentContract];
    f(e, args);
    assert tokenBalanceG[token][currentContract] >= held0;
}

/// The manager already held some of the flash loaned token
rule onlySweepLowersTheManagersBalanceSatisfy(env e, method f, calldataarg args, address token)
    filtered { f -> isOperation(f) }
{
    uint256 held0 = tokenBalanceG[token][currentContract];
    f(e, args);
    satisfy coreTreasuryPercentG == 0 && e.msg.sender != currentContract && !coreListedG[currentContract]
        && coreUnderlyingG[flashMarketG] == token && flashFeeG != 0 && held0 != 0;
}

// ---------------------------------------------------------------- sweep

/// Only the owner can sweep (LeverageStrategiesManager.sol:409)
rule onlyOwnerSweeps(env e, address token) {
    // Scenario under test
    require e.msg.sender != owner();
    sweepToken@withrevert(e, token);
    assert lastReverted;
}

rule onlyOwnerSweepsSatisfy(env e, address token) {
    uint256 held0 = tokenBalanceG[token][currentContract];
    sweepToken@withrevert(e, token);
    satisfy !lastReverted && e.msg.sender == owner() && held0 != 0;
}

/// A sweep sends the manager's whole balance of the token to the owner and moves nothing else
/// (LeverageStrategiesManager.sol:411 to :414)
rule sweepSendsTheWholeBalanceToTheOwner(env e, address token, address anyToken, address anyAccount) {
    address ownerAccount = owner();
    // The manager has no way to call itself, so it can never accept its own ownership
    require ownerAccount != currentContract;
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 owner0 = tokenBalanceG[token][ownerAccount];
    uint256 any0 = tokenBalanceG[anyToken][anyAccount];

    sweepToken(e, token);

    assert tokenBalanceG[token][currentContract] == 0;
    assert tokenBalanceG[token][ownerAccount] == owner0 + held0;
    assert anyToken != token || (anyAccount != ownerAccount && anyAccount != currentContract)
        => tokenBalanceG[anyToken][anyAccount] == any0;
}

rule sweepSendsTheWholeBalanceToTheOwnerSatisfy(env e, address token) {
    uint256 held0 = tokenBalanceG[token][currentContract];
    uint256 owner0 = tokenBalanceG[token][owner()];
    sweepToken(e, token);
    satisfy owner() != currentContract && held0 != 0 && owner0 != 0 && tokenBalanceG[token][currentContract] == 0;
}
