// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

/// @dev Position account salt written out on its own, so a spec can compare it with the one the manager computes.
contract RelativePositionManagerHarness {
    function accountSalt(address user, address longVToken, address shortVToken) external pure returns (bytes32) {
        return keccak256(abi.encodePacked(user, longVToken, shortVToken));
    }
}
