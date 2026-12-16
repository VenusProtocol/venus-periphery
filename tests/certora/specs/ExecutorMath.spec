import "../helpers/AcmSummary.spec";
import "../helpers/Rounding.spec";

/*
 * Executor supply value against the supply cap. The market's supply, exchange rate and cap are any value, the rate read
 * succeeds, and EBrake accepts both tightening calls.
 */

methods {
    function EBRAKE() external returns (address) envfree;
    function _.supplyCaps(address market) external => supplyCapG[market] expect uint256;
    function _.exchangeRateCurrent() external => rateG[calledContract] expect uint256;
    function _.totalSupply() external => supplyG[calledContract] expect uint256;
    function _.pauseSupply(address) external => NONDET;
    function _.decreaseCF(address, uint256) external => NONDET;
}

persistent ghost mapping(address => uint256) supplyCapG;
persistent ghost mapping(address => uint256) rateG;
persistent ghost mapping(address => uint256) supplyG;

/// With a nonzero cap, a supply halt goes through exactly when vToken supply times exchange rate reaches the cap.
/// Rounding the value down changes nothing: a supply exactly at the cap halts, any supply below it reverts
/// (Executor.sol:139, :140)
rule supplyHaltIsExactAtCap(env e, address market) {
    mathint cap = supplyCapG[market];
    // Scenario under test: a capped market. A cap of 0 skips the comparison
    require cap != 0;
    // Core supplies and exchange rates are far below 2^128, so their product does not overflow
    require supplyG[market] < 2^128 && rateG[market] < 2^128;
    // Scenario under test: a permitted caller, an enabled market, and no value sent
    require aclAllowedG[e.msg.sender] && e.msg.value == 0;
    require currentContract._isConfigured[market] && currentContract.marketConfigs[market].enabled;
    // The reentrancy lock is open between transactions
    require currentContract._status != 2;
    // EBrake is a deployed contract
    require nativeCodesize[EBRAKE()] != 0;
    handleSupplyCapExceeding@withrevert(e, market);
    assert lastReverted <=> supplyG[market] * rateG[market] < cap * ONE();
}

/// A supply above the cap by less than one unit of underlying halts
rule supplyHaltIsExactAtCapSatisfy(env e, address market) {
    mathint value = supplyG[market] * rateG[market];
    handleSupplyCapExceeding(e, market);
    satisfy supplyCapG[market] > 1 && value > supplyCapG[market] * ONE()
        && value < (supplyCapG[market] + 1) * ONE();
}
