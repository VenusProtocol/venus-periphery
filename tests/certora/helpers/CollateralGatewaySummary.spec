import "FlashLoanSummary.spec";

using FlashLoanModel as coreComptroller;

/*
 * What CollateralGateway calls besides the shared Core and token models: the Liquidity Hub, the spoke pool comptroller,
 * the spoke pool registry and three more Core reads. Use with FlashLoanModel.sol linked as COMPTROLLER.
 *
 * - Hub shares live in the token ledger under the hub's address. A deposit pulls exactly the assets and mints any number
 *   of shares. A redeem burns exactly the shares, spending an allowance when the caller is not their owner, and pays
 *   any amount. Assets the hub has placed elsewhere count as its own balance.
 * - Core returns an error code from `enterMarketForAccount`; a spoke comptroller reverts instead and returns nothing.
 * - `markets` has the same selector and the same three word answer on both, so the Core model serves both. The gateway
 *   reads only its first word, the listing flag: `coreListedG[market]` on Core, `spokeListedG[pool][market]` elsewhere.
 */

methods {
    function _.markets(address vToken) external => listedMarkets(calledContract, vToken) expect (bool, uint256, bool);
    function _.flashLend(address caller, address onBehalf, address receiver, address vToken, uint256 amount) external
        => flashLend(caller, onBehalf, receiver, vToken, amount) expect uint256;
    function _.asset() external => hubAssetG[calledContract] expect address;
    function _.deposit(uint256 assets, address receiver) external with (env e)
        => hubDeposit(calledContract, e.msg.sender, assets, receiver) expect uint256;
    function _.redeem(uint256 shares, address receiver, address owner) external with (env e)
        => hubRedeem(calledContract, e.msg.sender, shares, receiver, owner) expect uint256;

    function _.comptroller() external => marketComptrollerG[calledContract] expect address;
    function _.flashLoanFeeMantissa() external => flashFeeMantissaG[calledContract] expect uint256;
    function _.getVTokenForAsset(address pool, address asset) external
        => registeredMarketG[calledContract][pool][asset] expect address;
    function _.enterMarketForAccount(address account, address vToken) external
        => enterForAccount(calledContract, account, vToken) expect uint256;
    function _.getHypotheticalAccountLiquidity(
        address account, address vToken, uint256 redeemTokens, uint256 borrowAmount
    ) external => hypotheticalLiquidity(account, vToken, redeemTokens, borrowAmount) expect (uint256, uint256, uint256);
}

persistent ghost mapping(address => address) hubAssetG;
/// The comptroller each market names
persistent ghost mapping(address => address) marketComptrollerG;
persistent ghost mapping(address => uint256) flashFeeMantissaG;
/// Listing flag per spoke comptroller and market
persistent ghost mapping(address => mapping(address => bool)) spokeListedG;
/// Registry entry per registry, pool and asset
persistent ghost mapping(address => mapping(address => mapping(address => address))) registeredMarketG;
/// Answer to "what if this account redeems this many vTokens", any value per question
persistent ghost mapping(address => mapping(address => mapping(uint256 => uint256))) shortfallIfRedeemedG;

/// Shares each hub minted and burned since the start of the rule
ghost mapping(address => mathint) hubMintedG;
ghost mapping(address => mathint) hubBurnedG;
/// Markets entered per comptroller, account and market
ghost mapping(address => mapping(address => mapping(address => bool))) enteredG;

function listedMarkets(address comptroller, address vToken) returns (bool, uint256, bool) {
    bool isVenus;
    uint256 factor;
    return (isListedOn(comptroller, vToken), factor, isVenus);
}

/// What `comptroller` answers for the market
definition isListedOn(address comptroller, address vToken) returns bool =
    comptroller == coreComptroller ? coreListedG[vToken] : spokeListedG[comptroller][vToken];

function hubDeposit(address hub, address caller, uint256 assets, address receiver) returns uint256 {
    uint256 shares;
    coreMayFail();
    tokenTransferFrom(hubAssetG[hub], hub, caller, hub, assets);
    // Share balances add up to a total supply that fits in uint256
    tokenBalanceG[hub][receiver] = require_uint256(tokenBalanceG[hub][receiver] + shares);
    hubMintedG[hub] = hubMintedG[hub] + shares;
    return shares;
}

function hubRedeem(address hub, address caller, uint256 shares, address receiver, address owner) returns uint256 {
    uint256 assets;
    coreMayFail();
    if (caller != owner) {
        if (tokenAllowanceG[hub][owner][caller] < shares) {
            revert();
        }
        tokenAllowanceG[hub][owner][caller] = assert_uint256(tokenAllowanceG[hub][owner][caller] - shares);
    }
    if (tokenBalanceG[hub][owner] < shares) {
        revert();
    }
    tokenBalanceG[hub][owner] = assert_uint256(tokenBalanceG[hub][owner] - shares);
    hubBurnedG[hub] = hubBurnedG[hub] + shares;
    tokenTransfer(hubAssetG[hub], hub, receiver, assets);
    return assets;
}

function enterForAccount(address pool, address account, address vToken) returns uint256 {
    uint256 code;
    coreMayFail();
    if (pool != coreComptroller) {
        enteredG[pool][account][vToken] = true;
        return 0;
    }
    if (code == 0) {
        enteredG[pool][account][vToken] = true;
        coreMemberG[account][vToken] = true;
        havoc coreShortfallG;
        havoc coreLiquidityErrorG;
    }
    return code;
}

function hypotheticalLiquidity(address account, address vToken, uint256 redeemTokens, uint256 borrowAmount)
    returns (uint256, uint256, uint256)
{
    uint256 code;
    uint256 liquidity;
    uint256 other;
    // The ghost answers questions without a borrow; with one the answer is unrelated
    return (code, liquidity, borrowAmount == 0 ? shortfallIfRedeemedG[account][vToken][redeemTokens] : other);
}

/// Contracts that appear as accounts in the token ledger, kept apart as they are on chain
function coreCallSetup(env e, address vhMarket) {
    address hub = coreUnderlyingG[vhMarket];
    // The gateway, a market and a hub never call the gateway
    require e.msg.sender != currentContract && e.msg.sender != vhMarket && e.msg.sender != hub;
    // The gateway is neither a Core market nor a hub
    require vhMarket != currentContract && hub != currentContract;
    // A market, its hub and the hub's asset are three different contracts
    require vhMarket != hub && hubAssetG[hub] != hub && hubAssetG[hub] != vhMarket;
}

/// The same for the market a Core position is moved out of
function sourceMarketSetup(env e, address vToken, address vhMarket) {
    address hub = coreUnderlyingG[vhMarket];
    // A market never calls the gateway, and the gateway is not a market
    require e.msg.sender != vToken && vToken != currentContract;
    // A market is neither a hub nor its own underlying
    require vToken != hub && vToken != coreUnderlyingG[vToken];
}
