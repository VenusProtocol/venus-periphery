// SPDX-License-Identifier: BSD-3-Clause
pragma solidity ^0.8.25;

/// @dev Entry points NativeSummary.spec replaces with the token and debt ledgers.
interface INativeLedger {
    function wrapCredit(address to, uint256 amount) external;

    function wrapBurn(address from, uint256 amount) external;

    function nativeMint(address minter) external;

    function nativeRepay(address borrower, uint256 amount) external;
}

/// @dev WBNB: holds the native value for real and keeps the wrapped balances in the spec's token ledger. The conf
/// links `user` to the contract under check, so a withdrawal runs that contract's real `receive`.
contract WbnbModel {
    address payable internal user;

    function deposit() external payable {
        INativeLedger(address(this)).wrapCredit(msg.sender, msg.value);
    }

    function withdraw(uint256 amount) external {
        require(msg.sender == user);
        INativeLedger(address(this)).wrapBurn(msg.sender, amount);
        user.transfer(amount);
    }
}

/// @dev The payable calls of vBNB. The native value stays here for real.
contract VbnbModel {
    function mint() external payable {
        INativeLedger(address(this)).nativeMint(msg.sender);
    }

    function repayBorrowBehalf(address borrower) external payable {
        INativeLedger(address(this)).nativeRepay(borrower, msg.value);
    }
}
