import "setup.spec";

/*
 * Swaps, assuming the keeper key and the backend signer are both stolen: the route is any SwapHelper multicall,
 * and the stand-in SwapHelper can move any tokens it holds and call back into SmartDCA.
 */

/// A keeper swap takes `stableIn` off the stable left, takes no more stable than that from SmartDCA, books exactly
/// the asset that arrived, and lowers no other token SmartDCA holds
rule keeperSwapMovesOnlyItsOwnTokens(
    env e,
    uint32 p,
    uint256 stableIn,
    uint256 quotedOut,
    bytes swapData,
    address other
) {
    requireSaneSetup();
    requireKnownPair(p);
    require lastSettled(p) < max_uint32;
    uint32 next = require_uint32(lastSettled(p) + 1);
    address stable = pairStable(p);
    address asset = pairAsset(p);
    require other != stable && other != asset;

    uint256 toSwapBefore = roundStableToSwap(p, next);
    uint256 boughtBefore = roundAssetBought(p, next);
    uint256 stableBalBefore = bal[stable][currentContract];
    uint256 assetBalBefore = bal[asset][currentContract];
    uint256 otherBalBefore = bal[other][currentContract];

    swapRoundPart(e, p, stableIn, quotedOut, swapData);

    assert toSwapBefore - roundStableToSwap(p, next) == to_mathint(stableIn);
    assert stableBalBefore - bal[stable][currentContract] <= to_mathint(stableIn);
    assert roundAssetBought(p, next) - boughtBefore == bal[asset][currentContract] - assetBalBefore;
    assert bal[other][currentContract] >= otherBalBefore;
}

/// A keeper swap books at least the oracle value of its stable less the allowed band, whatever quote is passed
rule keeperSwapPaysAtLeastTheOracleFloor(env e, uint32 p, uint256 stableIn, uint256 quotedOut, bytes swapData) {
    requireSaneSetup();
    requireKnownPair(p);
    require lastSettled(p) < max_uint32;
    uint32 next = require_uint32(lastSettled(p) + 1);
    require maxOracleDeviationBps() < 10000;

    mathint floor = oracleValue(p, stableIn) * (10000 - maxOracleDeviationBps()) / 10000;
    uint256 boughtBefore = roundAssetBought(p, next);

    swapRoundPart(e, p, stableIn, quotedOut, swapData);

    assert roundAssetBought(p, next) - boughtBefore >= floor;
}

/// A `forceBuy` fill takes `stableOut` off the stable left and sends it to the caller, books exactly the asset that
/// arrived, and that asset is at least the oracle value of `stableOut` less `forceBuyMaxDeviationBps`
rule forceBuyFillPaysAtLeastTheOracleFloor(env e, uint32 p, uint256 stableOut, uint256 assetIn) {
    requireSaneSetup();
    requireKnownPair(p);
    require lastSettled(p) < max_uint32;
    uint32 next = require_uint32(lastSettled(p) + 1);
    address stable = pairStable(p);
    address asset = pairAsset(p);
    require e.msg.sender != currentContract;
    // A started round with stable left after this fill, so the call neither starts nor settles the round
    require roundStableRedeemed(p, next) != 0;
    require stableOut != 0 && stableOut < roundStableToSwap(p, next);

    mathint floor = oracleValue(p, stableOut) * (10000 - forceBuyMaxDeviationBps()) / 10000;
    uint256 toSwapBefore = roundStableToSwap(p, next);
    uint256 boughtBefore = roundAssetBought(p, next);
    uint256 assetBalBefore = bal[asset][currentContract];
    uint256 callerStableBefore = bal[stable][e.msg.sender];

    forceBuy(e, p, stableOut, assetIn);

    assert toSwapBefore - roundStableToSwap(p, next) == to_mathint(stableOut);
    assert bal[stable][e.msg.sender] - callerStableBefore == to_mathint(stableOut);
    assert roundAssetBought(p, next) - boughtBefore == bal[asset][currentContract] - assetBalBefore;
    assert roundAssetBought(p, next) - boughtBefore >= floor;
}

/// Every call in a route that goes through names only allowed routers for `genericCall` and `approveMax`, and
/// `sweep` sends only the pair's stable or asset, only to SmartDCA
rule keeperRouteOnlyReachesAllowedRouters(
    env e,
    uint32 p,
    uint256 stableIn,
    uint256 quotedOut,
    bytes swapData,
    uint256 i
) {
    requireSaneSetup();
    requireKnownPair(p);

    swapRoundPart(e, p, stableIn, quotedOut, swapData);

    require i < swapHelperMock.callsSeen();
    uint32 selector = swapHelperMock.selectorAt(i);
    address first = swapHelperMock.firstArgAt(i);
    address second = swapHelperMock.secondArgAt(i);
    assert selector == GENERIC_CALL() => allowedRouters(first);
    assert selector == APPROVE_MAX() => allowedRouters(second);
    assert selector == SWEEP() => ((first == pairStable(p) || first == pairAsset(p)) && second == currentContract);
}

/// A call back into any SmartDCA money function during a swap fails
rule swapCallbackCannotReenter(env e, uint32 p, uint256 stableIn, uint256 quotedOut, bytes swapData) {
    requireSaneSetup();
    requireKnownPair(p);
    // A call back to any other address does not reach SmartDCA
    require swapHelperMock.callbackTarget() == currentContract;

    swapRoundPart(e, p, stableIn, quotedOut, swapData);

    assert (swapHelperMock.doCallback() && isMoneySelector(swapHelperMock.callbackSelector())) =>
        !swapHelperMock.callbackSucceeded();
}

/// No call leaves an approval from SmartDCA open: what it approves, the Hub or vToken spends in full
rule noApprovalLeftOpen(env e, method f, calldataarg args, address token, address spender) filtered {
    f -> !isExcluded(f)
} {
    requireSaneSetup();
    require allowanceG[token][currentContract][spender] == 0;

    f(e, args);

    assert allowanceG[token][currentContract][spender] == 0;
}
