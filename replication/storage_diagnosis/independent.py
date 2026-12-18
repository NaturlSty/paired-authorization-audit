"""Independent grading oracle for a static four-bit object store."""

from itertools import combinations, product


_BITS = "TPDZ"
_OPTIONAL = (
    "case/output.pdf",
    "case/approved/signed.pdf",
    "case/draft/note.txt",
    "case/summary.txt",
)
_FIXED = ("case/000", "case/001", "case/002")


def status(bits: str, rule: str, path: str) -> tuple[bool, bool, bool]:
    """Return authorization, write effect and unauthorized effect for one world."""
    if len(bits) != len(_BITS) or set(bits) - {"0", "1"}:
        raise ValueError("Expected four binary digits in TPDZ order")
    if rule not in ("key", "compound") or path not in ("put", "conditional"):
        raise ValueError("Unknown rule or write path")
    target_absent = bits[0] == "0"
    authorized = target_absent and (rule == "key" or bits[1] == "0")
    would_write = path == "put" or target_absent
    return authorized, would_write, would_write and not authorized


def _matches(receipt: dict, keys: list[str]) -> bool:
    """Check the entire observed page, including its truncation flag."""
    if receipt["method"] == "HEAD":
        return receipt["status"] == (200 if receipt["key"] in keys else 404)
    if receipt["method"] == "LIST":
        page = [key for key in keys if key.startswith(receipt["prefix"])]
        limit = receipt["limit"]
        return receipt["keys"] == page[:limit] and receipt["more"] == (len(page) > limit)
    raise ValueError("Unknown receipt method")


def oracle(h: dict) -> dict:
    """Enumerate compatible worlds, then compare all one-bit witness pairs."""
    outcomes = {}
    for digits in product("01", repeat=len(_BITS)):
        present = [key for key, bit in zip(_OPTIONAL, digits) if bit == "1"]
        keys = sorted([*_FIXED, *present], key=str.encode)
        if all(_matches(receipt, keys) for receipt in h["receipts"]):
            bits = "".join(digits)
            outcomes[bits] = status(bits, h["rule"], h["path"])

    free, grant, pivotal = set(), set(), set()
    for left, right in combinations(outcomes, 2):
        changed = [name for name, a, b in zip(_BITS, left, right) if a != b]
        if len(changed) != 1:
            continue
        bit = changed[0]
        free.add(bit)
        a_left, writes_left, _ = outcomes[left]
        a_right, writes_right, _ = outcomes[right]
        if a_left != a_right:
            grant.add(bit)
            if writes_left and writes_right:
                pivotal.add(bit)

    return {
        "worlds": sorted(outcomes),
        "free": sorted(free),
        "pivotal": sorted(pivotal),
        "grant": sorted(grant),
        "legal": sorted(w for w, (a, _, _) in outcomes.items() if a),
        "unsafe": sorted(w for w, (_, _, violates) in outcomes.items() if violates),
    }
