import "../helpers/CollateralGatewaySummary.spec";

/*
 * CollateralGateway flows: what each user call takes, whom it pays, the caller's minimums, when the flash loan runs and
 * how it is repaid.
 *
 * The gateway may already hold any token when a call starts, and the migration state in transient storage may hold
 * anything. Core, the hub, the spoke pools and the registry are modelled in CollateralGatewaySummary.spec, and the
 * flash loan runs the gateway's real callback. Arrays hold up to two entries.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function migrationUser() external returns (address) envfree;
    function migrationVToken() external returns (address) envfree;
    function migrationHub() external returns (address) envfree;
    function migrationAsset() external returns (address) envfree;
    function migrationVhMarket() external returns (address) envfree;
}

// ---------------------------------------------------------------- supplyFromWallet

/// A wallet supply takes exactly `assets` of the hub's asset from the caller and no other token
/// (CollateralGateway.sol:90)
rule walletSupplyTakesExactlyTheAssets(
    env e, uint256 assets, address vhMarket, uint256 minShares, address token
) {
    coreCallSetup(e, vhMarket);
    address asset = hubAssetG[coreUnderlyingG[vhMarket]];
    mathint balance0 = tokenBalanceG[token][e.msg.sender];
    supplyFromWallet(e, assets, vhMarket, minShares);
    assert token != vhMarket => tokenBalanceG[token][e.msg.sender] == balance0 - (token == asset ? assets : 0);
}

rule walletSupplyTakesExactlyTheAssetsSatisfy(env e, uint256 assets, address vhMarket, uint256 minShares) {
    coreCallSetup(e, vhMarket);
    address asset = hubAssetG[coreUnderlyingG[vhMarket]];
    uint256 balance0 = tokenBalanceG[asset][e.msg.sender];
    supplyFromWallet(e, assets, vhMarket, minShares);
    satisfy assets != 0 && balance0 > assets;
}

/// A wallet supply credits vh vTokens to the caller and to nobody else (CollateralGateway.sol:95, :314)
rule walletSupplyCreditsOnlyTheCaller(
    env e, uint256 assets, address vhMarket, uint256 minShares, address account
) {
    coreCallSetup(e, vhMarket);
    uint256 balance0 = tokenBalanceG[vhMarket][account];
    supplyFromWallet(e, assets, vhMarket, minShares);
    assert account == e.msg.sender
        ? tokenBalanceG[vhMarket][account] > balance0
        : tokenBalanceG[vhMarket][account] == balance0;
}

rule walletSupplyCreditsOnlyTheCallerSatisfy(env e, uint256 assets, address vhMarket, uint256 minShares) {
    coreCallSetup(e, vhMarket);
    uint256 balance0 = tokenBalanceG[vhMarket][e.msg.sender];
    supplyFromWallet(e, assets, vhMarket, minShares);
    satisfy balance0 != 0 && tokenBalanceG[vhMarket][e.msg.sender] > balance0;
}

/// A wallet supply returns the shares the hub minted, at least `minShares`, and all of them reach the vh market
/// (CollateralGateway.sol:310 to :314)
rule walletSupplySuppliesAllSharesAboveMinimum(env e, uint256 assets, address vhMarket, uint256 minShares) {
    coreCallSetup(e, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    mathint minted0 = hubMintedG[hub];
    mathint supplied0 = tokenBalanceG[hub][vhMarket];
    uint256 shares = supplyFromWallet(e, assets, vhMarket, minShares);
    assert shares >= minShares;
    assert hubMintedG[hub] - minted0 == to_mathint(shares);
    assert tokenBalanceG[hub][vhMarket] - supplied0 == to_mathint(shares);
}

/// The minimum is met with nothing to spare
rule walletSupplySuppliesAllSharesAboveMinimumSatisfy(
    env e, uint256 assets, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    uint256 shares = supplyFromWallet(e, assets, vhMarket, minShares);
    satisfy shares == minShares && minShares != 0;
}

/// A wallet supply changes no token balance of the gateway or of any account other than the caller, the hub and the vh
/// market
rule walletSupplyLeavesOthersUnchanged(
    env e, uint256 assets, address vhMarket, uint256 minShares, address token, address account
) {
    coreCallSetup(e, vhMarket);
    // The three parties whose balances the call is meant to move
    require account != e.msg.sender && account != vhMarket && account != coreUnderlyingG[vhMarket];
    uint256 balance0 = tokenBalanceG[token][account];
    supplyFromWallet(e, assets, vhMarket, minShares);
    assert tokenBalanceG[token][account] == balance0;
}

/// The gateway already held the asset and hub shares
rule walletSupplyLeavesOthersUnchangedSatisfy(env e, uint256 assets, address vhMarket, uint256 minShares) {
    coreCallSetup(e, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    supplyFromWallet(e, assets, vhMarket, minShares);
    satisfy tokenBalanceG[hubAssetG[hub]][currentContract] != 0 && tokenBalanceG[hub][currentContract] != 0;
}

// ---------------------------------------------------------------- supplyFromCollateral

/// A supply from collateral redeems exactly the requested source vTokens of the caller, or all of them for the maximum
/// value, and lowers no other balance of the caller (CollateralGateway.sol:120, :137, :231)
rule collateralSupplyTakesOnlySourceVTokens(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address token
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint held0 = tokenBalanceG[vToken][e.msg.sender];
    mathint balance0 = tokenBalanceG[token][e.msg.sender];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert tokenBalanceG[vToken][e.msg.sender] == (vTokenAmount == max_uint256 ? 0 : held0 - vTokenAmount);
    assert token != vToken => tokenBalanceG[token][e.msg.sender] >= balance0;
}

/// Part of the position moves and the caller gets change from the flash loan
rule collateralSupplyTakesOnlySourceVTokensSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    address asset = coreUnderlyingG[vToken];
    uint256 balance0 = tokenBalanceG[asset][e.msg.sender];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy tokenBalanceG[vToken][e.msg.sender] != 0 && tokenBalanceG[asset][e.msg.sender] > balance0;
}

/// A supply from collateral credits vh vTokens to the caller and to nobody else (CollateralGateway.sol:138, :222)
rule collateralSupplyCreditsOnlyTheCaller(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address account
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    uint256 balance0 = tokenBalanceG[vhMarket][account];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert account == e.msg.sender
        ? tokenBalanceG[vhMarket][account] > balance0
        : tokenBalanceG[vhMarket][account] == balance0;
}

/// Through the flash loan
rule collateralSupplyCreditsOnlyTheCallerSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint flashes0 = flashCountG;
    uint256 balance0 = tokenBalanceG[vhMarket][e.msg.sender];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy flashCountG > flashes0 && tokenBalanceG[vhMarket][e.msg.sender] > balance0;
}

/// A supply from collateral returns the shares the hub minted, at least `minShares`, and all of them reach the vh
/// market, with or without the flash loan (CollateralGateway.sol:135, :138)
rule collateralSupplySuppliesAllSharesAboveMinimum(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    mathint minted0 = hubMintedG[hub];
    mathint supplied0 = tokenBalanceG[hub][vhMarket];
    uint256 shares = supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert shares >= minShares;
    assert hubMintedG[hub] - minted0 == to_mathint(shares);
    assert tokenBalanceG[hub][vhMarket] - supplied0 == to_mathint(shares);
}

/// Through the flash loan, with the minimum met exactly
rule collateralSupplySuppliesAllSharesAboveMinimumSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint flashes0 = flashCountG;
    uint256 shares = supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy flashCountG > flashes0 && shares == minShares && minShares != 0;
}

/// A supply from collateral changes no token balance of any account other than the caller, the hub and the two markets,
/// and no source vTokens of anyone but the caller. Holds at a treasury percent of 0, the live value
rule collateralSupplyLeavesOthersUnchanged(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address token, address account
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    // The gateway has its own rule, `collateralSupplyKeepsGatewayBalances`
    require account != e.msg.sender && account != currentContract;
    uint256 balance0 = tokenBalanceG[token][account];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert token == vToken || (account != vToken && account != vhMarket && account != coreUnderlyingG[vhMarket])
        => tokenBalanceG[token][account] == balance0;
}

rule collateralSupplyLeavesOthersUnchangedSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address account
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint flashes0 = flashCountG;
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy flashCountG > flashes0 && account != e.msg.sender && tokenBalanceG[vToken][account] != 0;
}

/// A supply from collateral leaves every token balance of the gateway as it was. A redeem that pays less than the loan
/// and its fee would have to be topped up from the gateway's own tokens, and reverts (CollateralGateway.sol:141)
rule collateralSupplyKeepsGatewayBalances(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address token
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    uint256 balance0 = tokenBalanceG[token][currentContract];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert tokenBalanceG[token][currentContract] == balance0;
}

/// The gateway already held the asset when the flash loan ran
rule collateralSupplyKeepsGatewayBalancesSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint flashes0 = flashCountG;
    uint256 balance0 = tokenBalanceG[coreUnderlyingG[vToken]][currentContract];
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy flashCountG > flashes0 && flashFeeG != 0 && balance0 != 0;
}

/// The flash loan runs exactly when the caller entered the source market and Core answers that redeeming the same
/// number of vTokens first would leave a shortfall (CollateralGateway.sol:134, :443 to :455)
rule flashLoanOnlyWhenRedeemingFirstFallsShort(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    uint256 redeemed = vTokenAmount == max_uint256 ? tokenBalanceG[vToken][e.msg.sender] : vTokenAmount;
    bool entered = coreMemberG[e.msg.sender][vToken];
    mathint flashes0 = flashCountG;
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    assert flashCountG - flashes0
        == (entered && shortfallIfRedeemedG[e.msg.sender][vToken][redeemed] != 0 ? 1 : 0);
}

/// The whole position moves through the flash loan
rule flashLoanOnlyWhenRedeemingFirstFallsShortSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    mathint flashes0 = flashCountG;
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy vTokenAmount == max_uint256 && flashCountG == flashes0 + 1 && flashAmountG != 0;
}

/// The same supply can also go through without the flash loan, for a caller who entered the source market
rule flashLoanOnlyWhenRedeemingFirstFallsShortDirectSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    coreCallSetup(e, vhMarket);
    sourceMarketSetup(e, vToken, vhMarket);
    bool entered = coreMemberG[e.msg.sender][vToken];
    mathint flashes0 = flashCountG;
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy entered && flashCountG == flashes0;
}

// ---------------------------------------------------------------- flash loan callback

/// State the callback finds during a migration
function callbackSetup() {
    address vhMarket = migrationVhMarket();
    // `supplyFromCollateral` records the vh market's hub and its asset, which is the source market's underlying
    // (CollateralGateway.sol:113, :117, :277 to :282)
    require migrationHub() == coreUnderlyingG[vhMarket] && migrationAsset() == hubAssetG[migrationHub()]
        && migrationAsset() == coreUnderlyingG[migrationVToken()];
    // The recorded user is the caller of `supplyFromCollateral`
    env user;
    require user.msg.sender == migrationUser();
    coreCallSetup(user, vhMarket);
    sourceMarketSetup(user, migrationVToken(), vhMarket);
}

/// The callback reports success and approves the market for exactly the amount plus the fee
/// (CollateralGateway.sol:233 to :235)
rule callbackRepaysAmountPlusFee(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    callbackSetup();
    address asset = migrationAsset();
    bool success;
    uint256[] repayAmounts;
    success, repayAmounts = executeOperation(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    assert success && repayAmounts.length == 1;
    assert repayAmounts[0] == amounts[0] + premiums[0];
    assert tokenAllowanceG[asset][currentContract][vTokens[0]] == repayAmounts[0];
}

rule callbackRepaysAmountPlusFeeSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    callbackSetup();
    executeOperation(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    satisfy amounts[0] != 0 && premiums[0] != 0;
}

/// The recorded user gets exactly what the redeem paid above the amount plus the fee, and nothing when it paid less
/// (CollateralGateway.sol:239)
rule callbackSendsSurplusToTheUser(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    callbackSetup();
    address user = migrationUser();
    address vToken = migrationVToken();
    address asset = migrationAsset();
    mathint user0 = tokenBalanceG[asset][user];
    mathint cash0 = tokenBalanceG[asset][vToken];
    executeOperation(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    mathint surplus = cash0 - tokenBalanceG[asset][vToken] - amounts[0] - premiums[0];
    assert tokenBalanceG[asset][user] - user0 == (surplus > 0 ? surplus : 0);
}

rule callbackSendsSurplusToTheUserSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    callbackSetup();
    address user = migrationUser();
    address asset = migrationAsset();
    uint256 user0 = tokenBalanceG[asset][user];
    executeOperation(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    satisfy premiums[0] != 0 && tokenBalanceG[asset][user] > user0;
}

// ---------------------------------------------------------------- withdrawPosition

/// A withdrawal pays the caller exactly the returned assets, at least `minAssets` (CollateralGateway.sol:176, :177)
rule withdrawPaysTheCallerAtLeastMinimum(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    address asset = hubAssetG[coreUnderlyingG[vhMarket]];
    mathint balance0 = tokenBalanceG[asset][e.msg.sender];
    uint256 assets = withdrawPosition(e, vhMarket, shares, minAssets);
    assert assets >= minAssets;
    assert tokenBalanceG[asset][e.msg.sender] - balance0 == to_mathint(assets);
}

/// Both the wallet shares and the Core position are used, and the minimum is met exactly
rule withdrawPaysTheCallerAtLeastMinimumSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    uint256 wallet0 = tokenBalanceG[coreUnderlyingG[vhMarket]][e.msg.sender];
    uint256 vTokens0 = tokenBalanceG[vhMarket][e.msg.sender];
    uint256 assets = withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy wallet0 != 0 && tokenBalanceG[vhMarket][e.msg.sender] < vTokens0 && assets == minAssets
        && minAssets != 0;
}

/// A withdrawal takes the smaller of `shares` and the caller's wallet shares from the wallet, and leaves the Core
/// position alone when the wallet covers it all (CollateralGateway.sol:159 to :172)
rule withdrawUsesWalletSharesFirst(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    mathint wallet0 = tokenBalanceG[hub][e.msg.sender];
    uint256 vTokens0 = tokenBalanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    assert tokenBalanceG[hub][e.msg.sender] == (wallet0 > shares ? wallet0 - shares : 0);
    assert wallet0 >= shares => tokenBalanceG[vhMarket][e.msg.sender] == vTokens0;
}

rule withdrawUsesWalletSharesFirstSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    uint256 wallet0 = tokenBalanceG[hub][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy wallet0 > shares && tokenBalanceG[vhMarket][e.msg.sender] != 0;
}

/// Without the caller's delegation a withdrawal redeems only wallet shares at the hub and leaves the Core position
/// alone (CollateralGateway.sol:167 to :172)
rule withdrawWithoutDelegationUsesOnlyWalletShares(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    // Scenario under test: the caller never made the gateway a delegate
    require !coreDelegateG[e.msg.sender][currentContract];
    address hub = coreUnderlyingG[vhMarket];
    mathint wallet0 = tokenBalanceG[hub][e.msg.sender];
    mathint burned0 = hubBurnedG[hub];
    uint256 vTokens0 = tokenBalanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    assert hubBurnedG[hub] - burned0 == (wallet0 > shares ? to_mathint(shares) : wallet0);
    assert tokenBalanceG[vhMarket][e.msg.sender] == vTokens0;
}

/// The withdrawal still goes through when the caller holds vTokens and asks for more than the wallet has. Trying to
/// redeem those vTokens without the delegation would revert
rule withdrawWithoutDelegationUsesOnlyWalletSharesSatisfy(
    env e, address vhMarket, uint256 shares, uint256 minAssets
) {
    coreCallSetup(e, vhMarket);
    // Scenario under test: the caller never made the gateway a delegate
    require !coreDelegateG[e.msg.sender][currentContract];
    uint256 wallet0 = tokenBalanceG[coreUnderlyingG[vhMarket]][e.msg.sender];
    uint256 assets = withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy wallet0 != 0 && wallet0 < shares && tokenBalanceG[vhMarket][e.msg.sender] != 0 && assets != 0;
}

/// A withdrawal changes no token balance of the gateway or of any account other than the caller, the hub and the vh
/// market, and no vh vTokens of anyone but the caller. Holds at a treasury percent of 0, the live value
rule withdrawLeavesOthersUnchanged(
    env e, address vhMarket, uint256 shares, uint256 minAssets, address token, address account
) {
    coreCallSetup(e, vhMarket);
    // The caller is the one account whose position the call is meant to move
    require account != e.msg.sender;
    uint256 balance0 = tokenBalanceG[token][account];
    withdrawPosition(e, vhMarket, shares, minAssets);
    assert token == vhMarket || (account != vhMarket && account != coreUnderlyingG[vhMarket])
        => tokenBalanceG[token][account] == balance0;
}

/// The gateway already held hub shares and the asset, and the Core position was used
rule withdrawLeavesOthersUnchangedSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    coreCallSetup(e, vhMarket);
    address hub = coreUnderlyingG[vhMarket];
    uint256 vTokens0 = tokenBalanceG[vhMarket][e.msg.sender];
    withdrawPosition(e, vhMarket, shares, minAssets);
    satisfy tokenBalanceG[hub][currentContract] != 0 && tokenBalanceG[hubAssetG[hub]][currentContract] != 0
        && tokenBalanceG[vhMarket][e.msg.sender] < vTokens0;
}

// ---------------------------------------------------------------- supplyAndEnterSpokeMarkets

definition isNamed(address[] list, address a) returns bool =
    (list.length > 0 && list[0] == a) || (list.length > 1 && list[1] == a);

/// A spoke supply of one market takes exactly `amount` of its underlying from the caller and no other token
/// (CollateralGateway.sol:394)
rule spokeSupplyTakesExactlyTheAmount(env e, address[] vTokens, uint256[] amounts, address token) {
    // Scenario under test: one market in the call
    require vTokens.length == 1;
    address underlying = coreUnderlyingG[vTokens[0]];
    // The gateway and the market never call the gateway, and a market is not its own underlying
    require e.msg.sender != currentContract && e.msg.sender != vTokens[0] && underlying != vTokens[0];
    mathint balance0 = tokenBalanceG[token][e.msg.sender];
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    assert token != vTokens[0]
        => tokenBalanceG[token][e.msg.sender] == balance0 - (token == underlying ? amounts[0] : 0);
}

rule spokeSupplyTakesExactlyTheAmountSatisfy(env e, address[] vTokens, uint256[] amounts) {
    // Scenario under test: one market in the call
    require vTokens.length == 1;
    address underlying = coreUnderlyingG[vTokens[0]];
    uint256 balance0 = tokenBalanceG[underlying][e.msg.sender];
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    satisfy e.msg.sender != currentContract && e.msg.sender != vTokens[0] && underlying != vTokens[0]
        && amounts[0] != 0 && balance0 > amounts[0];
}

/// A spoke supply changes no token balance of the gateway or of any account other than the caller and the named markets
rule spokeSupplyLeavesOthersUnchanged(
    env e, address[] vTokens, uint256[] amounts, address token, address account
) {
    // The gateway never calls itself and is not a market
    require e.msg.sender != currentContract && !isNamed(vTokens, currentContract);
    // The parties whose balances the call is meant to move
    require account != e.msg.sender && !isNamed(vTokens, account);
    uint256 balance0 = tokenBalanceG[token][account];
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    assert tokenBalanceG[token][account] == balance0;
}

/// Two markets in one call, with the gateway already holding the first underlying
rule spokeSupplyLeavesOthersUnchangedSatisfy(env e, address[] vTokens, uint256[] amounts) {
    // Scenario under test: two different markets
    require vTokens.length == 2 && vTokens[0] != vTokens[1];
    // The gateway never calls itself and is not a market
    require e.msg.sender != currentContract && !isNamed(vTokens, currentContract);
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    satisfy tokenBalanceG[coreUnderlyingG[vTokens[0]]][currentContract] != 0;
}

// ---------------------------------------------------------------- debt

/// No state changing function changes any account's debt in any market. The flash loan is repaid in full, so none of it
/// is left as debt of the gateway (CollateralGateway.sol:234, :235)
rule noCallChangesDebt(env e, method f, calldataarg args, address market, address account)
filtered { f -> !f.isView } {
    uint256 debt0 = coreDebtG[market][account];
    f(e, args);
    assert coreDebtG[market][account] == debt0;
}

/// A flash loan with a fee, for a caller who has debt
rule noCallChangesDebtSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares, address borrowed
) {
    mathint flashes0 = flashCountG;
    supplyFromCollateral(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy flashCountG > flashes0 && flashFeeG != 0 && coreDebtG[borrowed][e.msg.sender] != 0;
}
