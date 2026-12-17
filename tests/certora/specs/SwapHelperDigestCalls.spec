import "./SwapHelperDigest.spec";

/*
 * SwapHelper digest: two requests with the same digest hold the same calls. Same setup as SwapHelperDigest.spec.
 *
 * Limits: lists of at most 3 calls (`loop_iter` in the conf), each at most 224 bytes long (the Prover's default bound on
 * hashed data). Larger sizes timed out.
 */

/// Two requests with the same digest have the same number of calls and the same hash for each call
/// (SwapHelper.sol:252 to :259)
rule digestBindsEveryCall(
    env e, address caller, bytes[] calls1, bytes[] calls2, uint256 deadline, bytes32 salt, uint256 i
) {
    bytes32 digest1 = hashMulticall(e, caller, calls1, deadline, salt);
    bytes32 digest2 = hashMulticall(e, caller, calls2, deadline, salt);
    assert digest1 == digest2 => calls1.length == calls2.length;
    // Scenario under test: one position of the first list
    require i < calls1.length;
    bytes32 hash1 = callHash(calls1, i);
    bytes32 hash2 = callHash@withrevert(calls2, i);
    assert digest1 == digest2 => hash1 == hash2;
}

/// Lists that differ in one call only give different digests
rule digestBindsEveryCallSatisfy(
    env e, address caller, bytes[] calls1, bytes[] calls2, uint256 deadline, bytes32 salt, uint256 i
) {
    satisfy calls1.length == 2 && calls2.length == 2 && i < 2 && callHash(calls1, i) != callHash(calls2, i)
        && hashMulticall(e, caller, calls1, deadline, salt) != hashMulticall(e, caller, calls2, deadline, salt);
}
