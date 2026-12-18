import "../helpers/RelativePositionManagerSummary.spec";

/*
 * RelativePositionManager closes: which checks see which amounts, what the account is told to repay and redeem, the
 * state a full close leaves, what the legs do to the stored principal, and the allowances left behind.
 *
 * The tolerance band, the minimums against the closed debt and the repay amounts are computed by two internal functions
 * that RelativePositionManagerCloseMath.spec covers. Here each one may reject the close or return any repay amount, and
 * what it was given and returned is recorded. The treasury gross up is any function of its two inputs.
 */

methods {
    function RelativePositionManager._validateProfitClose(
        IRelativePositionManager.Position storage, uint256 fraction, uint256 totalLong, uint256 minRepay
    ) internal returns (uint256) => checkProfit(fraction, totalLong, minRepay);
    function RelativePositionManager._validateLossClose(
        IRelativePositionManager.Position storage, uint256 fraction, uint256 longFirst, uint256 shortFirst,
        uint256 minFirst, uint256 minSecond
    ) internal returns (uint256) => checkLoss(fraction, longFirst, shortFirst, minFirst, minSecond);
    function RelativePositionManager._applyTreasuryGrossup(uint256 amount, uint256 percent) internal returns (uint256)
        => grossupG[amount][percent];
}

persistent ghost mapping(uint256 => mapping(uint256 => uint256)) grossupG;

/// Inputs and result of the last close check
ghost mathint checkCountG;
ghost uint256 checkedFractionG;
ghost uint256 checkedLongG;
ghost uint256 checkedShortFirstG;
ghost uint256 checkedMinFirstG;
ghost uint256 checkedMinSecondG;
ghost uint256 repayG;

function checkProfit(uint256 fraction, uint256 totalLong, uint256 minRepay) returns uint256 {
    uint256 repay;
    coreMayFail();
    checkCountG = checkCountG + 1;
    checkedFractionG = fraction;
    checkedLongG = totalLong;
    checkedMinFirstG = minRepay;
    repayG = repay;
    return repay;
}

function checkLoss(
    uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst, uint256 minSecond
) returns uint256 {
    uint256 repay;
    coreMayFail();
    checkCountG = checkCountG + 1;
    checkedFractionG = fraction;
    checkedLongG = longFirst;
    checkedShortFirstG = shortFirst;
    checkedMinFirstG = minFirst;
    checkedMinSecondG = minSecond;
    repayG = repay;
    return repay;
}

/// Any account, and two balances taken each time the code reads a position's settlement market: that account's vTokens
/// of it, and the underlying held by the long market. The last such read of a partial close comes right before the
/// second leg of a loss close, or right before the profit leg.
persistent ghost address watchedAccountG;
ghost mathint vTokensAtReadG;
ghost mathint marketCashAtReadG;

hook Sload address dsa currentContract.positions[KEY address user][KEY address long][KEY address short].dsaVToken {
    vTokensAtReadG = tokenBalanceG[dsa][watchedAccountG];
    marketCashAtReadG = tokenBalanceG[coreUnderlyingG[long]][long];
}

definition FULL() returns uint256 = 10000;

// ---------------------------------------------------------------- profit close

/// The band check sees the closed part, both long amounts added up, and the repay minimum the caller gave
/// (RelativePositionManager.sol:915)
rule profitCloseIsChecked(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    mathint checks0 = checkCountG;
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert checkCountG == checks0 + 1;
    assert checkedFractionG == fraction;
    assert checkedLongG == longRepay + longProfit;
    assert checkedMinFirstG == minRepay;
}

rule profitCloseIsCheckedSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy longRepay != 0 && longProfit != 0 && longRepay != longProfit;
}

/// The caller's account exits once, from long into short, for exactly the checked repay amount and with the checked
/// minimum, or not at all when there is nothing to repay (RelativePositionManager.sol:928)
rule profitCloseRepaysCheckedAmount(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    mathint exits0 = exitCountG;
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert exitCountG == exits0 + (repayG != 0 ? 1 : 0);
    assert repayG != 0 => !exitSingleAssetG[exits0] && exitAccountG[exits0] == account
        && exitCollateralG[exits0] == long && exitRedeemG[exits0] == longRepay
        && exitBorrowedG[exits0] == short && exitAmountG[exits0] == repayG && exitMinOutG[exits0] == minRepay;
}

rule profitCloseRepaysCheckedAmountSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy repayG != 0 && longRepay != 0 && longProfit != 0 && minRepay != repayG;
}

/// With one market for long and principal, the repay leg redeems no more than the long part, treasury cut included
/// (RelativePositionManager.sol:923)
rule profitCloseLeavesPrincipalAlone(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    // The getter only does first what the close does itself: lower principal to the account's balance
    uint256 longPart = getLongCollateralBalance(e, e.msg.sender, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert dsaOf(e.msg.sender, long, short) == long && longRepay != 0
        => grossupG[longRepay][coreTreasuryPercentG] <= longPart;
}

rule profitCloseLeavesPrincipalAloneSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy dsaOf(e.msg.sender, long, short) == long && longRepay != 0
        && grossupG[longRepay][coreTreasuryPercentG] > longRepay;
}

/// With different markets, redeemed profit is swapped for at least the caller's minimum, and the vTokens the account
/// gets for it are added to its principal (RelativePositionManager.sol:1183 to :1202)
rule profitBecomesPrincipal(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    // Scenario under test: profit has to be swapped. SwapHelper pays the settlement asset, as the signed route says
    require dsa != long && longProfit != 0 && swapOutTokenG == coreUnderlyingG[dsa];
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint minted0 = coreMintedG[dsa][account];
    mathint swaps0 = swapCountG;
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    mathint minted = coreMintedG[dsa][account] - minted0;
    assert minted > 0 && principalOf(e.msg.sender, long, short) == principal0 + minted;
    assert swapCountG > swaps0 => swapOutG >= minProfit;
    assert swapCountG == swaps0 => minProfit == 0;
}

rule profitBecomesPrincipalSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint swaps0 = swapCountG;
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy dsa != long && longProfit != 0 && swapOutTokenG == coreUnderlyingG[dsa] && swapCountG > swaps0
        && swapOutG >= minProfit && minProfit != 0 && principalOf(e.msg.sender, long, short) > principal0;
}

/// With different markets, the profit leg takes exactly the profit amount of the long asset out of the long market,
/// whatever the repay leg took before it (RelativePositionManager.sol:946, :1179)
rule profitLegRedeemsProfitAmount(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    // Scenario under test: profit has to be swapped. A full close also redeems the long that is left over
    require dsaOf(e.msg.sender, long, short) != long && longProfit != 0 && fraction != FULL();
    // Scenario under test: the market pays out the whole amount, with no treasury cut
    require coreTreasuryPercentG == 0;
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert marketCashAtReadG - tokenBalanceG[coreUnderlyingG[long]][long] == longProfit;
}

/// After a repay leg of another size
rule profitLegRedeemsProfitAmountSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy dsaOf(e.msg.sender, long, short) != long && fraction != FULL() && coreTreasuryPercentG == 0
        && repayG != 0 && longRepay != 0 && longProfit != 0 && longRepay != longProfit;
}

/// With one market for long and principal, a partial close adds the profit amount to principal, as vTokens at the
/// current exchange rate rounded down (RelativePositionManager.sol:946, :1175)
rule sameMarketProfitBecomesPrincipal(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    // Scenario under test. A full close makes every vToken principal: `fullProfitCloseLeavesNoLong`
    require dsaOf(e.msg.sender, long, short) == long && longProfit != 0 && fraction != FULL();
    // The close check first lowers principal to the account's balance: `valuationCapsPrincipal` in
    // RelativePositionManagerDeactivate.spec
    require principal0 <= tokenBalanceG[long][account];
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert principalOf(e.msg.sender, long, short) == principal0 + longProfit * 10^18 / coreRateG[long];
}

rule sameMarketProfitBecomesPrincipalSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy dsaOf(e.msg.sender, long, short) == long && fraction != FULL() && repayG != 0 && longRepay != 0
        && longRepay != longProfit && principal0 != 0 && principalOf(e.msg.sender, long, short) > principal0;
}

/// A full profit close goes through only when no short debt is left (RelativePositionManager.sol:1319)
rule fullProfitCloseLeavesNoDebt(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert fraction == FULL() => coreDebtG[short][account] == 0;
}

/// There was debt to repay
rule fullProfitCloseLeavesNoDebtSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    uint256 debt0 = coreDebtG[short][account];
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy fraction == FULL() && debt0 != 0 && coreDebtG[short][account] == 0;
}

/// After a full profit close no long is left over: with one market for both, every vToken of the account counts as
/// principal; with different markets, the long vTokens are all redeemed (RelativePositionManager.sol:1322 to :1329)
rule fullProfitCloseLeavesNoLong(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    assert fraction == FULL() && dsa == long
        => principalOf(e.msg.sender, long, short) == tokenBalanceG[long][account];
    assert fraction == FULL() && dsa != long => tokenBalanceG[long][account] == 0;
}

/// One market for both, and the principal grew
rule fullProfitCloseLeavesNoLongSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longRepay, uint256 minRepay, bytes data1,
    uint256 longProfit, uint256 minProfit, bytes data2
) {
    requirePosition(e, long, short);
    uint256 principal0 = principalOf(e.msg.sender, long, short);
    closeWithProfit(e, long, short, fraction, longRepay, minRepay, data1, longProfit, minProfit, data2);
    satisfy fraction == FULL() && dsaOf(e.msg.sender, long, short) == long
        && principalOf(e.msg.sender, long, short) > principal0;
}

// ---------------------------------------------------------------- loss close

/// A position with no short debt cannot be closed at a loss (RelativePositionManager.sol:1003)
rule lossCloseNeedsDebt(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    // Scenario under test
    require coreDebtG[short][accountOf(e.msg.sender, long, short)] == 0;
    closeWithLoss@withrevert(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert lastReverted;
}

rule lossCloseNeedsDebtSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    uint256 debt0 = coreDebtG[short][accountOf(e.msg.sender, long, short)];
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy debt0 != 0;
}

/// The band check sees the closed part, the first leg and both minimums as the caller gave them
/// (RelativePositionManager.sol:1008)
rule lossCloseIsChecked(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    mathint checks0 = checkCountG;
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert checkCountG == checks0 + 1;
    assert checkedFractionG == fraction;
    assert checkedLongG == longFirst && checkedShortFirstG == shortFirst;
    assert checkedMinFirstG == minFirst && checkedMinSecondG == minSecond;
}

rule lossCloseIsCheckedSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy longFirst != 0 && shortFirst != 0 && minFirst != minSecond && longFirst != shortFirst;
}

/// The first leg runs exactly when long is redeemed, with the caller's own amounts (RelativePositionManager.sol:1022)
rule lossCloseFirstLeg(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    mathint exits0 = exitCountG;
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert longFirst != 0 => !exitSingleAssetG[exits0] && exitAccountG[exits0] == account
        && exitCollateralG[exits0] == long && exitRedeemG[exits0] == longFirst
        && exitBorrowedG[exits0] == short && exitAmountG[exits0] == shortFirst && exitMinOutG[exits0] == minFirst;
}

rule lossCloseFirstLegSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    mathint exits0 = exitCountG;
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy longFirst != 0 && shortFirst != 0 && exitCountG == exits0 + 2;
}

/// The second leg runs exactly when the check leaves something to repay, for exactly that amount. It redeems the
/// settlement market into short, or repays in place when they are the same market (RelativePositionManager.sol:1230)
rule lossCloseSecondLeg(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    mathint second = exitCountG + (longFirst != 0 ? 1 : 0);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert exitCountG == second + (repayG != 0 ? 1 : 0);
    assert repayG != 0 => exitAccountG[second] == account && exitCollateralG[second] == dsa
        && exitBorrowedG[second] == short && exitAmountG[second] == repayG
        && exitSingleAssetG[second] == (dsa == short);
    assert repayG != 0 && dsa != short => exitRedeemG[second] == dsaSecond && exitMinOutG[second] == minSecond;
}

/// Settlement and short in one market
rule lossCloseSecondLegSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    address dsa = dsaOf(e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy repayG != 0 && dsa == short && longFirst != 0;
}

/// With one market for long and principal, the first leg stays within the long part and the second within principal,
/// treasury cut included (RelativePositionManager.sol:1594 to :1606)
rule lossCloseLegsStayInTheirParts(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    // The getter only does first what the close does itself: lower principal to the account's balance
    uint256 longPart = getLongCollateralBalance(e, e.msg.sender, long, short);
    uint256 principalPart = getSuppliedPrincipalBalance(e, e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    bool oneMarket = dsaOf(e.msg.sender, long, short) == long;
    assert oneMarket && longFirst != 0 => grossupG[longFirst][coreTreasuryPercentG] <= longPart;
    assert oneMarket && dsaSecond != 0 => grossupG[dsaSecond][coreTreasuryPercentG] <= principalPart;
}

rule lossCloseLegsStayInTheirPartsSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy dsaOf(e.msg.sender, long, short) == long && longFirst != 0 && dsaSecond != 0 && repayG != 0;
}

/// Short tokens the caller gets out of a loss close are at most what the account already held plus the tolerance times
/// both repays (RelativePositionManager.sol:1047, :1644)
rule lossCloseShortSurplusIsBounded(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    address token = coreUnderlyingG[short];
    mathint held0 = tokenBalanceG[token][accountOf(e.msg.sender, long, short)];
    mathint caller0 = tokenBalanceG[token][e.msg.sender];
    mathint tolerance = proportionalCloseTolerance();
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert (tokenBalanceG[token][e.msg.sender] - caller0 - held0) * 10000 <= (shortFirst + repayG) * tolerance;
}

/// A surplus is paid out
rule lossCloseShortSurplusIsBoundedSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    address token = coreUnderlyingG[short];
    mathint held0 = tokenBalanceG[token][accountOf(e.msg.sender, long, short)];
    mathint caller0 = tokenBalanceG[token][e.msg.sender];
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy tokenBalanceG[token][e.msg.sender] > caller0 + held0;
}

/// A full loss close goes through only when no short debt is left (RelativePositionManager.sol:1060)
rule fullLossCloseLeavesNoDebt(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    assert fraction == FULL() => coreDebtG[short][account] == 0;
}

rule fullLossCloseLeavesNoDebtSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    address account = accountOf(e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy fraction == FULL() && longFirst != 0 && repayG != 0 && coreDebtG[short][account] == 0;
}

/// With different markets for long and principal, stored principal falls by the settlement vTokens a loss close burned,
/// and to zero when more were burned than stored (RelativePositionManager.sol:1251 to :1261)
rule lossCloseLowersPrincipalByBurn(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    address dsa = dsaOf(e.msg.sender, long, short);
    // Scenario under test: only the second leg can burn settlement vTokens
    require dsa != long;
    // No Core market is its own underlying, so paying out leftover tokens never moves vTokens
    require coreUnderlyingG[dsa] != dsa;
    mathint principal0 = principalOf(e.msg.sender, long, short);
    mathint vTokens0 = tokenBalanceG[dsa][account];
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    mathint burned = vTokens0 - tokenBalanceG[dsa][account];
    assert principalOf(e.msg.sender, long, short) == (burned > principal0 ? 0 : principal0 - burned);
}

/// Both legs ran and part of the principal is left
rule lossCloseLowersPrincipalByBurnSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy dsaOf(e.msg.sender, long, short) != long && longFirst != 0 && repayG != 0
        && principalOf(e.msg.sender, long, short) < principal0 && principalOf(e.msg.sender, long, short) != 0;
}

/// With one market for both, a partial loss close lowers principal only by what the second leg burned, not the first. A
/// full one ends with every vToken of the account as principal (RelativePositionManager.sol:1230 to :1261, :1326)
rule lossCloseSharedPrincipalFallsBySecondLeg(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    address account = accountOf(e.msg.sender, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    // Scenario under test
    require dsaOf(e.msg.sender, long, short) == long;
    // Picks the account whose balance is recorded
    require watchedAccountG == account;
    // The close check first lowers principal to the account's balance: `valuationCapsPrincipal` in
    // RelativePositionManagerDeactivate.spec
    require principal0 <= tokenBalanceG[long][account];
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    mathint principal = principalOf(e.msg.sender, long, short);
    mathint burned = vTokensAtReadG - tokenBalanceG[long][account];
    assert fraction != FULL() => principal == (burned > principal0 ? 0 : principal0 - burned);
    assert fraction == FULL() => principal == tokenBalanceG[long][account];
}

/// A partial close in two legs, with part of the principal left
rule lossCloseSharedPrincipalFallsBySecondLegSatisfy(
    env e, address long, address short, uint256 fraction, uint256 longFirst, uint256 shortFirst, uint256 minFirst,
    bytes data1, uint256 dsaSecond, uint256 minSecond, bytes data2
) {
    requirePosition(e, long, short);
    mathint principal0 = principalOf(e.msg.sender, long, short);
    closeWithLoss(
        e, long, short, fraction, longFirst, shortFirst, minFirst, data1, dsaSecond, minSecond, data2
    );
    satisfy dsaOf(e.msg.sender, long, short) == long && fraction != FULL() && longFirst != 0 && repayG != 0
        && principalOf(e.msg.sender, long, short) < principal0 && principalOf(e.msg.sender, long, short) != 0;
}

// ---------------------------------------------------------------- allowances

/// A close or deactivation leaves no new allowance from the manager: the market spends the one given for the profit
/// in full (RelativePositionManager.sol:1193)
rule closeLeavesNoAllowance(
    env e, method f, address long, address short, address token, address spender
) filtered { f -> isCloseCall(f) || isDeactivateCall(f) } {
    // Holds before the first call, and after each one by this rule and `supplyLeavesNoAllowance` in
    // RelativePositionManagerOpen.spec
    require tokenAllowanceG[token][currentContract][spender] == 0;
    userCall(e, f, long, short);
    // No token has a supply of 2^256 - 1, the one amount that counts as unlimited
    require swapOutG != max_uint256;
    assert tokenAllowanceG[token][currentContract][spender] == 0;
}

/// Profit was supplied, in the two calls that can do so
rule closeLeavesNoAllowanceSatisfy(
    env e, method f, address long, address short, address market, address account
) filtered {
    f -> f.selector
            == sig:closeWithProfit(address,address,uint256,uint256,uint256,bytes,uint256,uint256,bytes).selector
        || f.selector == sig:closeWithProfitAndDeactivate(
            address,address,IRelativePositionManager.CloseWithProfitParams).selector
} {
    mathint minted0 = coreMintedG[market][account];
    userCall(e, f, long, short);
    satisfy coreMintedG[market][account] > minted0 && swapOutG != 0 && swapOutTokenG == coreUnderlyingG[market]
        && tokenAllowanceG[swapOutTokenG][currentContract][market] == 0;
}
