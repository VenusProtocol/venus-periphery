import "TokenSummary.spec";

/*
 * Outside code and signatures for the SwapHelper specs.
 *
 * - `ECDSA.recover` gives one fixed signer, any address, per digest and signature.
 * - Calls with calldata chosen by the caller are answered in each spec. What they run returns anything or reverts and
 *   cannot write SwapHelper's storage directly. A call back into SwapHelper, its own calls to itself included, runs one
 *   of its external functions. Rules about its state cover every one of those functions, so what they show for one
 *   call holds for nested calls too.
 */

methods {
    function backendSigner() external returns (address) envfree;
    function usedSalts(bytes32) external returns (bool) envfree;
    function owner() external returns (address) envfree;

    function ECDSA.recover(bytes32 digest, bytes memory signature) internal returns (address)
        => recoverSigner(digest, signature);
}

persistent ghost mapping(bytes32 => mapping(bytes32 => address)) signerG;

function recoverSigner(bytes32 digest, bytes signature) returns address {
    return signerG[digest][keccak256(signature)];
}
