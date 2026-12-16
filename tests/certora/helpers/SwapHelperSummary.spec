import "TokenSummary.spec";

using SwapHelperModel as swapHelperModel;

/*
 * SwapHelper as the plan trusts it: a signed list pays any amount of one token to the contract that called, or the call
 * reverts. It moves nothing else of the caller. `swapOutTokenG` is any token; a rule that needs it to be the token the
 * user asked for says so.
 */

methods {
    function _.swapPays(address caller) external => swapPays(caller) expect void;
}

persistent ghost address swapOutTokenG;
/// Swaps run so far and the last amount paid out
ghost mathint swapCountG;
ghost uint256 swapOutG;

function swapPays(address caller) {
    bool fails;
    uint256 amount;
    if (fails) {
        revert();
    }
    swapCountG = swapCountG + 1;
    swapOutG = amount;
    tokenTransfer(swapOutTokenG, swapHelperModel, caller, amount);
}
