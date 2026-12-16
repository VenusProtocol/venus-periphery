/*
 * EBrake as the sentinels call it: every call is counted per EBrake address and target, and has no other effect. What
 * the calls do to a market or a Hub is covered by EBrake.spec. Any other call to an outside contract can change the
 * counters.
 */

methods {
    function _.pauseBorrow(address market) external => countBorrowPause(calledContract, market) expect void;
    function _.pauseSupply(address market) external => countSupplyPause(calledContract, market) expect void;
    function _.decreaseCF(address market, uint256 factor) external
        => countFactorCut(calledContract, market, factor) expect void;
    function _.pauseHub(address hub) external => countHubPause(calledContract, hub) expect void;

    unresolved external in _._ => DISPATCH [] default HAVOC_ALL;
}

/// All EBrake calls together, then each kind by EBrake address and target
ghost mathint brakeCallsG;
ghost mapping(address => mapping(address => mathint)) borrowPausesG;
ghost mapping(address => mapping(address => mathint)) supplyPausesG;
ghost mapping(address => mapping(address => mapping(uint256 => mathint))) factorCutsG;
ghost mapping(address => mapping(address => mathint)) hubPausesG;

function countBorrowPause(address brake, address market) {
    brakeCallsG = brakeCallsG + 1;
    borrowPausesG[brake][market] = borrowPausesG[brake][market] + 1;
}

function countSupplyPause(address brake, address market) {
    brakeCallsG = brakeCallsG + 1;
    supplyPausesG[brake][market] = supplyPausesG[brake][market] + 1;
}

function countFactorCut(address brake, address market, uint256 factor) {
    brakeCallsG = brakeCallsG + 1;
    factorCutsG[brake][market][factor] = factorCutsG[brake][market][factor] + 1;
}

function countHubPause(address brake, address hub) {
    brakeCallsG = brakeCallsG + 1;
    hubPausesG[brake][hub] = hubPausesG[brake][hub] + 1;
}
