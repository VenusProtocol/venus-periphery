// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import { SwapHelper } from "../../../contracts/SwapHelper/SwapHelper.sol";

/// @dev SwapHelper with its internal digest made readable.
contract SwapHelperHarness is SwapHelper {
    constructor(address backendSigner_) SwapHelper(backendSigner_) {}

    function hashMulticall(
        address caller,
        bytes[] calldata calls,
        uint256 deadline,
        bytes32 salt
    ) external view returns (bytes32) {
        return _hashMulticall(caller, calls, deadline, salt);
    }

    function callHash(bytes[] calldata calls, uint256 i) external pure returns (bytes32) {
        return keccak256(calls[i]);
    }
}
