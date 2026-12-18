/*
 * One time setup, shared by the contracts whose `initialize` takes the Access Control Manager. Use with `use rule`.
 */

/// After one `initialize`, another one reverts whoever calls it (the `initializer` modifier, Initializable.sol)
rule initializeRunsOnce(env e1, env e2, address manager1, address manager2) {
    initialize(e1, manager1);
    // The proxy the code runs behind is a deployed contract
    require nativeCodesize[currentContract] != 0;
    initialize@withrevert(e2, manager2);
    assert lastReverted;
}

rule initializeRunsOnceSatisfy(env e, address manager) {
    uint8 version0 = currentContract._initialized;
    initialize(e, manager);
    satisfy version0 == 0 && currentContract._initialized == 1 && currentContract._accessControlManager == manager;
}
