// SPDX-License-Identifier: BSD-3-Clause
pragma solidity ^0.8.25;

import {
    ApproxParams,
    LimitOrderData,
    TokenInput,
    TokenOutput
} from "@pendle/core-v2/contracts/interfaces/IPAllActionTypeV3.sol";

/// @dev Entry points PendlePTVaultAdapterSummary.spec replaces with the token ledger.
interface IPendleLedger {
    function routerBuysPt(
        address caller,
        address receiver,
        address market,
        uint256 minPtOut
    ) external returns (uint256 nativeBack, uint256 reported);

    function routerSellsPt(
        address caller,
        address receiver,
        address source,
        uint256 ptIn,
        address tokenOut,
        uint256 minTokenOut
    ) external returns (uint256 reported);
}

/// @dev The three Pendle router calls the adapter makes. Tokens move in the spec's ledger, native BNB moves for
/// real: the router keeps the value sent and pays any amount back through the adapter's `receive`. The conf links
/// `adapter`.
contract PendleRouterModel {
    address payable internal adapter;

    function swapExactTokenForPt(
        address receiver,
        address market,
        uint256 minPtOut,
        ApproxParams calldata,
        TokenInput calldata,
        LimitOrderData calldata
    ) external payable returns (uint256, uint256, uint256) {
        (uint256 nativeBack, uint256 reported) = IPendleLedger(address(this)).routerBuysPt(
            msg.sender,
            receiver,
            market,
            minPtOut
        );
        adapter.transfer(nativeBack);
        return (reported, 0, 0);
    }

    function swapExactPtForToken(
        address receiver,
        address market,
        uint256 exactPtIn,
        TokenOutput calldata output,
        LimitOrderData calldata
    ) external returns (uint256, uint256, uint256) {
        uint256 reported = IPendleLedger(address(this)).routerSellsPt(
            msg.sender,
            receiver,
            market,
            exactPtIn,
            output.tokenOut,
            output.minTokenOut
        );
        return (reported, 0, 0);
    }

    function redeemPyToToken(
        address receiver,
        address yt,
        uint256 netPyIn,
        TokenOutput calldata output
    ) external returns (uint256, uint256) {
        uint256 reported = IPendleLedger(address(this)).routerSellsPt(
            msg.sender,
            receiver,
            yt,
            netPyIn,
            output.tokenOut,
            output.minTokenOut
        );
        return (reported, 0);
    }
}
