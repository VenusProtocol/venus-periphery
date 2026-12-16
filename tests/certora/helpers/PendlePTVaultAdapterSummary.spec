import "AcmSummary.spec";
import "CoreChecks.spec";

using PendleRouterModel as pendleRouter;

/*
 * Everything the Pendle adapter talks to: the ACM, the Core markets, the Pendle markets and the Pendle router.
 *
 * - Pendle market: its SY, PT, YT and expiry are any values that never change, and the PT is never zero, because a
 *   Pendle market is always created for a deployed PT.
 * - Router: reverts, or pulls any part of the allowance the adapter gave it, in any token. A buy delivers any amount
 *   of PT to the receiver and leaves any amount of SY and native BNB with the adapter. A sale pays any amount of any
 *   token to the receiver. The amount it reports is any value, since a custom limit router can misreport it. It does
 *   not call back into the adapter other than by sending BNB. The output token and the minimum it is asked for are
 *   only recorded: what it pays is not tied to them.
 * - The pull of the user's input may deliver less than asked (`pullFeeG`), as a fee token would.
 */

methods {
    function _.isMarketListed(address vToken) external => coreListedG[vToken] expect bool;
    function _.readTokens() external => pendleTokens(calledContract) expect (address, address, address);
    function _.expiry() external => pendleExpiryG[calledContract] expect uint256;

    function _.routerBuysPt(address caller, address receiver, address market, uint256 minPtOut) external
        => routerBuysPt(caller, receiver, market, minPtOut) expect (uint256, uint256);
    function _.routerSellsPt(
        address caller, address receiver, address source, uint256 ptIn, address tokenOut, uint256 minTokenOut
    ) external => routerSellsPt(caller, receiver, source, ptIn, tokenOut, minTokenOut) expect uint256;

    function SafeERC20.safeTransferFrom(address token, address from, address to, uint256 amount) internal
        => pullInput(token, executingContract, from, to, amount);
}

persistent ghost mapping(address => address) pendleSyG;
persistent ghost mapping(address => address) pendlePtG {
    axiom forall address market. pendlePtG[market] != 0;
}
persistent ghost mapping(address => address) pendleYtG;
persistent ghost mapping(address => uint256) pendleExpiryG;

/// Part of a pulled input that never arrives, per token
persistent ghost mapping(address => uint256) pullFeeG;

/// The token the router pulls and the token it pays out on a sale
persistent ghost address routerInTokenG;
persistent ghost address routerOutTokenG;

/// What the router was asked and what it moved, last call
ghost address routerReceiverG;
/// The Pendle market, or the YT on a redemption at maturity
ghost address routerSourceG;
ghost uint256 routerPtInG;
/// The smallest output the router was asked for, and on a sale the token it was asked to pay in
ghost uint256 routerMinOutG;
ghost address routerAskedTokenG;
ghost uint256 routerPulledG;
ghost uint256 routerPtOutG;
ghost uint256 routerSyOutG;
ghost uint256 routerNativeOutG;
ghost uint256 routerPaidG;

function pendleTokens(address market) returns (address, address, address) {
    return (pendleSyG[market], pendlePtG[market], pendleYtG[market]);
}

function pullInput(address token, address spender, address from, address to, uint256 amount) {
    uint256 fee = pullFeeG[token];
    if (fee > amount) {
        revert();
    }
    tokenTransferFrom(token, spender, from, to, amount);
    tokenBalanceG[token][to] = assert_uint256(tokenBalanceG[token][to] - fee);
}

/// `tokenTransferFrom` reverts above the allowance, so the pull is any amount up to it
function routerPulls(address caller) {
    bool fails;
    uint256 pulled;
    if (fails) {
        revert();
    }
    tokenTransferFrom(routerInTokenG, pendleRouter, caller, pendleRouter, pulled);
    routerPulledG = pulled;
}

function routerBuysPt(address caller, address receiver, address market, uint256 minPtOut) returns (uint256, uint256) {
    uint256 ptOut;
    uint256 syOut;
    uint256 nativeOut;
    uint256 reported;
    routerPulls(caller);
    tokenTransfer(pendlePtG[market], pendleRouter, receiver, ptOut);
    tokenTransfer(pendleSyG[market], pendleRouter, caller, syOut);
    routerReceiverG = receiver;
    routerSourceG = market;
    routerMinOutG = minPtOut;
    routerPtOutG = ptOut;
    routerSyOutG = syOut;
    routerNativeOutG = nativeOut;
    return (nativeOut, reported);
}

function routerSellsPt(
    address caller, address receiver, address source, uint256 ptIn, address tokenOut, uint256 minTokenOut
) returns uint256 {
    uint256 paid;
    uint256 reported;
    routerPulls(caller);
    tokenTransfer(routerOutTokenG, pendleRouter, receiver, paid);
    routerReceiverG = receiver;
    routerSourceG = source;
    routerPtInG = ptIn;
    routerAskedTokenG = tokenOut;
    routerMinOutG = minTokenOut;
    routerPaidG = paid;
    return reported;
}
