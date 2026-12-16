import "CoreChecks.spec";

using WbnbModel as wbnbModel;

/*
 * Ledger side of NativeModels.sol.
 *
 * - WBNB: one wrapped token for each wei sent in, one wei back for each token burned from the caller.
 * - vBNB: `mint` gives its caller any number of vTokens. `repayBorrowBehalf` lowers the borrower's debt by the value
 *   sent, and reverts when that is more than the debt. Both may also revert for any other reason.
 */

methods {
    function _.wrapCredit(address to, uint256 amount) external => wrapCredit(calledContract, to, amount) expect void;
    function _.wrapBurn(address from, uint256 amount) external => wrapBurn(calledContract, from, amount) expect void;
    function _.nativeMint(address minter) external => nativeMint(calledContract, minter) expect void;
    function _.nativeRepay(address borrower, uint256 amount) external
        => nativeRepay(calledContract, borrower, amount) expect void;
}

function wrapCredit(address wrapped, address to, uint256 amount) {
    // All wrapped BNB is backed by native BNB, whose supply fits in uint256
    tokenBalanceG[wrapped][to] = require_uint256(tokenBalanceG[wrapped][to] + amount);
}

function wrapBurn(address wrapped, address from, uint256 amount) {
    if (tokenBalanceG[wrapped][from] < amount) {
        revert();
    }
    tokenBalanceG[wrapped][from] = assert_uint256(tokenBalanceG[wrapped][from] - amount);
}

function nativeMint(address vToken, address minter) {
    uint256 minted;
    coreMayFail();
    // vToken balances add up to a total supply that fits in uint256
    tokenBalanceG[vToken][minter] = require_uint256(tokenBalanceG[vToken][minter] + minted);
    coreMintedG[vToken][minter] = coreMintedG[vToken][minter] + minted;
    coreMoved(vToken);
}

function nativeRepay(address vToken, address borrower, uint256 amount) {
    coreMayFail();
    if (amount > coreDebtG[vToken][borrower]) {
        revert();
    }
    coreDebtG[vToken][borrower] = assert_uint256(coreDebtG[vToken][borrower] - amount);
    coreRepaidG[vToken][borrower] = coreRepaidG[vToken][borrower] + amount;
    coreMoved(vToken);
}
