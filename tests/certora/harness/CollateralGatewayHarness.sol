// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import { CollateralGateway } from "../../../contracts/CollateralGateway/CollateralGateway.sol";
import { IComptroller } from "../../../contracts/Interfaces/IComptroller.sol";
import { IPoolRegistry } from "../../../contracts/Interfaces/IPoolRegistry.sol";

/// @dev Gateway as deployed, plus getters for the migration state it keeps in transient storage.
contract CollateralGatewayHarness is CollateralGateway {
    constructor(
        IComptroller comptroller,
        IPoolRegistry poolRegistry,
        address owner_
    ) CollateralGateway(comptroller, poolRegistry, owner_) {}

    function migrationUser() external view returns (address) {
        return _migrationUser;
    }

    function migrationVToken() external view returns (address) {
        return _migrationVToken;
    }

    function migrationHub() external view returns (address) {
        return _migrationHub;
    }

    function migrationAsset() external view returns (address) {
        return _migrationAsset;
    }

    function migrationVhMarket() external view returns (address) {
        return _migrationVhMarket;
    }

    function migrationFlashAmount() external view returns (uint256) {
        return _migrationFlashAmount;
    }
}
