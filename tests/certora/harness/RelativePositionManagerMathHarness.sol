// SPDX-License-Identifier: BSD-3-Clause
pragma solidity 0.8.28;

import {
    RelativePositionManager,
    IVToken
} from "./RelativePositionManagerCopy.sol";

/// @dev Exposes the internal functions that do the arithmetic. Every getter calls the real function and adds no formula.
contract RelativePositionManagerMathHarness is RelativePositionManager {
    constructor(address comptroller, address leverageManager) RelativePositionManager(comptroller, leverageManager) {}

    function ceilDivOf(uint256 a, uint256 b) external pure returns (uint256) {
        return ceilDiv(a, b);
    }

    function treasuryGrossupOf(uint256 amount, uint256 treasuryPercent) external pure returns (uint256) {
        return _applyTreasuryGrossup(amount, treasuryPercent);
    }

    function maxLeverageOf(IVToken dsaVToken, address longVToken) external view returns (uint256) {
        return _getMaxLeverage(dsaVToken, longVToken);
    }

    function validateShortDust(address account, address token, uint256 balanceBefore, uint256 repaid) external view {
        _validateShortDust(account, token, balanceBefore, repaid);
    }

    function principalBalance(address user, address long, address short) external returns (uint256) {
        return _getSuppliedPrincipalBalance(positions[user][long][short]);
    }

    function longBalance(address user, address long, address short) external returns (uint256) {
        return _getLongCollateralBalance(positions[user][long][short]);
    }

    function principalAndLongBalance(
        address user,
        address long,
        address short
    ) external returns (uint256 principal, uint256 longAmount) {
        principal = _getSuppliedPrincipalBalance(positions[user][long][short]);
        longAmount = _getLongCollateralBalance(positions[user][long][short]);
    }

    /// @dev The balances the values are computed from, and the values
    function balancesAndValues(
        address user,
        address long,
        address short
    ) external returns (uint256 longAmount, uint256 principal, PositionValuesUSD memory values) {
        longAmount = _getLongCollateralBalance(positions[user][long][short]);
        principal = _getSuppliedPrincipalBalance(positions[user][long][short]);
        values = _getPositionValuesUSD(positions[user][long][short]);
    }

    function convertLongToPrincipal(
        address user,
        address long,
        address short,
        IVToken longVToken,
        IVToken dsaVToken,
        uint256 amount,
        bytes calldata swapData
    ) external {
        Position storage position = positions[user][long][short];
        _redeemLongAndSwapToDSA(position, position.positionAccount, longVToken, dsaVToken, amount, 0, swapData);
    }

    /// @dev The USD values and maximum leverage the utilization is computed from, and the utilization
    function valuesAndUtilization(
        address user,
        address long,
        address short
    ) external returns (PositionValuesUSD memory values, uint256 maxLeverage, UtilizationInfo memory utilization) {
        Position storage position = positions[user][long][short];
        values = _getPositionValuesUSD(position);
        maxLeverage = _getMaxLeverage(IVToken(position.dsaVToken), position.longVToken);
        utilization = _getUtilizationInfo(position);
    }

    /// @dev The USD values and utilization the borrow limit is computed from, and the limit
    function utilizationAndBorrowLimit(
        address user,
        address long,
        address short
    ) external returns (PositionValuesUSD memory values, UtilizationInfo memory utilization, uint256 maxBorrow) {
        Position storage position = positions[user][long][short];
        values = _getPositionValuesUSD(position);
        utilization = _getUtilizationInfo(position);
        maxBorrow = _calculateMaxBorrowAllowed(position);
    }

    /// @dev The long balance the band is computed from, and the band
    function closeAmounts(
        address user,
        address long,
        address short,
        uint256 fraction
    )
        external
        returns (
            uint256 longAmount,
            uint256 expectedLong,
            uint256 expectedShort,
            uint256 minLong,
            uint256 maxLong,
            uint256 maxShort
        )
    {
        Position storage position = positions[user][long][short];
        longAmount = _getLongCollateralBalance(position);
        (expectedLong, expectedShort, minLong, maxLong, maxShort) = _getProportionalCloseAmounts(position, fraction);
    }

    function validateProfitClose(
        address user,
        address long,
        address short,
        uint256 fraction,
        uint256 longToRedeem,
        uint256 minOutRepay
    ) external returns (uint256 longAmount, uint256 repay) {
        Position storage position = positions[user][long][short];
        longAmount = _getLongCollateralBalance(position);
        repay = _validateProfitClose(position, fraction, longToRedeem, minOutRepay);
    }

    function validateLossClose(
        address user,
        address long,
        address short,
        uint256 fraction,
        uint256 longToRedeem,
        uint256 repayFirst,
        uint256 minOutFirst,
        uint256 minOutSecond
    ) external returns (uint256 longAmount, uint256 repaySecond) {
        Position storage position = positions[user][long][short];
        longAmount = _getLongCollateralBalance(position);
        repaySecond = _validateLossClose(position, fraction, longToRedeem, repayFirst, minOutFirst, minOutSecond);
    }
}
