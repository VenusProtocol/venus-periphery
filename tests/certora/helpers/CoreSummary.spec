import "TokenSummary.spec";

/*
 * Core pool model: the comptroller and every vToken, as proved in the Core Pool specs.
 *
 * - vToken balances live in the token ledger (`tokenBalanceG[vToken][account]`), debts in `coreDebtG`. Both the debt
 *   and the exchange rate are the values after this block's interest, so every accrued read in a block agrees. The
 *   stored rate equals it only after the market was accrued (`coreFreshG`); before that it is any other value.
 * - A market call reverts, returns a nonzero error code and moves nothing, or succeeds. Every call that moves funds may
 *   leave the exchange rate at any value.
 * - The behalf redeems and the behalf borrow need the owner's delegation, also when the owner calls, and pay the caller.
 * - `mintBehalf` pulls exactly the amount and mints any number of vTokens. `redeemBehalf` burns exactly the tokens named
 *   and pays any amount. `redeemUnderlyingBehalf` burns any number and pays the amount less the treasury cut, rounded
 *   up for the redeemer. `repayBorrowBehalf` pulls the smaller of the amount and the debt.
 * - Core sends the treasury cut of a redeem to its treasury. This model leaves the cut in the market, so rules on the
 *   balances of other accounts, or on everything a market pays out, hold at a treasury percent of 0, the live value.
 * - Oracle prices, collateral factors, the treasury percent and the shortfall are any value. Shortfall is read again
 *   after each market call and each accruing read, so it can change with every one of them.
 */

methods {
    function _.underlying() external => coreUnderlyingG[calledContract] expect address;
    function _.accrueInterest() external => coreAccrue(calledContract) expect uint256;
    function _.exchangeRateCurrent() external => coreRateCurrent(calledContract) expect uint256;
    function _.exchangeRateStored() external => coreRateStored(calledContract) expect uint256;
    function _.borrowBalanceCurrent(address account) external
        => coreDebtCurrent(calledContract, account) expect uint256;
    function _.balanceOfUnderlying(address account) external
        => coreBalanceOfUnderlying(calledContract, account) expect uint256;
    function _.mintBehalf(address receiver, uint256 amount) external with (env e)
        => coreMintBehalf(calledContract, e.msg.sender, receiver, amount) expect uint256;
    function _.redeemBehalf(address redeemer, uint256 tokens) external with (env e)
        => coreRedeemBehalf(calledContract, e.msg.sender, redeemer, tokens) expect uint256;
    function _.repayBorrowBehalf(address borrower, uint256 amount) external with (env e)
        => coreRepayBehalf(calledContract, e.msg.sender, borrower, amount) expect uint256;

    function _.treasuryPercent() external => coreTreasuryPercentG expect uint256;
    function _.approvedDelegates(address owner, address delegate) external => coreDelegateG[owner][delegate] expect bool;
    function _.checkMembership(address account, address vToken) external => coreMemberG[account][vToken] expect bool;
}

persistent ghost mapping(address => address) coreUnderlyingG;
persistent ghost mapping(address => bool) coreListedG;
persistent ghost mapping(address => uint256) coreCFG;
persistent ghost uint256 coreTreasuryPercentG {
    // The Core comptroller rejects a treasury percent of 1e18 or more
    axiom coreTreasuryPercentG < 10^18;
}

ghost mapping(address => mapping(address => bool)) coreDelegateG;
ghost mapping(address => mapping(address => bool)) coreMemberG;
/// Debt and exchange rate after this block's interest
ghost mapping(address => mapping(address => uint256)) coreDebtG;
ghost mapping(address => uint256) coreRateG;
ghost mapping(address => uint256) coreStaleRateG;
ghost mapping(address => bool) coreFreshG;
/// Liquidity check answer per account, any value again after each market call
ghost mapping(address => uint256) coreShortfallG;
ghost mapping(address => uint256) coreLiquidityErrorG;

/// Totals since the start of the rule, per market and account
ghost mapping(address => mapping(address => mathint)) coreMintedG;
ghost mapping(address => mapping(address => mathint)) coreBorrowedG;
ghost mapping(address => mapping(address => mathint)) coreRepaidG;

function coreMayFail() {
    bool fails;
    if (fails) {
        revert();
    }
}

/// Every account's liquidity and the market's rate can differ after the call
function coreMoved(address vToken) {
    uint256 rate;
    coreFreshG[vToken] = true;
    coreRateG[vToken] = rate;
    havoc coreShortfallG;
    havoc coreLiquidityErrorG;
}

function coreAccrue(address vToken) returns uint256 {
    uint256 code;
    coreMayFail();
    if (code == 0) {
        coreFreshG[vToken] = true;
        havoc coreShortfallG;
        havoc coreLiquidityErrorG;
    }
    return code;
}

/// A read that accrues the market can change every account's liquidity
function coreAccruingRead(address vToken) {
    coreMayFail();
    coreFreshG[vToken] = true;
    havoc coreShortfallG;
    havoc coreLiquidityErrorG;
}

function coreRateCurrent(address vToken) returns uint256 {
    coreAccruingRead(vToken);
    return coreRateG[vToken];
}

function coreRateStored(address vToken) returns uint256 {
    return coreFreshG[vToken] ? coreRateG[vToken] : coreStaleRateG[vToken];
}

function coreDebtCurrent(address vToken, address account) returns uint256 {
    coreAccruingRead(vToken);
    return coreDebtG[vToken][account];
}

function coreBalanceOfUnderlying(address vToken, address account) returns uint256 {
    uint256 value;
    coreAccruingRead(vToken);
    // Balance times rate, rounded down (VToken.sol `balanceOfUnderlying`)
    require value * 10^18 <= tokenBalanceG[vToken][account] * coreRateG[vToken]
        && (value + 1) * 10^18 > tokenBalanceG[vToken][account] * coreRateG[vToken];
    return value;
}

function coreMintBehalf(address vToken, address payer, address receiver, uint256 amount) returns uint256 {
    uint256 code;
    uint256 minted;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    tokenTransferFrom(coreUnderlyingG[vToken], vToken, payer, vToken, amount);
    // vToken balances add up to a total supply that fits in uint256
    tokenBalanceG[vToken][receiver] = require_uint256(tokenBalanceG[vToken][receiver] + minted);
    coreMintedG[vToken][receiver] = coreMintedG[vToken][receiver] + minted;
    coreMoved(vToken);
    return 0;
}

function coreBurn(address vToken, address caller, address redeemer, uint256 tokens) {
    if (!coreDelegateG[redeemer][caller] || tokenBalanceG[vToken][redeemer] < tokens) {
        revert();
    }
    tokenBalanceG[vToken][redeemer] = assert_uint256(tokenBalanceG[vToken][redeemer] - tokens);
}

function coreRedeemBehalf(address vToken, address caller, address redeemer, uint256 tokens) returns uint256 {
    uint256 code;
    uint256 paid;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    coreBurn(vToken, caller, redeemer, tokens);
    tokenTransfer(coreUnderlyingG[vToken], vToken, caller, paid);
    coreMoved(vToken);
    return 0;
}

function coreRedeemUnderlyingBehalf(address vToken, address caller, address redeemer, uint256 amount) returns uint256 {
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
    coreBurn(vToken, caller, redeemer, burned);
    tokenTransfer(coreUnderlyingG[vToken], vToken, caller, require_uint256(amount - cut));
    coreMoved(vToken);
    return 0;
}

function coreBorrowBehalf(address vToken, address caller, address borrower, uint256 amount) returns uint256 {
    uint256 code;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    if (!coreDelegateG[borrower][caller]) {
        revert();
    }
    // Core enters a borrower that is not a member yet (PolicyFacet.sol `borrowAllowed`)
    coreMemberG[borrower][vToken] = true;
    // Debts of one market add up to a total that fits in uint256
    coreDebtG[vToken][borrower] = require_uint256(coreDebtG[vToken][borrower] + amount);
    coreBorrowedG[vToken][borrower] = coreBorrowedG[vToken][borrower] + amount;
    tokenTransfer(coreUnderlyingG[vToken], vToken, caller, amount);
    coreMoved(vToken);
    return 0;
}

function coreRepayBehalf(address vToken, address payer, address borrower, uint256 amount) returns uint256 {
    uint256 code;
    coreMayFail();
    if (code != 0) {
        return code;
    }
    uint256 repaid = amount < coreDebtG[vToken][borrower] ? amount : coreDebtG[vToken][borrower];
    tokenTransferFrom(coreUnderlyingG[vToken], vToken, payer, vToken, repaid);
    coreDebtG[vToken][borrower] = assert_uint256(coreDebtG[vToken][borrower] - repaid);
    coreRepaidG[vToken][borrower] = coreRepaidG[vToken][borrower] + repaid;
    coreMoved(vToken);
    return 0;
}

function coreMarkets(address comptroller, address vToken) returns (bool, uint256, bool) {
    bool isVenus;
    return (coreListedG[vToken], coreCFG[vToken], isVenus);
}

function coreEnterBehalf(address caller, address account, address vToken) returns uint256 {
    uint256 code;
    if (caller != account && !coreDelegateG[account][caller]) {
        revert();
    }
    if (code == 0) {
        coreMemberG[account][vToken] = true;
        havoc coreShortfallG;
        havoc coreLiquidityErrorG;
    }
    return code;
}

function coreBorrowingPower(address account) returns (uint256, uint256, uint256) {
    uint256 liquidity;
    return (coreLiquidityErrorG[account], liquidity, coreShortfallG[account]);
}
