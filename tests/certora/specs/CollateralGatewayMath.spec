import "../helpers/Rounding.spec";

/*
 * CollateralGateway arithmetic, read from what the gateway asks Core for: the flash loan of a migration, and the vTokens
 * a withdrawal redeems. The flash loan runs the gateway's real callback. Every other outside call returns any value, and
 * the two steps inside the callback, depositing and redeeming, return any amounts.
 */

methods {
    function _.markets(address) external => NONDET;
    function _.underlying() external => underlyingG[calledContract] expect address;
    function _.asset() external => NONDET;
    function _.balanceOf(address account) external => balanceRead(calledContract, account) expect uint256;
    function _.accrueInterest() external => NONDET;
    function _.enterMarketForAccount(address, address) external => NONDET;
    function _.checkMembership(address, address) external => NONDET;
    function _.getHypotheticalAccountLiquidity(address, address, uint256, uint256) external => NONDET;
    function _.approvedDelegates(address, address) external => NONDET;
    function _.redeem(uint256, address, address) external => NONDET;
    function _.exchangeRateStored() external => rateG[calledContract] expect uint256;
    function _.exchangeRateCurrent() external => rateG[calledContract] expect uint256;
    function _.treasuryPercent() external => treasuryPercentG expect uint256;
    function _.flashLoanFeeMantissa() external => flashFeeG[calledContract] expect uint256;
    function _.redeemBehalf(address, uint256 tokens) external => recordRedeem(tokens) expect uint256;

    function _.executeOperation(address[], uint256[], uint256[], address, address, bytes) external => DISPATCHER(true);
    function _.flashLend(address, address, address, address, uint256 amount) external
        => recordFlash(amount) expect uint256;
    function _.flashSettle(address, address, address, uint256, uint256, uint256) external => NONDET;

    function _.safeTransfer(address, address, uint256) internal => NONDET;
    function _.safeTransferFrom(address, address, address, uint256) internal => NONDET;
    function _.forceApprove(address, address, uint256) internal => NONDET;
    function _depositAndSupply(address, address, address, uint256, uint256, address) internal
        returns (uint256, uint256) => NONDET;
    function _redeemToUnderlying(address, uint256, address, address) internal returns (uint256) => NONDET;
}

persistent ghost mapping(address => address) underlyingG;
/// Balances of every account but the gateway, whose own balance is any value on each read
persistent ghost mapping(address => mapping(address => uint256)) balanceG;
/// Exchange rate of each market after this block's interest, which the gateway settles before it reads the rate
persistent ghost mapping(address => uint256) rateG;
persistent ghost uint256 treasuryPercentG;
persistent ghost mapping(address => uint256) flashFeeG;

/// The flash loan asked for, and whether one ran
persistent ghost uint256 flashAskedG;
persistent ghost bool flashRanG;
/// The vTokens the gateway asked the market to redeem, and whether it asked
persistent ghost uint256 tokensAskedG;
persistent ghost bool redeemRanG;

function balanceRead(address token, address account) returns uint256 {
    uint256 own;
    return account == currentContract ? own : balanceG[token][account];
}

function recordRedeem(uint256 tokens) returns uint256 {
    uint256 code;
    tokensAskedG = tokens;
    redeemRanG = true;
    return code;
}

function recordFlash(uint256 amount) returns uint256 {
    uint256 fee;
    flashAskedG = amount;
    flashRanG = true;
    return fee;
}

/// What the market pays for `tokens`: their value at the exchange rate less the treasury cut, each rounded down
function marketPays(address vToken, mathint tokens) returns mathint {
    mathint value;
    mathint cut;
    // Both are the only numbers that fit, as computed by a Core vToken when it redeems
    require isFloor(value, tokens * rateG[vToken], ONE());
    require isFloor(cut, value * treasuryPercentG, ONE());
    return value - cut;
}

/// The vTokens a migration moves: the amount named, or the whole balance for the maximum value
function migratedTokens(env e, address vToken, uint256 amount) returns mathint {
    return amount == max_uint256 ? to_mathint(balanceG[vToken][e.msg.sender]) : to_mathint(amount);
}

/// The shares a withdrawal needs from the market: what is asked for above the caller's wallet balance
function sharesFromMarket(env e, address hub, uint256 shares) returns mathint {
    return balanceG[hub][e.msg.sender] >= shares ? 0 : shares - balanceG[hub][e.msg.sender];
}

/// A migration's flash loan plus its fee is never more than what the market pays for the migrated vTokens, so the redeem
/// covers the repayment (CollateralGateway.sol:465 to :473)
rule flashAmountIsCoveredByRedeem(env e, address vToken, uint256 amount, address vhMarket, uint256 minShares) {
    // Counts from the start of the rule
    require !flashRanG;
    // The gateway has no function that calls itself
    require e.msg.sender != currentContract;
    mathint paid = marketPays(vToken, migratedTokens(e, vToken, amount));
    supplyFromCollateral(e, vToken, amount, vhMarket, minShares);
    assert flashRanG => flashAskedG * (ONE() + flashFeeG[vToken]) <= paid * ONE();
}

rule flashAmountIsCoveredByRedeemSatisfy(env e, address vToken, uint256 amount, address vhMarket, uint256 minShares) {
    // Counts from the start of the rule
    require !flashRanG;
    mathint paid = marketPays(vToken, migratedTokens(e, vToken, amount));
    supplyFromCollateral(e, vToken, amount, vhMarket, minShares);
    satisfy flashRanG && e.msg.sender != currentContract && flashAskedG != 0 && flashFeeG[vToken] != 0
        && treasuryPercentG != 0 && flashAskedG * (ONE() + flashFeeG[vToken]) < paid * ONE();
}

/// A migration's flash loan is the largest one the redeem covers: 1 wei more, with its fee, would be too much
/// (CollateralGateway.sol:473)
rule flashAmountDustBound(env e, address vToken, uint256 amount, address vhMarket, uint256 minShares) {
    // Counts from the start of the rule
    require !flashRanG;
    // The gateway has no function that calls itself
    require e.msg.sender != currentContract;
    mathint paid = marketPays(vToken, migratedTokens(e, vToken, amount));
    supplyFromCollateral(e, vToken, amount, vhMarket, minShares);
    assert flashRanG => paid * ONE() < (flashAskedG + 1) * (ONE() + flashFeeG[vToken]);
}

/// The whole balance is migrated with the maximum value
rule flashAmountDustBoundSatisfy(env e, address vToken, uint256 amount, address vhMarket, uint256 minShares) {
    // Counts from the start of the rule
    require !flashRanG;
    supplyFromCollateral(e, vToken, amount, vhMarket, minShares);
    satisfy flashRanG && e.msg.sender != currentContract && amount == max_uint256 && flashAskedG > 1
        && flashFeeG[vToken] != 0;
}

/// A partial withdrawal redeems the fewest vTokens worth at least the shares it needs (CollateralGateway.sol:373)
rule freedVTokensRoundUp(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    // Counts from the start of the rule
    require !redeemRanG;
    // The gateway has no function that calls itself
    require e.msg.sender != currentContract;
    mathint needed = sharesFromMarket(e, underlyingG[vhMarket], shares);
    mathint held = balanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    assert redeemRanG && needed * ONE() <= held * rateG[vhMarket]
        => isCeil(tokensAskedG, needed * ONE(), rateG[vhMarket]);
}

/// Part of the shares come from the wallet and part from the market
rule freedVTokensRoundUpSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    // Counts from the start of the rule
    require !redeemRanG;
    mathint needed = sharesFromMarket(e, underlyingG[vhMarket], shares);
    withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy redeemRanG && e.msg.sender != currentContract && needed < shares && tokensAskedG != 0
        && tokensAskedG < balanceG[vhMarket][e.msg.sender] && tokensAskedG * rateG[vhMarket] > needed * ONE();
}

/// A withdrawal never asks for more vTokens than the caller holds, so rounding up cannot make it fail, and one that needs
/// more than they are worth redeems all of them (CollateralGateway.sol:372, :373)
rule freedVTokensNeverExceedBalance(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    // Counts from the start of the rule
    require !redeemRanG;
    // The gateway has no function that calls itself
    require e.msg.sender != currentContract;
    mathint needed = sharesFromMarket(e, underlyingG[vhMarket], shares);
    mathint held = balanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    assert redeemRanG => tokensAskedG <= held;
    assert redeemRanG && needed * ONE() > held * rateG[vhMarket] => tokensAskedG == held;
}

/// Rounding up reaches the last vToken of a position that is worth more than the shares needed
rule freedVTokensNeverExceedBalanceSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    // Counts from the start of the rule
    require !redeemRanG;
    mathint needed = sharesFromMarket(e, underlyingG[vhMarket], shares);
    mathint held = balanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy redeemRanG && e.msg.sender != currentContract && held > 1 && tokensAskedG == held
        && needed * ONE() < held * rateG[vhMarket];
}
