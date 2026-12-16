import "../helpers/Rounding.spec";

/*
 * LeverageStrategiesManager treasury gross up on the real exit handlers: how much underlying they ask the market to
 * redeem so that the amount they need is left after the treasury cut. Every outside call returns any value, and the
 * swap returns any amount.
 */

methods {
    function _.treasuryPercent() external => treasuryPercentG expect uint256;
    function _.underlying() external => NONDET;
    function _.borrowBalanceCurrent(address) external => NONDET;
    function _.repayBorrowBehalf(address, uint256) external => NONDET;
    function _.balanceOfUnderlying(address account) external
        => suppliedValueG[calledContract][account] expect uint256;
    function _.redeemUnderlyingBehalf(address, uint256 amount) external => recordRedeem(amount) expect uint256;

    function _.forceApprove(address, address, uint256) internal => NONDET;
    function LeverageStrategiesManager._performSwap(address, uint256, address, uint256, bytes calldata) internal
        returns (uint256) => NONDET;
}

persistent ghost uint256 treasuryPercentG;
persistent ghost mapping(address => mapping(address => uint256)) suppliedValueG;
/// The amount the handler asked the market to redeem
persistent ghost uint256 redeemAskedG;

function recordRedeem(uint256 amount) returns uint256 {
    uint256 code;
    redeemAskedG = amount;
    return code;
}

/// An exit with a swap redeems the smallest amount that leaves the collateral to swap after the treasury cut
/// (LeverageStrategiesManager.sol:612 to :615)
rule exitCollateralGrossupRoundsUp(
    env e, address user, address collateral, uint256 amount, address borrowMarket, uint256 flash, uint256 fee, bytes data
) {
    handleExitCollateral(e, user, collateral, amount, borrowMarket, flash, fee, data);
    assert isCeil(redeemAskedG, amount * ONE(), ONE() - treasuryPercentG);
}

rule exitCollateralGrossupRoundsUpSatisfy(
    env e, address user, address collateral, uint256 amount, address borrowMarket, uint256 flash, uint256 fee, bytes data
) {
    handleExitCollateral(e, user, collateral, amount, borrowMarket, flash, fee, data);
    satisfy treasuryPercentG != 0 && redeemAskedG > amount
        && redeemAskedG * (ONE() - treasuryPercentG) > amount * ONE();
}

/// An exit without a swap redeems the smallest amount that leaves the flash loan plus its fee after the treasury cut,
/// or the user's whole supply when that is smaller (LeverageStrategiesManager.sol:685 to :694)
rule exitSingleAssetGrossupRoundsUp(env e, address user, address market, uint256 flash, uint256 fee) {
    handleExitSingleAsset(e, user, market, flash, fee);
    mathint kept = ONE() - treasuryPercentG;
    mathint owed = (flash + fee) * ONE();
    assert redeemAskedG <= suppliedValueG[market][user];
    assert redeemAskedG < suppliedValueG[market][user] => redeemAskedG * kept >= owed;
    assert (redeemAskedG - 1) * kept < owed;
}

rule exitSingleAssetGrossupRoundsUpSatisfy(env e, address user, address market, uint256 flash, uint256 fee) {
    handleExitSingleAsset(e, user, market, flash, fee);
    satisfy treasuryPercentG != 0 && fee != 0 && redeemAskedG < suppliedValueG[market][user]
        && redeemAskedG * (ONE() - treasuryPercentG) > (flash + fee) * ONE();
}
