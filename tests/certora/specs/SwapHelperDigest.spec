import "../helpers/SwapHelperCheckSummary.spec";

/*
 * SwapHelper digest: `multicall` needs the backend signer's signature over the caller, the calls, the deadline and
 * the salt. The contract's own digest code runs, read through SwapHelperHarness.sol.
 *
 * The last EIP-712 step is written as a hash of the domain separator and the struct hash, without the fixed "\x19\x01"
 * prefix. As usual for the Prover, two different inputs never hash to the same value.
 *
 * Limits: the rules cover lists of at most 3 calls (`loop_iter` in the conf), each call and the signature at most 224
 * bytes long (the Prover's default bound on hashed data). A valid signature is always 65 bytes.
 */

methods {
    function callHash(bytes[], uint256) external returns (bytes32) envfree;

    function ECDSA.toTypedDataHash(bytes32 domainSeparator, bytes32 structHash) internal returns (bytes32)
        => typedDataHash(domainSeparator, structHash);

    unresolved external in _._ => DISPATCH [] default HAVOC_ECF;
}

function typedDataHash(bytes32 domainSeparator, bytes32 structHash) returns bytes32 {
    return keccak256(domainSeparator, structHash);
}

/// `multicall` reverts unless the signature recovers to `backendSigner` for the digest of this caller, these calls,
/// this deadline and this salt (SwapHelper.sol:159 to :163)
rule multicallNeedsBackendSignature(env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature) {
    bytes32 digest = hashMulticall(e, e.msg.sender, calls, deadline, salt);
    address signer = signerG[digest][keccak256(signature)];
    address expected = backendSigner();
    multicall@withrevert(e, calls, deadline, salt, signature);
    assert signer != expected => lastReverted;
}

rule multicallNeedsBackendSignatureSatisfy(
    env e, bytes[] calls, uint256 deadline, bytes32 salt, bytes signature
) {
    bytes32 digest = hashMulticall(e, e.msg.sender, calls, deadline, salt);
    multicall@withrevert(e, calls, deadline, salt, signature);
    satisfy !lastReverted && signerG[digest][keccak256(signature)] == backendSigner() && calls.length == 2;
}

/// Two requests with the same digest have the same caller, deadline and salt (SwapHelper.sol:259)
rule digestBindsCallerDeadlineAndSalt(
    env e, address caller1, address caller2, bytes[] calls1, bytes[] calls2, uint256 deadline1, uint256 deadline2,
    bytes32 salt1, bytes32 salt2
) {
    bytes32 digest1 = hashMulticall(e, caller1, calls1, deadline1, salt1);
    bytes32 digest2 = hashMulticall(e, caller2, calls2, deadline2, salt2);
    assert digest1 == digest2 => caller1 == caller2 && deadline1 == deadline2 && salt1 == salt2;
}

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

/// Two nonempty lists give the same digest
rule digestBindsCallerDeadlineAndSaltSatisfy(
    env e, address caller1, address caller2, bytes[] calls1, bytes[] calls2, uint256 deadline1, uint256 deadline2,
    bytes32 salt1, bytes32 salt2
) {
    satisfy hashMulticall(e, caller1, calls1, deadline1, salt1) == hashMulticall(e, caller2, calls2, deadline2, salt2)
        && calls1.length == 2;
}

/// Lists that differ in one call only give different digests
rule digestBindsEveryCallSatisfy(
    env e, address caller, bytes[] calls1, bytes[] calls2, uint256 deadline, bytes32 salt, uint256 i
) {
    satisfy calls1.length == 2 && calls2.length == 2 && i < 2 && callHash(calls1, i) != callHash(calls2, i)
        && hashMulticall(e, caller, calls1, deadline, salt) != hashMulticall(e, caller, calls2, deadline, salt);
}
