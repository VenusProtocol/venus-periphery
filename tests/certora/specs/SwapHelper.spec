import "../helpers/SwapHelperCheckSummary.spec";

/*
 * SwapHelper: salts are used once, what `multicall` rejects, what it and `genericCall` call, the reentrancy lock, and
 * who can use the other functions.
 *
 * The digest is any value here, since none of these rules reads it; SwapHelperDigest.spec runs the real one. Outside
 * code and signatures are in SwapHelperCheckSummary.spec. SwapHelperHarness.sol only adds views.
 *
 * Calldata: the Prover's call hook gives a call's target, value and data length, not its data. The content is followed
 * by running the real `sweep` whenever the data SwapHelper sends to itself is an encoded `sweep`; every other call
 * returns anything or reverts.
 *
 * Limits: the rules cover lists of at most 4 calls (`loop_iter` in the conf), the length of a real swap list. The
 * calls can have any length. Signatures go up to 224 bytes; a valid one is always 65.
 */

methods {
    function sweepInList(bytes[], uint256) external returns (address, address) envfree;
    function sweepInData(bytes) external returns (address, address) envfree;

    function SwapHelper._hashMulticall(address, bytes[] calldata, uint256, bytes32) internal returns (bytes32)
        => NONDET;

    unresolved external in _._ => DISPATCH [SwapHelperHarness.sweep(address, address)] default HAVOC_ECF;
}

/// Calls SwapHelper's own code made: how many, whether one went elsewhere or carried BNB, whether one failed
persistent ghost mathint callsMadeG;
persistent ghost bool calledElsewhereG;
persistent ghost bool callFailedG;
/// Data length of each of these calls, by position, and the last target and value
persistent ghost mapping(mathint => uint256) callLengthG;
persistent ghost address callTargetG;
persistent ghost uint256 callValueG;

hook CALL(uint g, address target, uint value, uint argsOffset, uint argsLength, uint retOffset, uint retLength) uint rc {
    if (executingContract == currentContract) {
        callLengthG[callsMadeG] = argsLength;
        callTargetG = target;
        callValueG = value;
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

/// The call at each position carries data of exactly that list entry's length (SwapHelper.sol:166)
rule multicallSendsEachEntryAtItsLength(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature, uint256 i
) {
    // Start of the count
    require callsMadeG == 0;
    // Scenario under test: one position of the list
    require i < calls.length;
    uint256 length = calls[i].length;
    multicall(e, calls, deadline, salt, signature);
    assert callLengthG[i] == length;
}

/// Two entries of different lengths
rule multicallSendsEachEntryAtItsLengthSatisfy(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    // Start of the count
    require callsMadeG == 0;
    multicall(e, calls, deadline, salt, signature);
    satisfy calls.length == 2 && callLengthG[0] == 68 && callLengthG[1] == 100;
}

/// A list of two `sweep` calls runs both, each with its own arguments and in list order: the first receiver gets the
/// whole balance of its token, and the second gets nothing when it names the same token (SwapHelper.sol:165 to :172)
rule multicallRunsEachEntryInOrder(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    address token1; address to1;
    address token2; address to2;
    // Scenario under test: two entries, both `sweep`, that pay someone other than SwapHelper
    require calls.length == 2;
    token1, to1 = sweepInList(calls, 0);
    token2, to2 = sweepInList(calls, 1);
    require to1 != currentContract && to2 != currentContract;
    uint256 held1 = tokenBalanceG[token1][currentContract];
    uint256 held2 = tokenBalanceG[token2][currentContract];
    uint256 before1 = tokenBalanceG[token1][to1];
    uint256 before2 = tokenBalanceG[token2][to2];

    multicall(e, calls, deadline, salt, signature);

    assert tokenBalanceG[token1][to1] == before1 + held1;
    assert tokenBalanceG[token2][to2]
        == before2 + (token1 != token2 ? to_mathint(held2) : to1 == to2 ? to_mathint(held1) : 0);
}

/// Two tokens go to two receivers
rule multicallRunsEachEntryInOrderTwoTokensSatisfy(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    address token1; address to1;
    address token2; address to2;
    require calls.length == 2;
    token1, to1 = sweepInList(calls, 0);
    token2, to2 = sweepInList(calls, 1);
    uint256 before1 = tokenBalanceG[token1][to1];
    uint256 before2 = tokenBalanceG[token2][to2];
    multicall(e, calls, deadline, salt, signature);
    satisfy token1 != token2 && to1 != to2
        && tokenBalanceG[token1][to1] > before1 && tokenBalanceG[token2][to2] > before2;
}

/// One token, two receivers: the first one is paid
rule multicallRunsEachEntryInOrderOneTokenSatisfy(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    address token1; address to1;
    address token2; address to2;
    require calls.length == 2;
    token1, to1 = sweepInList(calls, 0);
    token2, to2 = sweepInList(calls, 1);
    uint256 before1 = tokenBalanceG[token1][to1];
    multicall(e, calls, deadline, salt, signature);
    satisfy token1 == token2 && to1 != to2 && tokenBalanceG[token1][to1] > before1;
}

/// While a multicall runs, another one reverts. `sweep`, `genericCall` and `approveMax` have no lock, since the running
/// multicall calls them (SwapHelper.sol:142)
rule multicallCannotBeReentered(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    // Scenario under test: a multicall is running (2 is the guard's entered value)
    require currentContract._status == 2;
    multicall@withrevert(e, calls, deadline, salt, signature);
    assert lastReverted;
}

/// With the lock open the call goes through and opens the lock again
rule multicallCannotBeReenteredSatisfy(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    multicall(e, calls, deadline, salt, signature);
    satisfy currentContract._status == 1;
}

// ---------------------------------------------------------------- genericCall

/// A `genericCall` that goes through made one call, to the given target, without BNB, with data of the given length,
/// and that call did not fail (SwapHelper.sol:186)
rule genericCallCallsTheTargetAndSucceeds(env e, address target, bytes data) {
    // Start of the count
    require callsMadeG == 0 && !callFailedG;
    genericCall(e, target, data);
    assert callsMadeG == 1;
    assert !callFailedG;
    assert callTargetG == target && callValueG == 0;
    assert callLengthG[0] == data.length;
}

rule genericCallCallsTheTargetAndSucceedsSatisfy(env e, address target, bytes data) {
    // Start of the count
    require callsMadeG == 0;
    genericCall(e, target, data);
    satisfy callsMadeG == 1 && target != currentContract && target != 0 && callLengthG[0] == 100;
}

/// The target gets the given data unchanged: an encoded `sweep` sent to SwapHelper itself sweeps the named token to the
/// named receiver (SwapHelper.sol:186)
rule genericCallSendsTheGivenData(env e, bytes data) {
    address token; address to;
    // Scenario under test: a `sweep` that pays someone other than SwapHelper
    token, to = sweepInData(data);
    require to != currentContract;
    uint256 held = tokenBalanceG[token][currentContract];
    uint256 before = tokenBalanceG[token][to];
    genericCall(e, currentContract, data);
    assert tokenBalanceG[token][to] == before + held;
    assert tokenBalanceG[token][currentContract] == 0;
}

rule genericCallSendsTheGivenDataSatisfy(env e, bytes data) {
    address token; address to;
    token, to = sweepInData(data);
    uint256 before = tokenBalanceG[token][to];
    genericCall(e, currentContract, data);
    satisfy tokenBalanceG[token][to] > before;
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
