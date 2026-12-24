// SPDX-License-Identifier: BSD-3-Clause
pragma solidity ^0.8.25;

/// @dev Entry point SwapHelperSummary.spec replaces with the token ledger.
interface ISwapLedger {
    function swapPays(address caller) external;
}

/// @dev Stand-in for SwapHelper as the contracts under check call it: a raw call with calldata the user chose. The
/// specs route that call to `multicall`, whatever the calldata holds.
contract SwapHelperModel {
    function multicall(bytes[] calldata, uint256, bytes32, bytes calldata) external {
        ISwapLedger(address(this)).swapPays(msg.sender);
    }
}
