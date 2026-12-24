// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import {
    LeverageStrategiesManager,
    IComptroller,
    IVToken,
    SwapHelper
} from "../../../contracts/LeverageManager/LeverageStrategiesManager.sol";

/// @dev Exposes the two exit handlers of the flash loan callback, with the context their entry points store first.
contract LeverageStrategiesManagerMathHarness is LeverageStrategiesManager {
    constructor(
        IComptroller comptroller,
        SwapHelper swapHelper_,
        IVToken vBNB_
    ) LeverageStrategiesManager(comptroller, swapHelper_, vBNB_) {}

    function handleExitCollateral(
        address onBehalf,
        IVToken collateral,
        uint256 collateralToSwap,
        IVToken borrowMarket,
        uint256 flashAmount,
        uint256 fee,
        bytes calldata swapData
    ) external returns (uint256) {
        collateralMarket = collateral;
        collateralAmount = collateralToSwap;
        return _handleExitCollateral(onBehalf, borrowMarket, flashAmount, fee, swapData);
    }

    function handleExitSingleAsset(
        address onBehalf,
        IVToken market,
        uint256 flashAmount,
        uint256 fee
    ) external returns (uint256) {
        return _handleExitSingleAsset(onBehalf, market, flashAmount, fee);
    }
}
