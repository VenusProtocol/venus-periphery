import "../helpers/LeverageStrategiesManagerSummary.spec";

/*
 * LeverageStrategiesManager: what each enter and exit does to the caller's Core account and wallet.
 *
 * Runs with the real callback inside a modelled Core flash loan, at any fee. The swap pays any amount of any token
 * (`swapOutTokenG`), so a swap that pays the wrong token counts as paying nothing of the right one.
 */

/// The account rules below compare exact balances, so the parties of one operation must be different addresses
function separateParties(env e, address collateral, address borrowed) {
    // The caller is a user: not the manager, the swap helper or a market
    require e.msg.sender != currentContract && e.msg.sender != swapHelperModel
        && e.msg.sender != collateral && e.msg.sender != borrowed;
    // The manager and the swap helper are not Core markets
    require currentContract != collateral && currentContract != borrowed
        && swapHelperModel != collateral && swapHelperModel != borrowed;
    // No Core market has a vToken of another Core market, or its own, as its underlying
    require coreUnderlyingG[collateral] != collateral && coreUnderlyingG[collateral] != borrowed
        && coreUnderlyingG[borrowed] != collateral && coreUnderlyingG[borrowed] != borrowed;
    // No two Core markets share an underlying
    require collateral != borrowed => coreUnderlyingG[collateral] != coreUnderlyingG[borrowed];
}

/// What the swap paid of one token
definition swapPaid(address token) returns mathint = swapOutTokenG == token ? to_mathint(swapOutG) : 0;

// ---------------------------------------------------------------- liquidity checks

/// After every operation the caller has no shortfall and its liquidity reads without an error
/// (LeverageStrategiesManager.sol:864). Only token transfers run after that last check
rule noShortfallAfterAnOperation(env e, method f, calldataarg args) filtered { f -> isOperation(f) } {
    f(e, args);
    assert coreShortfallG[e.msg.sender] == 0 && coreLiquidityErrorG[e.msg.sender] == 0;
}

/// The same for an account that still has debt in the flash loaned market
rule noShortfallAfterAnOperationSatisfy(env e, method f, calldataarg args) filtered { f -> isOperation(f) } {
    f(e, args);
    satisfy coreShortfallG[e.msg.sender] == 0 && coreDebtG[flashMarketG][e.msg.sender] != 0;
}

/// An enter starts its flash loan only when the caller has no shortfall yet, for the caller's own account
/// (LeverageStrategiesManager.sol:864)
rule noShortfallBeforeAnEnter(env e, method f, calldataarg args)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    mathint flashes0 = flashCountG;
    f(e, args);
    assert flashCountG == flashes0 + 1;
    assert flashOnBehalfG == e.msg.sender;
    assert flashStartShortfallG == 0 && flashStartErrorG == 0;
}

/// The same for a caller that was not in the collateral market yet
rule noShortfallBeforeAnEnterSatisfy(env e, method f, calldataarg args, address market)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    bool member0 = coreMemberG[e.msg.sender][market];
    f(e, args);
    satisfy !member0 && coreMemberG[e.msg.sender][market] && flashMarketG != 0 && flashAmountG != 0;
}

// ---------------------------------------------------------------- interest before the first check

/// `enterSingleAssetLeverage` has accrued its market when it first checks the caller's liquidity, so the check never
/// reads that market's old interest (LeverageStrategiesManager.sol:103, :106). An accrual that returns an error code
/// leaves the market as it was, so ignoring the code would break this too (LeverageStrategiesManager.sol:827)
rule enterSingleAssetAccruesBeforeTheFirstCheck(env e, address market, uint256 seed, uint256 flash) {
    watchFirstCheck(market);
    enterSingleAssetLeverage(e, market, seed, flash);
    assert safetyCheckedG && accruedAtFirstCheckG;
}

/// The market was not accrued yet when the call started
rule enterSingleAssetAccruesBeforeTheFirstCheckSatisfy(env e, address market, uint256 seed, uint256 flash) {
    watchFirstCheck(market);
    bool accrued0 = coreFreshG[market];
    enterSingleAssetLeverage(e, market, seed, flash);
    satisfy !accrued0 && accruedAtFirstCheckG && seed != 0 && flashFeeG != 0;
}

/// `enterLeverage` has accrued both of its markets when it first checks the caller's liquidity
/// (LeverageStrategiesManager.sol:156, :157, :160)
rule enterLeverageAccruesBeforeTheFirstCheck(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data, address market
) {
    // Either market of the operation
    require market == collateral || market == borrowed;
    watchFirstCheck(market);
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    assert safetyCheckedG && accruedAtFirstCheckG;
}

/// Neither market was accrued yet when the call started
rule enterLeverageAccruesBeforeTheFirstCheckSatisfy(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    watchFirstCheck(borrowed);
    bool accrued0 = coreFreshG[collateral] || coreFreshG[borrowed];
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    satisfy !accrued0 && accruedAtFirstCheckG && seed != 0 && flashFeeG != 0;
}

/// `enterLeverageFromBorrow` has accrued both of its markets when it first checks the caller's liquidity
/// (LeverageStrategiesManager.sol:215, :216, :219)
rule enterFromBorrowAccruesBeforeTheFirstCheck(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data, address market
) {
    // Either market of the operation
    require market == collateral || market == borrowed;
    watchFirstCheck(market);
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    assert safetyCheckedG && accruedAtFirstCheckG;
}

/// Neither market was accrued yet when the call started
rule enterFromBorrowAccruesBeforeTheFirstCheckSatisfy(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    watchFirstCheck(borrowed);
    bool accrued0 = coreFreshG[collateral] || coreFreshG[borrowed];
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    satisfy !accrued0 && accruedAtFirstCheckG && seed != 0 && flashFeeG != 0;
}

// ---------------------------------------------------------------- supported markets

/// Calls the operation with two markets picked by `kind`, and says whether it reverted
function twoMarketReverts(
    env e, uint8 kind, address collateral, address borrowed, uint256 amount, uint256 flash, uint256 minOut, bytes data
) returns bool {
    if (kind == 0) {
        enterLeverage@withrevert(e, collateral, amount, borrowed, flash, minOut, data);
        return lastReverted;
    }
    if (kind == 1) {
        enterLeverageFromBorrow@withrevert(e, collateral, borrowed, amount, flash, minOut, data);
        return lastReverted;
    }
    exitLeverage@withrevert(e, collateral, amount, borrowed, flash, minOut, data);
    return lastReverted;
}

/// The operations with a swap revert when either market is unlisted or is vBNB
/// (LeverageStrategiesManager.sol:877 to :879)
rule swapOperationsRejectUnsupportedMarkets(
    env e, uint8 kind, address collateral, address borrowed, uint256 amount, uint256 flash, uint256 minOut, bytes data
) {
    // Scenario under test
    require !coreListedG[collateral] || !coreListedG[borrowed] || collateral == vBNB() || borrowed == vBNB();
    bool reverted = twoMarketReverts(e, kind, collateral, borrowed, amount, flash, minOut, data);
    assert reverted;
}

rule swapOperationsRejectUnsupportedMarketsSatisfy(
    env e, uint8 kind, address collateral, address borrowed, uint256 amount, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    bool reverted = twoMarketReverts(e, kind, collateral, borrowed, amount, flash, minOut, data);
    satisfy !reverted && coreListedG[collateral] && coreListedG[borrowed] && swapOutG != 0;
}

/// The operations with a swap revert when both markets are the same (LeverageStrategiesManager.sol:150, :209, :268)
rule swapOperationsRejectIdenticalMarkets(
    env e, uint8 kind, address market, uint256 amount, uint256 flash, uint256 minOut, bytes data
) {
    bool reverted = twoMarketReverts(e, kind, market, market, amount, flash, minOut, data);
    assert reverted;
}

rule swapOperationsRejectIdenticalMarketsSatisfy(
    env e, address collateral, address borrowed, uint256 amount, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    bool reverted = twoMarketReverts(e, 2, collateral, borrowed, amount, flash, minOut, data);
    satisfy !reverted && collateral != borrowed && swapOutG != 0;
}

/// The single asset operations revert when the market is unlisted or is vBNB
/// (LeverageStrategiesManager.sol:877 to :879)
rule singleAssetOperationsRejectUnsupportedMarkets(env e, bool enter, address market, uint256 seed, uint256 flash) {
    // Scenario under test
    require !coreListedG[market] || market == vBNB();
    if (enter) {
        enterSingleAssetLeverage@withrevert(e, market, seed, flash);
    } else {
        exitSingleAssetLeverage@withrevert(e, market, flash);
    }
    assert lastReverted;
}

rule singleAssetOperationsRejectUnsupportedMarketsSatisfy(env e, address market, uint256 flash) {
    exitSingleAssetLeverage@withrevert(e, market, flash);
    satisfy !lastReverted && coreListedG[market] && market != vBNB() && flash != 0;
}

// ---------------------------------------------------------------- swap minimum

/// `enterLeverage` runs at most one swap, and it pays at least the minimum in the collateral token
/// (LeverageStrategiesManager.sol:744)
rule enterLeverageSwapMeetsTheMinimum(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint swaps0 = swapCountG;
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    assert swapCountG <= swaps0 + 1;
    assert swapPaid(coreUnderlyingG[collateral]) >= minOut;
}

/// The minimum is met with nothing to spare
rule enterLeverageSwapMeetsTheMinimumSatisfy(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    satisfy minOut != 0 && swapPaid(coreUnderlyingG[collateral]) == minOut;
}

/// `enterLeverageFromBorrow` runs at most one swap, and it pays at least the minimum in the collateral token
/// (LeverageStrategiesManager.sol:744)
rule enterFromBorrowSwapMeetsTheMinimum(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint swaps0 = swapCountG;
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    assert swapCountG <= swaps0 + 1;
    assert swapPaid(coreUnderlyingG[collateral]) >= minOut;
}

/// The minimum is met with nothing to spare
rule enterFromBorrowSwapMeetsTheMinimumSatisfy(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    satisfy minOut != 0 && swapPaid(coreUnderlyingG[collateral]) == minOut;
}

/// `exitLeverage` runs at most one swap, and it pays at least the minimum in the borrowed token
/// (LeverageStrategiesManager.sol:744)
rule exitLeverageSwapMeetsTheMinimum(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint swaps0 = swapCountG;
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    assert swapCountG <= swaps0 + 1;
    assert swapPaid(coreUnderlyingG[borrowed]) >= minOut;
}

/// The minimum is met with nothing to spare
rule exitLeverageSwapMeetsTheMinimumSatisfy(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    satisfy minOut != 0 && swapPaid(coreUnderlyingG[borrowed]) == minOut;
}

// ---------------------------------------------------------------- exits cover the flash loan

/// `exitLeverage` goes through only when the swap pays at least the debt repaid plus the flash loan fee
/// (LeverageStrategiesManager.sol:638)
rule exitLeverageSwapCoversTheRepay(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint repaid0 = coreRepaidG[borrowed][e.msg.sender];
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    assert swapPaid(coreUnderlyingG[borrowed]) >= coreRepaidG[borrowed][e.msg.sender] - repaid0 + flashFeeG;
}

/// The swap covers it with nothing to spare
rule exitLeverageSwapCoversTheRepaySatisfy(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint repaid0 = coreRepaidG[borrowed][e.msg.sender];
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    mathint repaid = coreRepaidG[borrowed][e.msg.sender] - repaid0;
    satisfy repaid != 0 && flashFeeG != 0 && swapPaid(coreUnderlyingG[borrowed]) == repaid + flashFeeG;
}

/// `exitSingleAssetLeverage` goes through only when it redeems at least the debt repaid plus the flash loan fee
/// (LeverageStrategiesManager.sol:705)
rule exitSingleAssetRedeemCoversTheRepay(env e, address market, uint256 flash) {
    mathint repaid0 = coreRepaidG[market][e.msg.sender];
    mathint redeemed0 = coreRedeemedG[market][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    assert coreRedeemedG[market][e.msg.sender] - redeemed0
        >= coreRepaidG[market][e.msg.sender] - repaid0 + flashFeeG;
}

/// The whole collateral is redeemed, and it is less than the flash amount plus fee
rule exitSingleAssetRedeemCoversTheRepaySatisfy(env e, address market, uint256 flash) {
    mathint repaid0 = coreRepaidG[market][e.msg.sender];
    mathint redeemed0 = coreRedeemedG[market][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    satisfy coreRepaidG[market][e.msg.sender] > repaid0 && flashFeeG != 0
        && coreRedeemedG[market][e.msg.sender] - redeemed0 < flash + flashFeeG;
}

/// `exitLeverage` lowers the caller's debt by the flash amount, or to 0 when the debt is smaller, and leaves no unpaid
/// flash loan as new debt (LeverageStrategiesManager.sol:595, :634)
rule exitLeverageLowersTheDebt(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    mathint debt0 = coreDebtG[borrowed][e.msg.sender];
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    assert coreDebtG[borrowed][e.msg.sender] == (flash < debt0 ? debt0 - flash : 0);
}

rule exitLeverageLowersTheDebtSatisfy(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    satisfy coreDebtG[borrowed][e.msg.sender] != 0 && redeem != 0 && flashFeeG != 0;
}

/// `exitSingleAssetLeverage` lowers the caller's debt by the flash amount, or to 0 when the debt is smaller, and leaves
/// no unpaid flash loan as new debt (LeverageStrategiesManager.sol:674, :685)
rule exitSingleAssetLowersTheDebt(env e, address market, uint256 flash) {
    mathint debt0 = coreDebtG[market][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    assert coreDebtG[market][e.msg.sender] == (flash < debt0 ? debt0 - flash : 0);
}

/// The flash amount is above the debt, which ends at 0
rule exitSingleAssetLowersTheDebtSatisfy(env e, address market, uint256 flash) {
    mathint debt0 = coreDebtG[market][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    satisfy debt0 != 0 && flash > debt0 && flashFeeG != 0 && coreDebtG[market][e.msg.sender] == 0;
}

// ---------------------------------------------------------------- enters leave the flash loan as debt

/// `enterSingleAssetLeverage` adds exactly the flash amount plus its fee to the caller's debt
/// (LeverageStrategiesManager.sol:451, :806)
rule enterSingleAssetAddsTheFlashLoanAsDebt(env e, address market, uint256 seed, uint256 flash) {
    mathint debt0 = coreDebtG[market][e.msg.sender];
    enterSingleAssetLeverage(e, market, seed, flash);
    assert coreDebtG[market][e.msg.sender] == debt0 + flash + flashFeeG;
}

rule enterSingleAssetAddsTheFlashLoanAsDebtSatisfy(env e, address market, uint256 seed, uint256 flash) {
    mathint debt0 = coreDebtG[market][e.msg.sender];
    enterSingleAssetLeverage(e, market, seed, flash);
    satisfy debt0 != 0 && seed != 0 && flashFeeG != 0 && coreDebtG[market][e.msg.sender] > debt0;
}

/// `enterLeverage` adds exactly the flash amount plus its fee to the caller's debt in the borrowed market
/// (LeverageStrategiesManager.sol:502, :806)
rule enterLeverageAddsTheFlashLoanAsDebt(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    mathint debt0 = coreDebtG[borrowed][e.msg.sender];
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    assert coreDebtG[borrowed][e.msg.sender] == debt0 + flash + flashFeeG;
}

rule enterLeverageAddsTheFlashLoanAsDebtSatisfy(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint debt0 = coreDebtG[borrowed][e.msg.sender];
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    satisfy debt0 != 0 && seed != 0 && flashFeeG != 0 && swapOutG != 0;
}

/// `enterLeverageFromBorrow` adds exactly the flash amount plus its fee to the caller's debt in the borrowed market
/// (LeverageStrategiesManager.sol:555, :806)
rule enterFromBorrowAddsTheFlashLoanAsDebt(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    mathint debt0 = coreDebtG[borrowed][e.msg.sender];
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    assert coreDebtG[borrowed][e.msg.sender] == debt0 + flash + flashFeeG;
}

rule enterFromBorrowAddsTheFlashLoanAsDebtSatisfy(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    mathint debt0 = coreDebtG[borrowed][e.msg.sender];
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    satisfy debt0 != 0 && seed != 0 && flashFeeG != 0 && swapOutG != 0;
}

// ---------------------------------------------------------------- minted vTokens

/// An enter mints vTokens of any market to the caller only, never to the manager, the swap helper or anyone else
/// (LeverageStrategiesManager.sol:446, :497, :550)
rule enterMintsOnlyToTheCaller(env e, method f, calldataarg args, address vToken, address account)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    // Scenario under test: any account but the caller
    require account != e.msg.sender;
    mathint minted0 = coreMintedG[vToken][account];
    f(e, args);
    assert coreMintedG[vToken][account] == minted0;
}

rule enterMintsOnlyToTheCallerSatisfy(env e, method f, calldataarg args, address vToken)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    mathint minted0 = coreMintedG[vToken][e.msg.sender];
    f(e, args);
    satisfy coreMintedG[vToken][e.msg.sender] > minted0 && flashFeeG != 0;
}

/// After an enter the caller holds all the vTokens minted for it, the swap helper gained none, and the manager gained
/// none but what the swap itself paid in that vToken (LeverageStrategiesManager.sol:446, :497, :550)
rule enterLeavesTheVTokensWithTheCaller(env e, method f, calldataarg args, address vToken)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    noSwapYet();
    // The caller is a user: not the manager or the swap helper
    require e.msg.sender != currentContract && e.msg.sender != swapHelperModel;
    // No Core market has another Core market's vToken as its underlying
    require forall address market. coreUnderlyingG[market] != vToken;
    mathint minted0 = coreMintedG[vToken][e.msg.sender];
    mathint caller0 = tokenBalanceG[vToken][e.msg.sender];
    mathint manager0 = tokenBalanceG[vToken][currentContract];
    mathint helper0 = tokenBalanceG[vToken][swapHelperModel];

    f(e, args);

    assert tokenBalanceG[vToken][e.msg.sender] == caller0 + coreMintedG[vToken][e.msg.sender] - minted0;
    assert tokenBalanceG[vToken][currentContract] == manager0 + swapPaid(vToken);
    assert tokenBalanceG[vToken][swapHelperModel] <= helper0;
}

rule enterLeavesTheVTokensWithTheCallerSatisfy(env e, method f, calldataarg args, address vToken)
    filtered { f -> f.contract == currentContract && isEnter(f) }
{
    mathint caller0 = tokenBalanceG[vToken][e.msg.sender];
    mathint manager0 = tokenBalanceG[vToken][currentContract];
    f(e, args);
    satisfy e.msg.sender != currentContract && e.msg.sender != swapHelperModel && vToken != coreUnderlyingG[vToken]
        && tokenBalanceG[vToken][e.msg.sender] > caller0 && tokenBalanceG[vToken][currentContract] == manager0;
}

// ---------------------------------------------------------------- allowances

/// No operation raises an allowance the manager gives, for any token and spender. The manager starts with none, so none
/// is left between operations (LeverageStrategiesManager.sol:444, :495, :548, :599, :642, :678, :709, :816)
rule operationLeavesNoAllowance(env e, method f, calldataarg args, address token, address spender)
    filtered { f -> isOperation(f) }
{
    // The manager is not a market
    require !coreListedG[currentContract];
    uint256 allowed0 = tokenAllowanceG[token][currentContract][spender];
    f(e, args);
    // No token has 2^256 - 1 units in one account. That amount is the only one a transfer takes without spending the
    // allowance
    require tokenBalanceG[token][spender] != max_uint256;
    assert tokenAllowanceG[token][currentContract][spender] <= allowed0;
}

/// The flash loaned market pulled its fee, and an older allowance to it ends at 0
rule operationLeavesNoAllowanceSatisfy(env e, method f, calldataarg args, address token, address spender)
    filtered { f -> isOperation(f) }
{
    uint256 allowed0 = tokenAllowanceG[token][currentContract][spender];
    f(e, args);
    satisfy !coreListedG[currentContract] && tokenBalanceG[token][spender] != max_uint256
        && spender == flashMarketG && token == coreUnderlyingG[spender] && flashFeeG != 0
        && allowed0 != 0 && tokenAllowanceG[token][currentContract][spender] == 0;
}

// ---------------------------------------------------------------- surplus goes to the caller

/// `enterSingleAssetLeverage` takes only the seed from the caller and keeps nothing
/// (LeverageStrategiesManager.sol:773 to :782)
rule enterSingleAssetKeepsNothing(env e, address market, uint256 seed, uint256 flash) {
    separateParties(e, market, market);
    address token = coreUnderlyingG[market];
    mathint caller0 = tokenBalanceG[token][e.msg.sender];
    mathint held0 = tokenBalanceG[token][currentContract];
    enterSingleAssetLeverage(e, market, seed, flash);
    assert tokenBalanceG[token][currentContract] <= held0;
    assert tokenBalanceG[token][e.msg.sender] == caller0 - seed;
}

rule enterSingleAssetKeepsNothingSatisfy(env e, address market, uint256 seed, uint256 flash) {
    separateParties(e, market, market);
    uint256 held0 = tokenBalanceG[coreUnderlyingG[market]][currentContract];
    enterSingleAssetLeverage(e, market, seed, flash);
    satisfy held0 != 0 && seed != 0 && flashFeeG != 0;
}

/// `enterLeverage` takes only the seed from the caller, keeps nothing of either token, and passes on any borrowed
/// token the swap paid (LeverageStrategiesManager.sol:773 to :782)
rule enterLeverageSurplusGoesToTheCaller(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    separateParties(e, collateral, borrowed);
    address tokenC = coreUnderlyingG[collateral];
    address tokenB = coreUnderlyingG[borrowed];
    mathint callerC0 = tokenBalanceG[tokenC][e.msg.sender];
    mathint callerB0 = tokenBalanceG[tokenB][e.msg.sender];
    mathint heldC0 = tokenBalanceG[tokenC][currentContract];
    mathint heldB0 = tokenBalanceG[tokenB][currentContract];
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    assert tokenBalanceG[tokenC][currentContract] <= heldC0 && tokenBalanceG[tokenB][currentContract] <= heldB0;
    assert tokenBalanceG[tokenC][e.msg.sender] == callerC0 - seed;
    assert tokenBalanceG[tokenB][e.msg.sender] == callerB0 + swapPaid(tokenB);
}

/// The swap paid back some of the borrowed token
rule enterLeverageSurplusGoesToTheCallerSatisfy(
    env e, address collateral, uint256 seed, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    separateParties(e, collateral, borrowed);
    mathint callerB0 = tokenBalanceG[coreUnderlyingG[borrowed]][e.msg.sender];
    enterLeverage(e, collateral, seed, borrowed, flash, minOut, data);
    satisfy seed != 0 && tokenBalanceG[coreUnderlyingG[borrowed]][e.msg.sender] > callerB0;
}

/// `enterLeverageFromBorrow` takes only the seed from the caller, keeps nothing of either token, and passes on any
/// borrowed token the swap paid (LeverageStrategiesManager.sol:773 to :782)
rule enterFromBorrowSurplusGoesToTheCaller(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    separateParties(e, collateral, borrowed);
    address tokenC = coreUnderlyingG[collateral];
    address tokenB = coreUnderlyingG[borrowed];
    mathint callerC0 = tokenBalanceG[tokenC][e.msg.sender];
    mathint callerB0 = tokenBalanceG[tokenB][e.msg.sender];
    mathint heldC0 = tokenBalanceG[tokenC][currentContract];
    mathint heldB0 = tokenBalanceG[tokenB][currentContract];
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    assert tokenBalanceG[tokenC][currentContract] <= heldC0 && tokenBalanceG[tokenB][currentContract] <= heldB0;
    assert tokenBalanceG[tokenC][e.msg.sender] == callerC0;
    assert tokenBalanceG[tokenB][e.msg.sender] == callerB0 - seed + swapPaid(tokenB);
}

/// The swap paid back some of the borrowed token
rule enterFromBorrowSurplusGoesToTheCallerSatisfy(
    env e, address collateral, address borrowed, uint256 seed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    separateParties(e, collateral, borrowed);
    enterLeverageFromBorrow(e, collateral, borrowed, seed, flash, minOut, data);
    satisfy seed != 0 && swapPaid(coreUnderlyingG[borrowed]) != 0;
}

/// `exitLeverage` pays the caller what the swap returned above the repay and the fee, and keeps nothing of either token
/// (LeverageStrategiesManager.sol:773 to :782)
rule exitLeverageSurplusGoesToTheCaller(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    noSwapYet();
    separateParties(e, collateral, borrowed);
    // The live value. With a percent set the redeem is grossed up and can leave a rounding unit more
    require coreTreasuryPercentG == 0;
    address tokenC = coreUnderlyingG[collateral];
    address tokenB = coreUnderlyingG[borrowed];
    mathint callerC0 = tokenBalanceG[tokenC][e.msg.sender];
    mathint callerB0 = tokenBalanceG[tokenB][e.msg.sender];
    mathint heldC0 = tokenBalanceG[tokenC][currentContract];
    mathint heldB0 = tokenBalanceG[tokenB][currentContract];
    mathint repaid0 = coreRepaidG[borrowed][e.msg.sender];
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    mathint repaid = coreRepaidG[borrowed][e.msg.sender] - repaid0;
    assert tokenBalanceG[tokenC][currentContract] <= heldC0 && tokenBalanceG[tokenB][currentContract] <= heldB0;
    assert tokenBalanceG[tokenC][e.msg.sender] == callerC0 + swapPaid(tokenC);
    assert tokenBalanceG[tokenB][e.msg.sender] == callerB0 + swapPaid(tokenB) - repaid - flashFeeG;
}

rule exitLeverageSurplusGoesToTheCallerSatisfy(
    env e, address collateral, uint256 redeem, address borrowed, uint256 flash, uint256 minOut, bytes data
) {
    separateParties(e, collateral, borrowed);
    mathint callerB0 = tokenBalanceG[coreUnderlyingG[borrowed]][e.msg.sender];
    exitLeverage(e, collateral, redeem, borrowed, flash, minOut, data);
    satisfy coreTreasuryPercentG == 0 && redeem != 0 && flashFeeG != 0
        && tokenBalanceG[coreUnderlyingG[borrowed]][e.msg.sender] > callerB0;
}

/// `exitSingleAssetLeverage` pays the caller what it redeemed above the repay and the fee, and keeps nothing
/// (LeverageStrategiesManager.sol:773 to :782)
rule exitSingleAssetSurplusGoesToTheCaller(env e, address market, uint256 flash) {
    separateParties(e, market, market);
    // The live value. With a percent set the redeem pays less than the amount it names
    require coreTreasuryPercentG == 0;
    address token = coreUnderlyingG[market];
    mathint caller0 = tokenBalanceG[token][e.msg.sender];
    mathint held0 = tokenBalanceG[token][currentContract];
    mathint repaid0 = coreRepaidG[market][e.msg.sender];
    mathint redeemed0 = coreRedeemedG[market][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    mathint repaid = coreRepaidG[market][e.msg.sender] - repaid0;
    mathint redeemed = coreRedeemedG[market][e.msg.sender] - redeemed0;
    assert tokenBalanceG[token][currentContract] <= held0;
    assert tokenBalanceG[token][e.msg.sender] == caller0 + redeemed - repaid - flashFeeG;
}

rule exitSingleAssetSurplusGoesToTheCallerSatisfy(env e, address market, uint256 flash) {
    separateParties(e, market, market);
    mathint caller0 = tokenBalanceG[coreUnderlyingG[market]][e.msg.sender];
    exitSingleAssetLeverage(e, market, flash);
    satisfy coreTreasuryPercentG == 0 && flashFeeG != 0
        && tokenBalanceG[coreUnderlyingG[market]][e.msg.sender] > caller0;
}
