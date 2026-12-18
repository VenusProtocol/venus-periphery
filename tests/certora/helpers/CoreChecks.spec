import "CoreSummary.spec";

/*
 * The Core calls some specs answer in their own way: the underlying redeem, the borrow, the market listing and the
 * market entry. Import this file for the plain version, which checks the delegation as Core does. A spec with its own
 * version imports CoreSummary.spec and declares these entries itself.
 */

methods {
    function _.redeemUnderlyingBehalf(address redeemer, uint256 amount) external with (env e)
        => coreRedeemUnderlyingBehalf(calledContract, e.msg.sender, redeemer, amount) expect uint256;
    function _.borrowBehalf(address borrower, uint256 amount) external with (env e)
        => coreBorrowBehalf(calledContract, e.msg.sender, borrower, amount) expect uint256;
    function _.markets(address vToken) external => coreMarkets(calledContract, vToken) expect (bool, uint256, bool);
    function _.enterMarketBehalf(address account, address vToken) external with (env e)
        => coreEnterBehalf(e.msg.sender, account, vToken) expect uint256;
}
