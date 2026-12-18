"""Check that the RelativePositionManager copy the Prover runs on still matches the production contract.

The RelativePositionManager confs verify harness/RelativePositionManagerCopy.sol, so a change made only to the contract
would never reach the Prover. RelativePositionManagerCopy.diff, next to this script, holds the known differences. This
script applies it to the contract and the result must equal the copy, so any other change in either file fails. Each
changed block must be found exactly once. Line numbers in the diff are not read.

Usage: python3 tests/certora/scripts/check_manager_copy.py [contract copy diff]   (exit code 1 on any problem)
After reviewing an intended change, refresh the known differences from the repo root:
  diff -u --label contract --label copy contracts/RelativePositionManager/RelativePositionManager.sol \\
    tests/certora/harness/RelativePositionManagerCopy.sol > tests/certora/scripts/RelativePositionManagerCopy.diff
"""
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEFAULTS = [
    HERE.parents[2] / "contracts/RelativePositionManager/RelativePositionManager.sol",
    HERE.parent / "harness/RelativePositionManagerCopy.sol",
    HERE / "RelativePositionManagerCopy.diff",
]


def read_hunks(diff):
    """Return the (old lines, new lines) of each block of a unified diff."""
    hunks = []
    for line in diff.rstrip("\n").split("\n"):
        mark, text = line[:1] or " ", line[1:]  # an editor may strip the space of an empty context line
        if line.startswith("@@"):
            hunks.append(([], []))
        elif hunks:
            if mark not in " +-":
                raise ValueError(f"cannot read the diff line '{line}'")
            if mark != "+":
                hunks[-1][0].append(text)
            if mark != "-":
                hunks[-1][1].append(text)
    return hunks


def check(contract, copy, diff):
    """Return the first problem found, or None when the contract with the diff applied equals the copy."""
    lines, wanted = contract.split("\n"), copy.split("\n")
    hunks = read_hunks(diff)
    if not hunks:
        return "the diff holds no changes"
    for old, new in hunks:
        found = [i for i in range(len(lines) - len(old) + 1) if lines[i : i + len(old)] == old]
        if len(found) != 1:
            return f"a block of the diff is in the contract {len(found)} times, expected once:\n" + "\n".join(old)
        lines[found[0] : found[0] + len(old)] = new
    for number, (line, want) in enumerate(zip(lines, wanted), 1):
        if line != want:
            return f"copy line {number} is\n{want}\nbut the contract gives\n{line}"
    if len(lines) != len(wanted):
        return f"the copy has {len(wanted)} lines, the contract gives {len(lines)}"
    return None


def self_check():
    """The known difference passes, at any line; one changed, added or removed line in either file is reported."""
    contract, copy = "a\nb\nold\nc\nd\n", "a\nb\nnew\nc\nd\n"
    diff = "--- contract\n+++ copy\n@@ -2,3 +2,3 @@\n b\n-old\n+new\n c\n"
    assert check(contract, copy, diff) is None
    assert check("top\n" + contract, "top\n" + copy, diff) is None
    for before, after in [("a\n", "x\n"), ("b\n", "x\n"), ("d\n", ""), ("d\n", "d\nx\n")]:
        assert check(contract.replace(before, after), copy, diff)
        assert check(contract, copy.replace(before, after), diff)
    assert check(contract.replace("old", "x"), copy, diff) and check(contract, copy.replace("new", "x"), diff)
    assert check(contract + contract, copy + copy, diff) and check(copy, copy, "")


def main(paths):
    self_check()
    problem = check(*(pathlib.Path(p).read_bytes().decode("utf-8") for p in paths))
    print(problem or "the copy matches the contract apart from the known differences")
    return 1 if problem else 0


if __name__ == "__main__":
    if len(sys.argv) not in (1, 4):
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:] or DEFAULTS))
