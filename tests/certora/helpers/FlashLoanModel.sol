// SPDX-License-Identifier: BSD-3-Clause
pragma solidity ^0.8.25;

/// @dev The flash loan callback both leverage and migration contracts implement.
interface IFlashLoanCallback {
    function executeOperation(
        address[] calldata vTokens,
        uint256[] calldata amounts,
        uint256[] calldata premiums,
        address initiator,
        address onBehalf,
        bytes calldata param
    ) external returns (bool success, uint256[] memory repayAmounts);
}

/// @dev Entry points FlashLoanSummary.spec replaces with the token and debt ledgers.
interface IFlashLoanLedger {
    function flashLend(
        address caller,
        address onBehalf,
        address receiver,
        address vToken,
        uint256 amount
    ) external returns (uint256 fee);

    function flashSettle(
        address onBehalf,
        address receiver,
        address vToken,
        uint256 amount,
        uint256 fee,
        uint256 repayAmount
    ) external;
}

/// @dev One market `executeFlashLoan` of the Core comptroller: lends, runs the receiver's real callback with the caller
/// as `initiator`, then settles. The conf links the contract under check to it.
contract FlashLoanModel {
    function executeFlashLoan(
        address payable onBehalf,
        address payable receiver,
        address[] memory vTokens,
        uint256[] memory amounts,
        bytes memory param
    ) external {
        require(vTokens.length == 1 && amounts.length == 1);
        uint256[] memory fees = new uint256[](1);
        fees[0] = IFlashLoanLedger(address(this)).flashLend(msg.sender, onBehalf, receiver, vTokens[0], amounts[0]);

        (bool success, uint256[] memory repayAmounts) = IFlashLoanCallback(receiver).executeOperation(
            vTokens,
            amounts,
            fees,
            msg.sender,
            onBehalf,
            param
        );
        require(success && repayAmounts.length == 1);

        IFlashLoanLedger(address(this)).flashSettle(
            onBehalf,
            receiver,
            vTokens[0],
            amounts[0],
            fees[0],
            repayAmounts[0]
        );
    }
}
