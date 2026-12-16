/*
 * What EBrake acts on: comptrollers, the vTokens' pointer to them, and Liquidity Hubs.
 *
 * - State is kept per comptroller, so Core, isolated and spoke comptrollers live side by side. Caps and pause flags are
 *   per market; factor, threshold, listing and the borrow flag are per pool and market. An isolated comptroller uses
 *   pool 0, which is also the Core pool id of the Core comptroller (a constant there).
 * - Every setter writes exactly what it is asked to write, raise or unpause included, so a loosening call would show.
 * - The Core `setCollateralFactor` may return an error code and write nothing. The isolated one returns nothing.
 * - Batches hold up to 3 markets and 3 actions, the loop bound.
 * - Any other call to an outside contract can change all of this state.
 */

methods {
    function _.comptroller() external => marketComptrollerG[calledContract] expect address;

    function _.corePoolId() external => corePool() expect uint96;
    function _.lastPoolId() external => lastPoolG[calledContract] expect uint96;
    function _.poolMarkets(uint96 poolId, address market) external
        => poolMarket(calledContract, poolId, market) expect (bool, uint256, bool, uint256, uint256, uint96, bool);
    function _.markets(address market) external
        => isolatedMarket(calledContract, market) expect (bool, uint256, uint256);
    function _.setCollateralFactor(uint96 poolId, address market, uint256 factor, uint256 threshold) external
        => setCoreFactor(calledContract, poolId, market, factor, threshold) expect uint256;
    function _.setCollateralFactor(address market, uint256 factor, uint256 threshold) external
        => setFactor(calledContract, 0, market, factor, threshold) expect void;

    function _.borrowCaps(address market) external => borrowCapG[calledContract][market] expect uint256;
    function _.supplyCaps(address market) external => supplyCapG[calledContract][market] expect uint256;
    function _.setMarketBorrowCaps(address[] markets, uint256[] caps) external
        => setBorrowCaps(calledContract, markets, caps) expect void;
    function _.setMarketSupplyCaps(address[] markets, uint256[] caps) external
        => setSupplyCaps(calledContract, markets, caps) expect void;
    function _.setActionsPaused(address[] markets, IComptroller.Action[] actions, bool paused) external
        => setActions(calledContract, markets, actions, paused) expect void;

    function _.flashLoanPaused() external => flashPausedG[calledContract] expect bool;
    function _.setFlashLoanPaused(bool paused) external => setFlashPaused(calledContract, paused) expect void;
    function _.authorizedFlashLoan(address account) external => flashAllowedG[calledContract][account] expect bool;
    function _.setWhiteListFlashLoanAccount(address account, bool allowed) external
        => setFlashAllowed(calledContract, account, allowed) expect void;
    function _.setIsBorrowAllowed(uint96 poolId, address market, bool allowed) external
        => setPoolBorrow(calledContract, poolId, market, allowed) expect void;

    function _.hub() external => groupHubG[calledContract] expect address;
    function _.hubPaused() external => hubPausedG[calledContract] expect bool;
    function _.pauseHub() external => setHubPaused(calledContract) expect void;
    function _.yieldGroupConfig(address group) external
        => groupConfig(calledContract, group) expect (uint256, uint16, bool, bool);
    function _.pauseYieldGroup(address group) external => setGroupPaused(calledContract, group) expect void;
    function _.resourceConfig(address resource) external
        => resourceEntry(calledContract, resource) expect (bool, bool, address);
    function _.pauseResource(address resource) external => setResourcePaused(calledContract, resource) expect void;

    unresolved external in _._ => DISPATCH [] default HAVOC_ALL;
}

definition corePool() returns uint96 = 0;

persistent ghost mapping(address => address) marketComptrollerG;
persistent ghost mapping(address => address) groupHubG;

/// Per comptroller
ghost mapping(address => uint96) lastPoolG;
ghost mapping(address => bool) flashPausedG;
ghost mapping(address => mapping(address => bool)) flashAllowedG;
/// Per comptroller and market
ghost mapping(address => mapping(address => uint256)) borrowCapG;
ghost mapping(address => mapping(address => uint256)) supplyCapG;
/// Per comptroller, market and action number
ghost mapping(address => mapping(address => mapping(mathint => bool))) actionPausedG;
/// Per comptroller, pool and market
ghost mapping(address => mapping(uint96 => mapping(address => bool))) listedG;
ghost mapping(address => mapping(uint96 => mapping(address => uint256))) factorG;
ghost mapping(address => mapping(uint96 => mapping(address => uint256))) thresholdG;
ghost mapping(address => mapping(uint96 => mapping(address => bool))) poolBorrowG;

ghost mapping(address => bool) hubPausedG;
/// Per Hub and yield group
ghost mapping(address => mapping(address => bool)) groupPausedG;
/// Per yield group and resource
ghost mapping(address => mapping(address => bool)) resourcePausedG;

function poolMarket(address comptroller, uint96 poolId, address market)
    returns (bool, uint256, bool, uint256, uint256, uint96, bool)
{
    bool isVenus;
    uint256 incentive;
    uint96 marketPool;
    return (
        listedG[comptroller][poolId][market], factorG[comptroller][poolId][market], isVenus,
        thresholdG[comptroller][poolId][market], incentive, marketPool, poolBorrowG[comptroller][poolId][market]
    );
}

function isolatedMarket(address comptroller, address market) returns (bool, uint256, uint256) {
    return (listedG[comptroller][0][market], factorG[comptroller][0][market], thresholdG[comptroller][0][market]);
}

function setFactor(address comptroller, uint96 poolId, address market, uint256 factor, uint256 threshold) {
    factorG[comptroller][poolId][market] = factor;
    thresholdG[comptroller][poolId][market] = threshold;
}

function setCoreFactor(address comptroller, uint96 poolId, address market, uint256 factor, uint256 threshold)
    returns uint256
{
    uint256 code;
    if (code == 0) {
        setFactor(comptroller, poolId, market, factor, threshold);
    }
    return code;
}

function setBorrowCaps(address comptroller, address[] markets, uint256[] caps) {
    // Loop bound; the comptrollers reject lists of different length
    require markets.length <= 3 && markets.length == caps.length;
    if (markets.length > 0) {
        borrowCapG[comptroller][markets[0]] = caps[0];
    }
    if (markets.length > 1) {
        borrowCapG[comptroller][markets[1]] = caps[1];
    }
    if (markets.length > 2) {
        borrowCapG[comptroller][markets[2]] = caps[2];
    }
}

function setSupplyCaps(address comptroller, address[] markets, uint256[] caps) {
    // Loop bound; the comptrollers reject lists of different length
    require markets.length <= 3 && markets.length == caps.length;
    if (markets.length > 0) {
        supplyCapG[comptroller][markets[0]] = caps[0];
    }
    if (markets.length > 1) {
        supplyCapG[comptroller][markets[1]] = caps[1];
    }
    if (markets.length > 2) {
        supplyCapG[comptroller][markets[2]] = caps[2];
    }
}

function setMarketActions(address comptroller, address market, IComptroller.Action[] actions, bool paused) {
    if (actions.length > 0) {
        actionPausedG[comptroller][market][to_mathint(actions[0])] = paused;
    }
    if (actions.length > 1) {
        actionPausedG[comptroller][market][to_mathint(actions[1])] = paused;
    }
    if (actions.length > 2) {
        actionPausedG[comptroller][market][to_mathint(actions[2])] = paused;
    }
}

function setActions(address comptroller, address[] markets, IComptroller.Action[] actions, bool paused) {
    // Loop bound
    require markets.length <= 3 && actions.length <= 3;
    if (markets.length > 0) {
        setMarketActions(comptroller, markets[0], actions, paused);
    }
    if (markets.length > 1) {
        setMarketActions(comptroller, markets[1], actions, paused);
    }
    if (markets.length > 2) {
        setMarketActions(comptroller, markets[2], actions, paused);
    }
}

function setFlashPaused(address comptroller, bool paused) {
    flashPausedG[comptroller] = paused;
}

function setFlashAllowed(address comptroller, address account, bool allowed) {
    flashAllowedG[comptroller][account] = allowed;
}

function setPoolBorrow(address comptroller, uint96 poolId, address market, bool allowed) {
    poolBorrowG[comptroller][poolId][market] = allowed;
}

function setHubPaused(address hub) {
    hubPausedG[hub] = true;
}

function groupConfig(address hub, address group) returns (uint256, uint16, bool, bool) {
    uint256 absoluteCap;
    uint16 percentageCap;
    bool registered;
    return (absoluteCap, percentageCap, groupPausedG[hub][group], registered);
}

function setGroupPaused(address hub, address group) {
    groupPausedG[hub][group] = true;
}

function resourceEntry(address group, address resource) returns (bool, bool, address) {
    bool registered;
    address adapter;
    return (registered, resourcePausedG[group][resource], adapter);
}

function setResourcePaused(address group, address resource) {
    resourcePausedG[group][resource] = true;
}
