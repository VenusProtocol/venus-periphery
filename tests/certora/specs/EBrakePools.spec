import "EBrake.spec";

/*
 * EBrake on a Core Diamond with up to 17 pools (`lastPoolId` up to 16): the two functions that go through every pool.
 * Uses the rules of EBrake.spec, which covers every other function, with the loop bound raised to 17.
 */

definition goesThroughPools(method f) returns bool =
    f.selector == sig:decreaseCF(address,uint256).selector
    || f.selector == sig:resetCFSnapshot(address).selector;

use rule decreaseLowersEveryListedPool;
use rule marketResetClearsEveryPool;
use rule factorsNeverRise filtered { f -> goesThroughPools(f) }
use rule thresholdsNeverChange filtered { f -> goesThroughPools(f) }
use rule firstFactorLoweringIsRecorded filtered { f -> goesThroughPools(f) }
use rule factorRecordChangesOnlyByLoweringOrReset filtered { f -> goesThroughPools(f) }

/// The last of 17 pools is lowered
rule lastPoolIsLoweredSatisfy(env e, address market, uint256 newFactor) {
    address c = ownComptroller(market);
    uint256 last0 = factorG[c][16][market];
    decreaseCF(e, market, newFactor);
    satisfy !isIsolated(market) && lastPoolG[c] == 16 && newFactor != 0 && last0 > newFactor
        && factorG[c][16][market] == newFactor;
}

/// The record of the last of 17 pools is cleared
rule lastPoolIsResetSatisfy(env e, address market) {
    uint256 last0 = savedFactor(market, 16);
    resetCFSnapshot(e, market);
    satisfy !isIsolated(market) && lastPoolG[COMPTROLLER()] == 16 && last0 != 0 && savedFactor(market, 16) == 0;
}
