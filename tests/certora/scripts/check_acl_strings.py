"""Check that every Access Control Manager permission string is the signature of the function that checks it.

The Certora access rules model the ACM answer per caller and cannot see the string, so a setter that checks another
function's permission would still pass them. This script closes that gap: the string in every `_checkAccessAllowed`,
`_requireGuardConfig` and `isAllowedToCall` must equal the canonical ABI signature of the external or public function
around it. Structs become tuples, contracts become address, enums become uint8. The wrappers above may pass on their
own string parameter. Anything else (a constant, a modifier, an internal helper, an unknown type) fails.

Usage: python3 tests/certora/scripts/check_acl_strings.py [dir]   (default contracts/, exit code 1 on any problem)
"""
import pathlib
import re
import sys

ELEMENTARY = re.compile(r"(u?int\d*|address|bool|string|bytes\d*)$")
# Position of the permission string in the arguments of each check
CHECKS = {"_checkAccessAllowed": 0, "_requireGuardConfig": 0, "isAllowedToCall": 1}


def blank(text):
    return re.sub(r"[^\n]", " ", text)


def strip(src):
    """Return the source without comments, and the same with string contents blanked; offsets do not move."""
    token = r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/'
    code = re.sub(token, lambda m: blank(m[0]) if m[0][0] == "/" else m[0], src, flags=re.S)
    masked = re.sub(token, lambda m: '"' + blank(m[0][1:-1]) + '"', code, flags=re.S)
    return code, masked


def close(masked, start):
    """Offset of the bracket that closes the one at `start`."""
    depth = 0
    for i in range(start, len(masked)):
        depth += (masked[i] in "({[") - (masked[i] in ")}]")
        if depth == 0:
            return i
    raise ValueError("unbalanced brackets")


def split_args(text, masked):
    parts, depth, last = [], 0, 0
    for i, c in enumerate(masked):
        depth += (c in "({[") - (c in ")}]")
        if c == "," and depth == 0:
            parts.append(text[last:i].strip())
            last = i + 1
    return [p for p in parts + [text[last:].strip()] if p]


def collect_types(sources):
    """Map each user type, by bare and by qualified name, to every (kind, body, owner) declared under that name."""
    types = {}
    for _, masked in sources.values():
        owners = []
        for m in re.finditer(r"\b(?:contract|interface|library)\s+(\w+)[^{};]*\{", masked):
            owners.append((m.end() - 1, close(masked, m.end() - 1), m[1]))
            types.setdefault(m[1], set()).add(("contract", "", ""))
        for m in re.finditer(r"\b(struct|enum)\s+(\w+)\s*\{|\b(type)\s+(\w+)\s+is\s+(\w+)\s*;", masked):
            kind, name = m[1] or m[3], m[2] or m[4]
            body = m[5] if m[3] else masked[m.end() : close(masked, m.end() - 1)]
            owner = next((o for a, b, o in owners if a < m.start() < b), "")
            for key in {name, f"{owner}.{name}" if owner else name}:
                types.setdefault(key, set()).add((kind, body, owner))
    return types


def abi_type(decl, types, owner="", named=None):
    """Canonical ABI type of a parameter or struct field. `owner` is the contract the declaration sits in.

    `named` holds the words of the file: of several types with one name, only those whose owner it mentions count.
    """
    m = re.match(r"([\w.]+)\s*((?:\[\s*\d*\s*\]\s*)*)", decl)
    if not m:
        raise ValueError(f"cannot read the type of '{decl}'")
    base, dims = m[1], re.sub(r"\s", "", m[2])
    if ELEMENTARY.match(base):
        return (base + "256" if base in ("uint", "int") else base) + dims
    found = types.get(f"{owner}.{base}") or types.get(base, set())
    if len(found) > 1 and named:
        found = {t for t in found if t[2] in named}
    if len(found) != 1:
        raise ValueError(f"type {base} has {len(found)} declarations")
    kind, body, inner = next(iter(found))
    if kind == "struct":
        fields = [f.strip() for f in body.split(";") if f.strip()]
        return "(" + ",".join(abi_type(f, types, inner, named) for f in fields) + ")" + dims
    if kind == "type":
        return abi_type(body, types, named=named) + dims
    return {"contract": "address", "enum": "uint8"}[kind] + dims


def check(sources):
    """Return the number of strings compared and the list of problems. `sources` maps a path to `strip(source)`."""
    types = collect_types(sources)
    checked, problems = 0, []
    for path, (code, masked) in sources.items():
        named = set(re.findall(r"\w+", masked))
        owners = [
            (m.end() - 1, close(masked, m.end() - 1), m[1])
            for m in re.finditer(r"\b(?:contract|interface|library)\s+(\w+)[^{};]*\{", masked)
        ]
        functions = []
        for m in re.finditer(r"\bfunction\s+(\w+)\s*\(", masked):
            params_end = close(masked, m.end() - 1)
            body = re.compile(r"[{;]").search(masked, params_end)
            if body[0] == "{":
                params = split_args(code[m.end() : params_end], masked[m.end() : params_end])
                span = (body.start(), close(masked, body.start()))
                functions.append((*span, m[1], params, masked[params_end : body.start()]))

        for m in re.finditer(r"\b(" + "|".join(CHECKS) + r")\s*\(", masked):
            if re.search(r"\bfunction\s+$", masked[: m.start()]):
                continue  # the declaration of a wrapper
            where = f"{path}:{code.count(chr(10), 0, m.start()) + 1}"
            end = close(masked, m.end() - 1)
            args = split_args(code[m.end() : end], masked[m.end() : end])
            arg = args[CHECKS[m[1]]] if len(args) > CHECKS[m[1]] else ""
            function = next((f for f in functions if f[0] < m.start() < f[1]), None)
            if function is None:
                problems.append(f"{where}: {m[1]} is not inside a function")
                continue
            _, _, name, params, modifiers = function
            if name in CHECKS and f"string memory {arg}" in params:
                continue  # a wrapper passing on its own string, checked where the wrapper is called
            if not re.fullmatch(r'"[^"]*"', arg):
                problems.append(f"{where}: {name} checks '{arg}', which is not a string literal")
                continue
            if not re.search(r"\b(external|public)\b", modifiers):
                problems.append(f"{where}: {name} checks {arg} but is not external or public")
                continue
            owner = next((o for a, b, o in owners if a < m.start() < b), "")
            try:
                signature = f"{name}({','.join(abi_type(p, types, owner, named) for p in params)})"
            except ValueError as error:
                problems.append(f"{where}: {name}: {error}")
                continue
            checked += 1
            if arg != f'"{signature}"':
                problems.append(f'{where}: {name} checks {arg}, expected "{signature}"')
    return checked, problems


def self_check():
    """A right string passes; a wrong one, a constant and a modifier are each reported."""
    template = """
        interface IBank { struct Leg { IBank bank; uint amount; } enum Mode { Off, On } }
        contract Bank {
            // _checkAccessAllowed("ignored()")
            modifier gated() { %s _; }
            function move(IBank.Leg[] calldata legs, IBank to, IBank.Mode mode, string memory note) external {
                _checkAccessAllowed(%s);
            }
        }"""
    right = '"move((address,uint256)[],address,uint8,string)"'
    cases = [
        ("", right, (1, 0)),
        ("", '"move((address,uint256),address,uint8,string)"', (1, 1)),
        ("", "MOVE_ROLE", (0, 1)),
        ('_checkAccessAllowed("gated()");', right, (1, 1)),
    ]
    for modifier, arg, expected in cases:
        checked, problems = check({"self check": strip(template % (modifier, arg))})
        assert (checked, len(problems)) == expected, (arg, checked, problems)


def main(root):
    self_check()
    paths = sorted(pathlib.Path(root).rglob("*.sol"))
    checked, problems = check({str(p): strip(p.read_text()) for p in paths})
    for problem in problems:
        print(problem)
    print(f"checked {checked} permission strings in {len(paths)} files, {len(problems)} problems")
    return 1 if problems or not checked else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "contracts"))
