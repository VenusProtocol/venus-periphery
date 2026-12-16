import "Rounding.spec";

/*
 * What the RelativePositionManager arithmetic reads from outside. Every read is any value that stays the same during
 * the rule: the code under check moves no funds, so two reads in one call agree.
 */

methods {
    function _.markets(address vToken) external => marketRead(vToken) expect (bool, uint256, bool);
    function _.oracle() external => NONDET;
    function _.getUnderlyingPrice(address vToken) external => priceG[vToken] expect uint256;
    function _.underlying() external => underlyingG[calledContract] expect address;
    function _.balanceOf(address account) external => balanceG[calledContract][account] expect uint256;
    function _.exchangeRateCurrent() external => rateG[calledContract] expect uint256;
    function _.balanceOfUnderlying(address account) external
        => suppliedValueG[calledContract][account] expect uint256;
    function _.borrowBalanceCurrent(address account) external => debtG[calledContract][account] expect uint256;
}

persistent ghost mapping(address => uint256) collateralFactorG;
persistent ghost mapping(address => uint256) priceG;
persistent ghost mapping(address => address) underlyingG;
persistent ghost mapping(address => mapping(address => uint256)) balanceG;
persistent ghost mapping(address => uint256) rateG;
persistent ghost mapping(address => mapping(address => uint256)) suppliedValueG;
persistent ghost mapping(address => mapping(address => uint256)) debtG;

function marketRead(address vToken) returns (bool, uint256, bool) {
    bool listed;
    bool isVenus;
    return (listed, collateralFactorG[vToken], isVenus);
}

/// Markets and account stored in the position, which the code reads instead of the mapping keys
definition posLong(address u, address l, address s) returns address = currentContract.positions[u][l][s].longVToken;
definition posShort(address u, address l, address s) returns address = currentContract.positions[u][l][s].shortVToken;
definition posDsa(address u, address l, address s) returns address = currentContract.positions[u][l][s].dsaVToken;
definition posAccount(address u, address l, address s) returns address =
    currentContract.positions[u][l][s].positionAccount;
definition posPrincipal(address u, address l, address s) returns uint256 =
    currentContract.positions[u][l][s].suppliedPrincipalVTokens;
definition posLeverage(address u, address l, address s) returns uint256 =
    currentContract.positions[u][l][s].effectiveLeverage;
definition posDebt(address u, address l, address s) returns uint256 =
    debtG[posShort(u, l, s)][posAccount(u, l, s)];

definition tolerance() returns uint256 = currentContract.proportionalCloseTolerance;
