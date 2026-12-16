import "../helpers/SwapHelperCheckSummary.spec";

/*
 * SwapHelper: salts are used once, what `multicall` rejects, what it calls, and who can use the other functions.
 *
 * The digest is any value here, since none of these rules reads it; SwapHelperDigest.spec runs the real one. Outside
 * code and signatures are in SwapHelperCheckSummary.spec.
 */

methods {
    function _hashMulticall(address, bytes[] calldata, uint256, bytes32) internal returns (bytes32) => NONDET;
}

/// Calls SwapHelper's own code made: how many, whether one went elsewhere or carried BNB, whether one failed
persistent ghost mathint callsMadeG;
persistent ghost bool calledElsewhereG;
persistent ghost bool callFailedG;

hook CALL(uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    if (executingContract == currentContract) {
        callsMadeG = callsMadeG + 1;
        if (target != currentContract || value != 0) {
            calledElsewhereG = true;
        }
        if (rc == 0) {
            callFailedG = true;
        }
    }
}

// ---------------------------------------------------------------- salts

/// No function turns a used salt back to unused (SwapHelper.sol:157). Views are filtered out: they cannot write.
rule usedSaltStaysUsed(env e, method f, calldataarg args, bytes32 salt) filtered { f -> !f.isView } {
    // Scenario under test: the salt was used before
    require usedSalts(salt);
    f(e, args);
    assert usedSalts(salt);
}

rule usedSaltStaysUsedSatisfy(env e, method f, calldataarg args, bytes32 salt) filtered { f -> !f.isView } {
    require usedSalts(salt);
    f(e, args);
    satisfy usedSalts(salt);
}

/// A multicall goes through only with an unused salt, and the salt is used afterwards (SwapHelper.sol:154 to :157)
rule multicallUsesItsSaltOnce(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    bool used0 = usedSalts(salt);
    multicall(e, calls, deadline, salt, signature);
    assert !used0;
    assert usedSalts(salt);
}

rule multicallUsesItsSaltOnceSatisfy(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    bool used0 = usedSalts(salt);
    multicall(e, calls, deadline, salt, signature);
    satisfy !used0 && usedSalts(salt) && calls.length == 2;
}

// ---------------------------------------------------------------- multicall

/// A passed deadline, an empty call list or an empty signature reverts (SwapHelper.sol:143 to :152)
rule multicallRejectsBadInput(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    multicall@withrevert(e, calls, deadline, salt, signature);
    bool reverted = lastReverted;
    assert e.block.timestamp > deadline => reverted;
    assert calls.length == 0 => reverted;
    assert signature.length == 0 => reverted;
}

/// The last second before the deadline still works
rule multicallRejectsBadInputSatisfy(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    multicall@withrevert(e, calls, deadline, salt, signature);
    satisfy !lastReverted && e.block.timestamp == deadline;
}

/// A multicall that goes through made one call per list entry, all to SwapHelper itself, and none of them failed
/// (SwapHelper.sol:165 to :172)
rule multicallCallsOnlyItselfAndAllSucceed(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    // Start of the count
    require callsMadeG == 0 && !calledElsewhereG && !callFailedG;
    multicall(e, calls, deadline, salt, signature);
    assert !calledElsewhereG;
    assert !callFailedG;
    assert callsMadeG == to_mathint(calls.length);
}

rule multicallCallsOnlyItselfAndAllSucceedSatisfy(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    // Start of the count
    require callsMadeG == 0;
    multicall(e, calls, deadline, salt, signature);
    satisfy callsMadeG == 2;
}

// ---------------------------------------------------------------- access

definition isOwnerOrSelf(method f) returns bool =
    f.selector == sig:genericCall(address,bytes).selector
    || f.selector == sig:sweep(address,address).selector
    || f.selector == sig:approveMax(address,address).selector;

/// `genericCall`, `sweep` and `approveMax` reject every caller but the owner and SwapHelper itself (SwapHelper.sol:114)
rule ownerOrSelfCallsRejectOthers(env e, method f, calldataarg args) filtered { f -> isOwnerOrSelf(f) } {
    address owner = owner();
    f@withrevert(e, args);
    assert e.msg.sender != owner && e.msg.sender != currentContract => lastReverted;
}

/// Both allowed callers get through
rule ownerOrSelfCallsRejectOthersOwnerSatisfy(env e, method f, calldataarg args) filtered { f -> isOwnerOrSelf(f) } {
    address owner = owner();
    f@withrevert(e, args);
    satisfy !lastReverted && e.msg.sender == owner && owner != currentContract;
}

rule ownerOrSelfCallsRejectOthersSelfSatisfy(env e, method f, calldataarg args) filtered { f -> isOwnerOrSelf(f) } {
    address owner = owner();
    f@withrevert(e, args);
    satisfy !lastReverted && e.msg.sender == currentContract && owner != currentContract;
}

/// `setBackendSigner` works only for the owner, with a nonzero signer, and stores it (SwapHelper.sol:229 to :235)
rule setBackendSignerNeedsOwnerAndNonzeroSigner(env e, address newSigner) {
    address owner = owner();
    setBackendSigner@withrevert(e, newSigner);
    bool reverted = lastReverted;
    assert e.msg.sender != owner || newSigner == 0 => reverted;
    assert !reverted => backendSigner() == newSigner;
}

rule setBackendSignerNeedsOwnerAndNonzeroSignerSatisfy(env e, address newSigner) {
    address signer0 = backendSigner();
    setBackendSigner(e, newSigner);
    satisfy newSigner != signer0;
}

/// No other function changes the backend signer. Views are filtered out: they cannot write.
rule onlySetBackendSignerChangesTheSigner(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    address signer0 = backendSigner();
    f(e, args);
    assert backendSigner() != signer0 => f.selector == sig:setBackendSigner(address).selector;
}

rule onlySetBackendSignerChangesTheSignerSatisfy(env e, method f, calldataarg args) filtered {
    f -> f.selector == sig:setBackendSigner(address).selector
} {
    address signer0 = backendSigner();
    f(e, args);
    satisfy backendSigner() != signer0;
}

/// The backend signer is never the zero address (SwapHelper.sol:104, :230)
invariant backendSignerIsNeverZero()
    backendSigner() != 0
    filtered { f -> !f.isView }

rule backendSignerIsNeverZeroSatisfy(env e, method f, calldataarg args) filtered { f -> !f.isView } {
    requireInvariant backendSignerIsNeverZero();
    f(e, args);
    satisfy backendSigner() != 0;
}
