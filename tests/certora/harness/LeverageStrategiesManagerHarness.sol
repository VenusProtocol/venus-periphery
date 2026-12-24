// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import { LeverageStrategiesManager } from "../../../contracts/LeverageManager/LeverageStrategiesManager.sol";
import { SwapHelper } from "../../../contracts/SwapHelper/SwapHelper.sol";
import { IComptroller } from "../../../contracts/Interfaces/IComptroller.sol";
import { IVToken } from "../../../contracts/Interfaces/IVToken.sol";

/// @dev Adds views of two transient fields the callback reads. Everything else is the production code.
contract LeverageStrategiesManagerHarness is LeverageStrategiesManager {
    constructor(
        IComptroller comptroller_,
        SwapHelper swapHelper_,
        IVToken vBNB_
    ) LeverageStrategiesManager(comptroller_, swapHelper_, vBNB_) {}

    function runningCaller() external view returns (address) {
        return operationInitiator;
    }

    function runningOperation() external view returns (uint8) {
        return uint8(operationType);
    }
}
