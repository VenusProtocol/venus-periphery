/*
 * ERC20 model for every token the contracts call: plain balances and allowances, no fee, rebase or hook.
 *
 * Every transfer moves exactly the amount, or reverts on a short balance or allowance. `tokenFailsG[token]` lets a
 * token revert for any other reason (paused, blocked account), so no rule gets a working token for free.
 * The SafeERC20 wrappers are replaced as well, because their low-level calls hide the selector from the prover.
 * `executingContract` is the contract whose storage the code runs on.
 */

methods {
    function _.balanceOf(address account) external => tokenBalanceG[calledContract][account] expect uint256;
    function _.allowance(address owner, address spender) external
        => tokenAllowanceG[calledContract][owner][spender] expect uint256;
    function _.approve(address spender, uint256 amount) external with (env e)
        => tokenApproveOk(calledContract, e.msg.sender, spender, amount) expect bool;
    function _.transfer(address to, uint256 amount) external with (env e)
        => tokenTransferOk(calledContract, e.msg.sender, to, amount) expect bool;
    function _.transferFrom(address from, address to, uint256 amount) external with (env e)
        => tokenTransferFromOk(calledContract, e.msg.sender, from, to, amount) expect bool;

    function _.safeTransfer(address token, address to, uint256 amount) internal
        => tokenTransfer(token, executingContract, to, amount) expect void;
    function _.safeTransferFrom(address token, address from, address to, uint256 amount) internal
        => tokenTransferFrom(token, executingContract, from, to, amount) expect void;
    function _.forceApprove(address token, address spender, uint256 amount) internal
        => tokenApprove(token, executingContract, spender, amount) expect void;
}

ghost mapping(address => mapping(address => uint256)) tokenBalanceG;
ghost mapping(address => mapping(address => mapping(address => uint256))) tokenAllowanceG;
persistent ghost mapping(address => bool) tokenFailsG;

function tokenTransfer(address token, address from, address to, uint256 amount) {
    if (tokenFailsG[token] || to == 0 || tokenBalanceG[token][from] < amount) {
        revert();
    }
    tokenBalanceG[token][from] = assert_uint256(tokenBalanceG[token][from] - amount);
    // Balances of a standard token add up to a total supply that fits in uint256
    tokenBalanceG[token][to] = require_uint256(tokenBalanceG[token][to] + amount);
}

function tokenTransferFrom(address token, address spender, address from, address to, uint256 amount) {
    uint256 allowed = tokenAllowanceG[token][from][spender];
    if (allowed < amount) {
        revert();
    }
    // An unlimited allowance is not spent, as in OpenZeppelin ERC20
    if (allowed != max_uint256) {
        tokenAllowanceG[token][from][spender] = assert_uint256(allowed - amount);
    }
    tokenTransfer(token, from, to, amount);
}

function tokenApprove(address token, address owner, address spender, uint256 amount) {
    if (tokenFailsG[token]) {
        revert();
    }
    tokenAllowanceG[token][owner][spender] = amount;
}

/// The external calls also return true
function tokenTransferOk(address token, address from, address to, uint256 amount) returns bool {
    tokenTransfer(token, from, to, amount);
    return true;
}

function tokenTransferFromOk(address token, address spender, address from, address to, uint256 amount) returns bool {
    tokenTransferFrom(token, spender, from, to, amount);
    return true;
}

function tokenApproveOk(address token, address owner, address spender, uint256 amount) returns bool {
    tokenApprove(token, owner, spender, amount);
    return true;
}
