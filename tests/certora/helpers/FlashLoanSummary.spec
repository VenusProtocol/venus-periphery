import "CoreSummary.spec";

/*
 * Core flash loan, settled as in FlashLoanFacet.sol: the market lends the amount, the receiver's real callback runs,
 * the market pulls back at most amount plus fee and at least the fee, and whatever is unpaid becomes debt of `onBehalf`.
 * A spec that imports this file declares the `flashLend` entry itself. Use with FlashLoanModel.sol linked as the comptroller. One flash loan per call is recorded in the ghosts.
 */

methods {
    function _.executeOperation(address[], uint256[], uint256[], address, address, bytes) external => DISPATCHER(true);
    function _.flashSettle(
        address onBehalf, address receiver, address vToken, uint256 amount, uint256 fee, uint256 repayAmount
    ) external => flashSettle(onBehalf, receiver, vToken, amount, fee, repayAmount) expect void;
}

/// Last flash loan: how many ran, its caller, account, market, amount, fee and the part left as debt
ghost mathint flashCountG;
ghost address flashCallerG;
ghost address flashOnBehalfG;
ghost address flashMarketG;
ghost uint256 flashAmountG;
ghost uint256 flashFeeG;
ghost mathint flashUnpaidG;

function flashLend(address caller, address onBehalf, address receiver, address vToken, uint256 amount) returns uint256 {
    uint256 fee;
    coreMayFail();
    if (amount == 0 || !coreListedG[vToken] || (caller != onBehalf && !coreDelegateG[onBehalf][caller])) {
        revert();
    }
    flashCountG = flashCountG + 1;
    flashCallerG = caller;
    flashOnBehalfG = onBehalf;
    flashMarketG = vToken;
    flashAmountG = amount;
    flashFeeG = fee;
    coreFreshG[vToken] = true;
    tokenTransfer(coreUnderlyingG[vToken], vToken, receiver, amount);
    return fee;
}

function flashSettle(
    address onBehalf, address receiver, address vToken, uint256 amount, uint256 fee, uint256 repayAmount
) {
    mathint owed = amount + fee;
    mathint repaid = repayAmount > owed ? owed : to_mathint(repayAmount);
    if (repaid < fee) {
        revert();
    }
    tokenTransferFrom(coreUnderlyingG[vToken], vToken, receiver, vToken, assert_uint256(repaid));
    flashUnpaidG = owed - repaid;
    // Core enters a borrower that is not a member yet (PolicyFacet.sol `borrowAllowed`)
    if (flashUnpaidG > 0) {
        coreMemberG[onBehalf][vToken] = true;
    }
    // Debts of one market add up to a total that fits in uint256
    coreDebtG[vToken][onBehalf] = require_uint256(coreDebtG[vToken][onBehalf] + flashUnpaidG);
    coreBorrowedG[vToken][onBehalf] = coreBorrowedG[vToken][onBehalf] + flashUnpaidG;
    coreMoved(vToken);
}
