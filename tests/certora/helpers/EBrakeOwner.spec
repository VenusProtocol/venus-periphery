import "AcmSummary.spec";

/*
 * Ownership of the Access Control Manager pointer, shared by EBrake, Executor and the sentinels. Use with `use rule`.
 */

/// Gated by the owner or the pending owner instead of the ACM
definition isOwnerCall(method f) returns bool =
    f.selector == sig:setAccessControlManager(address).selector
    || f.selector == sig:transferOwnership(address).selector
    || f.selector == sig:renounceOwnership().selector
    || f.selector == sig:acceptOwnership().selector;

definition isInitialize(method f) returns bool = f.selector == sig:initialize(address).selector;

/// Only the owner can point the contract at another Access Control Manager (AccessControlledV8.sol
/// `setAccessControlManager`). `initialize` is filtered: it sets the first one, once, in the proxy's deployment
rule accessManagerChangesOnlyByOwner(env e, method f, calldataarg args) filtered {
    f -> !f.isView && !isInitialize(f)
} {
    address owner = currentContract._owner;
    address before = currentContract._accessControlManager;
    f(e, args);
    assert currentContract._accessControlManager != before => e.msg.sender == owner;
}

rule accessManagerChangesOnlyByOwnerSatisfy(env e, address next) {
    address before = currentContract._accessControlManager;
    setAccessControlManager(e, next);
    satisfy before != 0 && currentContract._accessControlManager != before;
}
