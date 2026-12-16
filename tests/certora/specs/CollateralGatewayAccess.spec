import "../helpers/CollateralGatewaySummary.spec";

/*
 * CollateralGateway access: who may run the flash loan callback, which markets a call accepts, for whom the spoke
 * functions act, and what the owner can do.
 *
 * The migration state in transient storage may hold anything when a call starts, as left by an earlier call of the same
 * transaction. Everything the gateway calls is modelled in CollateralGatewaySummary.spec.
 * Arrays hold up to two entries.
 */

methods {
    function COMPTROLLER() external returns (address) envfree;
    function POOL_REGISTRY() external returns (address) envfree;
    function owner() external returns (address) envfree;
    function pendingOwner() external returns (address) envfree;
    function migrationUser() external returns (address) envfree;
    function migrationVToken() external returns (address) envfree;
    function migrationFlashAmount() external returns (uint256) envfree;
}

/// Either spoke function: with a supply first, or only enabling the markets
function spokeCall(env e, bool supply, address[] vTokens, uint256[] amounts) {
    if (supply) {
        supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    } else {
        enterSpokeMarkets(e, vTokens);
    }
}

// ---------------------------------------------------------------- flash loan callback

/// The callback reverts unless the Core comptroller calls it, the gateway itself asked for the loan, and a migration
/// is recorded (CollateralGateway.sol:216, :217)
rule callbackOnlyFromComptrollerForOwnLoan(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    address user = migrationUser();
    address comptroller = COMPTROLLER();
    executeOperation@withrevert(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    assert e.msg.sender != comptroller || initiator != currentContract || user == 0 => lastReverted;
}

rule callbackOnlyFromComptrollerForOwnLoanSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    executeOperation@withrevert(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    satisfy !lastReverted && amounts[0] != 0 && premiums[0] != 0;
}

/// The callback reverts unless it gets exactly one market, the recorded one, with the recorded amount
/// (CollateralGateway.sol:218, :219)
rule callbackOnlyForRecordedLoan(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    address vToken = migrationVToken();
    uint256 amount = migrationFlashAmount();
    bool matches = vTokens.length == 1 && amounts.length == 1 && premiums.length == 1
        && vTokens[0] == vToken && amounts[0] == amount;
    executeOperation@withrevert(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    assert !matches => lastReverted;
}

rule callbackOnlyForRecordedLoanSatisfy(
    env e, address[] vTokens, uint256[] amounts, uint256[] premiums, address initiator, address onBehalf, bytes param
) {
    uint256 amount = migrationFlashAmount();
    executeOperation@withrevert(e, vTokens, amounts, premiums, initiator, onBehalf, param);
    satisfy !lastReverted && amount != 0 && vTokens[0] != 0;
}

// ---------------------------------------------------------------- Core markets

/// A supply from the wallet reverts for a vh market Core does not list (CollateralGateway.sol:86)
rule supplyFromWalletNeedsListedMarket(env e, uint256 assets, address vhMarket, uint256 minShares) {
    supplyFromWallet@withrevert(e, assets, vhMarket, minShares);
    assert !coreListedG[vhMarket] => lastReverted;
}

rule supplyFromWalletNeedsListedMarketSatisfy(env e, uint256 assets, address vhMarket, uint256 minShares) {
    supplyFromWallet@withrevert(e, assets, vhMarket, minShares);
    satisfy !lastReverted && assets != 0 && minShares != 0;
}

/// A supply from collateral reverts when Core does not list the source market or the vh market, or when the source
/// market's underlying is not the hub's asset (CollateralGateway.sol:110, :111, :117)
rule supplyFromCollateralNeedsListedMatchingMarkets(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    supplyFromCollateral@withrevert(e, vToken, vTokenAmount, vhMarket, minShares);
    assert !coreListedG[vhMarket] || !coreListedG[vToken]
        || coreUnderlyingG[vToken] != hubAssetG[coreUnderlyingG[vhMarket]] => lastReverted;
}

rule supplyFromCollateralNeedsListedMatchingMarketsSatisfy(
    env e, address vToken, uint256 vTokenAmount, address vhMarket, uint256 minShares
) {
    supplyFromCollateral@withrevert(e, vToken, vTokenAmount, vhMarket, minShares);
    satisfy !lastReverted && vToken != vhMarket && minShares != 0;
}

/// A withdrawal reverts for a vh market Core does not list (CollateralGateway.sol:155)
rule withdrawPositionNeedsListedMarket(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    withdrawPosition@withrevert(e, vhMarket, shares, minAssets);
    assert !coreListedG[vhMarket] => lastReverted;
}

rule withdrawPositionNeedsListedMarketSatisfy(env e, address vhMarket, uint256 shares, uint256 minAssets) {
    withdrawPosition@withrevert(e, vhMarket, shares, minAssets);
    satisfy !lastReverted && shares != 0 && minAssets != 0;
}

// ---------------------------------------------------------------- spoke markets

/// Both spoke functions revert when any named market is not the one the registry holds for its comptroller and
/// underlying, or is not listed there (CollateralGateway.sol:419 to :421)
rule spokeCallNeedsRegisteredListedMarkets(env e, bool supply, address[] vTokens, uint256[] amounts, uint256 i) {
    // Any one of the named markets
    require i < vTokens.length;
    address vToken = vTokens[i];
    bool registered =
        registeredMarketG[POOL_REGISTRY()][marketComptrollerG[vToken]][coreUnderlyingG[vToken]] == vToken;
    if (supply) {
        supplyAndEnterSpokeMarkets@withrevert(e, vTokens, amounts);
    } else {
        enterSpokeMarkets@withrevert(e, vTokens);
    }
    assert !registered || !isListedOn(marketComptrollerG[vToken], vToken) => lastReverted;
}

rule spokeCallNeedsRegisteredListedMarketsSatisfy(env e, address[] vTokens, uint256[] amounts) {
    supplyAndEnterSpokeMarkets@withrevert(e, vTokens, amounts);
    satisfy !lastReverted && vTokens.length == 2 && vTokens[0] != vTokens[1];
}

/// Both spoke functions enter markets only for the caller, each on the market's own comptroller
/// (CollateralGateway.sol:398, :406)
rule spokeCallEntersOnlyForTheCaller(
    env e, bool supply, address[] vTokens, uint256[] amounts, address pool, address account, address market
) {
    bool entered0 = enteredG[pool][account][market];
    spokeCall(e, supply, vTokens, amounts);
    assert enteredG[pool][account][market] != entered0
        => account == e.msg.sender && pool == marketComptrollerG[market];
}

rule spokeCallEntersOnlyForTheCallerSatisfy(
    env e, bool supply, address[] vTokens, uint256[] amounts, address pool, address account, address market
) {
    bool entered0 = enteredG[pool][account][market];
    spokeCall(e, supply, vTokens, amounts);
    satisfy supply && !entered0 && enteredG[pool][account][market];
}

/// After either spoke function the caller has entered every market named in the call (CollateralGateway.sol:188, :198)
rule spokeCallEntersEveryNamedMarket(env e, bool supply, address[] vTokens, uint256[] amounts, uint256 i) {
    // Any one of the named markets
    require i < vTokens.length;
    // The registry holds isolated pools only: Core is not registered there, so it has no entry for any asset
    require registeredMarketG[POOL_REGISTRY()][COMPTROLLER()][coreUnderlyingG[vTokens[i]]] == 0;
    // Address 0 has no code, so reading its comptroller reverts on chain
    require vTokens[i] != 0;
    spokeCall(e, supply, vTokens, amounts);
    assert enteredG[marketComptrollerG[vTokens[i]]][e.msg.sender][vTokens[i]];
}

rule spokeCallEntersEveryNamedMarketSatisfy(env e, address[] vTokens) {
    // Scenario under test: two markets the caller has not entered yet
    require vTokens.length == 2 && vTokens[0] != vTokens[1];
    bool first0 = enteredG[marketComptrollerG[vTokens[0]]][e.msg.sender][vTokens[0]];
    bool second0 = enteredG[marketComptrollerG[vTokens[1]]][e.msg.sender][vTokens[1]];
    enterSpokeMarkets(e, vTokens);
    satisfy !first0 && !second0;
}

/// A spoke supply mints vTokens to nobody but the caller (CollateralGateway.sol:397)
rule spokeSupplyMintsOnlyToTheCaller(
    env e, address[] vTokens, uint256[] amounts, address market, address account
) {
    mathint minted0 = coreMintedG[market][account];
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    assert coreMintedG[market][account] != minted0 => account == e.msg.sender;
}

rule spokeSupplyMintsOnlyToTheCallerSatisfy(env e, address[] vTokens, uint256[] amounts) {
    // Scenario under test: two markets in one call
    require vTokens.length == 2 && vTokens[0] != vTokens[1];
    mathint first0 = coreMintedG[vTokens[0]][e.msg.sender];
    mathint second0 = coreMintedG[vTokens[1]][e.msg.sender];
    supplyAndEnterSpokeMarkets(e, vTokens, amounts);
    satisfy coreMintedG[vTokens[0]][e.msg.sender] > first0 && coreMintedG[vTokens[1]][e.msg.sender] > second0;
}

// ---------------------------------------------------------------- owner

/// Only the owner can sweep (CollateralGateway.sol:245)
rule onlyOwnerSweeps(env e, address token) {
    address owner0 = owner();
    sweepToken@withrevert(e, token);
    assert e.msg.sender != owner0 => lastReverted;
}

rule onlyOwnerSweepsSatisfy(env e, address token) {
    uint256 held = tokenBalanceG[token][currentContract];
    sweepToken@withrevert(e, token);
    satisfy !lastReverted && held != 0;
}

/// A sweep sends the gateway's whole balance of the token to the owner and changes no other balance
/// (CollateralGateway.sol:246 to :250)
rule sweepSendsWholeBalanceToOwner(env e, address token, address anyToken, address account) {
    address owner0 = owner();
    // The gateway cannot accept ownership of itself
    require owner0 != currentContract;
    mathint held = tokenBalanceG[token][currentContract];
    mathint balance0 = tokenBalanceG[anyToken][account];
    sweepToken(e, token);
    mathint change = tokenBalanceG[anyToken][account] - balance0;
    assert anyToken == token && account == owner0 => change == held;
    assert anyToken == token && account == currentContract => change == -held;
    assert anyToken != token || (account != owner0 && account != currentContract) => change == 0;
}

rule sweepSendsWholeBalanceToOwnerSatisfy(env e, address token) {
    address owner0 = owner();
    uint256 held = tokenBalanceG[token][currentContract];
    uint256 owned = tokenBalanceG[token][owner0];
    sweepToken(e, token);
    satisfy owner0 != currentContract && held != 0 && owned != 0
        && tokenBalanceG[token][owner0] == held + owned;
}

/// No function ever leaves the gateway without an owner
invariant ownerIsNeverCleared()
    owner() != 0
    {
        preserved acceptOwnership() with (env e) {
            // The zero address sends no transactions
            require e.msg.sender != 0;
        }
    }

/// Ownership can still move, in two steps, to another account
rule ownerIsNeverClearedSatisfy(env e1, env e2, address newOwner) {
    address owner0 = owner();
    transferOwnership(e1, newOwner);
    acceptOwnership(e2);
    satisfy owner0 != 0 && newOwner != owner0 && owner() == newOwner && newOwner != 0;
}

/// Renouncing changes nothing for the owner and reverts for everyone else (CollateralGateway.sol:256)
rule renounceChangesNothing(env e) {
    address owner0 = owner();
    address pending0 = pendingOwner();
    renounceOwnership@withrevert(e);
    assert e.msg.sender != owner0 => lastReverted;
    assert owner() == owner0 && pendingOwner() == pending0;
}

rule renounceChangesNothingSatisfy(env e) {
    address pending0 = pendingOwner();
    renounceOwnership@withrevert(e);
    satisfy !lastReverted && owner() != 0 && pending0 != 0;
}
