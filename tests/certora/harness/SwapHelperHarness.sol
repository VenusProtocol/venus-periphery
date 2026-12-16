// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import { SwapHelper } from "../../../contracts/SwapHelper/SwapHelper.sol";

/// @dev SwapHelper with its internal digest and the content of its call list made readable.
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

    /// @dev The arguments of list entry `i`. Reverts unless the entry is exactly an encoded `sweep` call.
    function sweepInList(bytes[] calldata calls, uint256 i) external pure returns (address token, address to) {
        return _decodeSweep(calls[i]);
    }

    /// @dev Same for one encoded call
    function sweepInData(bytes calldata data) external pure returns (address token, address to) {
        return _decodeSweep(data);
    }

    function _decodeSweep(bytes calldata data) private pure returns (address, address) {
        require(data.length == 68 && bytes4(data) == SwapHelper.sweep.selector);
        return abi.decode(data[4:], (address, address));
    }
}
