import "FlashLoanSummary.spec";
import "SwapHelperSummary.spec";

using FlashLoanModel as flashLoanModel;

/*
 * Core and swap model for the LeverageStrategiesManager specs.
 *
 * The `loose` functions below answer four Core calls without the checks Core makes, so the manager's own checks have to
 * do the work: they do not look at the caller's delegation, and the flash loan does not look at the listing or at a zero
 * amount. They also record the liquidity check answer in force when the flash loan starts, and the amounts redeemed.
 * The liquidity check records whether one market, `watchedMarketG`, was accrued when the manager first asked.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function vBNB() external returns (address) envfree;
    function owner() external returns (address) envfree;

    function _.getBorrowingPower(address account) external
        => recordedBorrowingPower(account) expect (uint256, uint256, uint256);
    function _.markets(address vToken) external => coreMarkets(calledContract, vToken) expect (bool, uint256, bool);
    function _.redeemUnderlyingBehalf(address redeemer, uint256 amount) external with (env e)
        => looseRedeemUnderlyingBehalf(calledContract, e.msg.sender, redeemer, amount) expect uint256;
    function _.borrowBehalf(address borrower, uint256 amount) external with (env e)
        => looseBorrowBehalf(calledContract, e.msg.sender, borrower, amount) expect uint256;
    function _.enterMarketBehalf(address account, address vToken) external with (env e)
        => looseEnterBehalf(e.msg.sender, account, vToken) expect uint256;
    function _.flashLend(address caller, address onBehalf, address receiver, address vToken, uint256 amount) external
        => looseFlashLend(caller, onBehalf, receiver, vToken, amount) expect uint256;

    // The raw call to SwapHelper. Calldata for any other SwapHelper function does nothing for the manager: those that
    // change state are for the owner or SwapHelper itself
    unresolved external in LeverageStrategiesManagerHarness._ => DISPATCH [
        SwapHelperModel.multicall(bytes[], uint256, bytes32, bytes)
    ] default NONDET;
}

/// The account's shortfall and liquidity error code when the flash loan started
ghost uint256 flashStartShortfallG;
ghost uint256 flashStartErrorG;
/// The market a rule watches, whether a liquidity check ran yet, and whether the market was accrued at the first one
ghost address watchedMarketG;
ghost bool safetyCheckedG;
ghost bool accruedAtFirstCheckG;
/// Underlying redeemed since the start of the rule, before the treasury cut, per market and account
ghost mapping(address => mapping(address => mathint)) coreRedeemedG;

function recordedBorrowingPower(address account) returns (uint256, uint256, uint256) {
    uint256 code;
    uint256 liquidity;
    uint256 shortfall;
    if (!safetyCheckedG) {
        safetyCheckedG = true;
        accruedAtFirstCheckG = coreFreshG[watchedMarketG];
    }
    code, liquidity, shortfall = coreBorrowingPower(account);
    return (code, liquidity, shortfall);
}

/// Watches one market from the start of the rule
function watchFirstCheck(address market) {
    // Bookkeeping of the model, not contract state
    require !safetyCheckedG && watchedMarketG == market;
}

function looseFlashLend(
    address caller, address onBehalf, address receiver, address vToken, uint256 amount
) returns uint256 {
    uint256 fee;
    coreMayFail();
    flashCountG = flashCountG + 1;
    flashCallerG = caller;
    flashOnBehalfG = onBehalf;
    flashMarketG = vToken;
    flashAmountG = amount;
    flashFeeG = fee;
    flashStartShortfallG = coreShortfallG[onBehalf];
    flashStartErrorG = coreLiquidityErrorG[onBehalf];
    coreFreshG[vToken] = true;
    tokenTransfer(coreUnderlyingG[vToken], vToken, receiver, amount);
    return fee;
}

function looseBorrowBehalf(address vToken, address caller, address borrower, uint256 amount) returns uint256 {
    uint256 code;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    coreMemberG[borrower][vToken] = true;
    // Debts of one market add up to a total that fits in uint256
    coreDebtG[vToken][borrower] = require_uint256(coreDebtG[vToken][borrower] + amount);
    coreBorrowedG[vToken][borrower] = coreBorrowedG[vToken][borrower] + amount;
    tokenTransfer(coreUnderlyingG[vToken], vToken, caller, amount);
    coreMoved(vToken);
    return 0;
}

function looseRedeemUnderlyingBehalf(
    address vToken, address caller, address redeemer, uint256 amount
) returns uint256 {
    uint256 code;
    uint256 burned;
    uint256 cut;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    // Treasury cut, rounded down (VToken.sol `redeemFresh`)
    require coreTreasuryPercentG == 0 ? cut == 0
        : (cut * 10^18 <= amount * coreTreasuryPercentG && (cut + 1) * 10^18 > amount * coreTreasuryPercentG);
    if (tokenBalanceG[vToken][redeemer] < burned) {
        revert();
    }
    tokenBalanceG[vToken][redeemer] = assert_uint256(tokenBalanceG[vToken][redeemer] - burned);
    coreRedeemedG[vToken][redeemer] = coreRedeemedG[vToken][redeemer] + amount;
    tokenTransfer(coreUnderlyingG[vToken], vToken, caller, require_uint256(amount - cut));
    coreMoved(vToken);
    return 0;
}

function looseEnterBehalf(address caller, address account, address vToken) returns uint256 {
    uint256 code;
    if (code == 0) {
        coreMemberG[account][vToken] = true;
        havoc coreShortfallG;
        havoc coreLiquidityErrorG;
    }
    return code;
}

/// Starts the swap record empty, so `swapOutG` can only hold what a swap of this rule paid
function noSwapYet() {
    // Bookkeeping of the model, not contract state
    require swapOutG == 0;
}

// ---------------------------------------------------------------- which function is which

/// The five calls a user makes to change a position
definition isEnter(method f) returns bool =
    f.selector == sig:enterSingleAssetLeverage(address,uint256,uint256).selector
    || f.selector == sig:enterLeverage(address,uint256,address,uint256,uint256,bytes).selector
    || f.selector == sig:enterLeverageFromBorrow(address,address,uint256,uint256,uint256,bytes).selector;

definition isExit(method f) returns bool =
    f.selector == sig:exitLeverage(address,uint256,address,uint256,uint256,bytes).selector
    || f.selector == sig:exitSingleAssetLeverage(address,uint256).selector;

definition isOperation(method f) returns bool = f.contract == currentContract && (isEnter(f) || isExit(f));
