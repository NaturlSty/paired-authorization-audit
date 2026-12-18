"""Compile Aspire's pinned resolver offline and check the 28 archived projections."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
# The PowerShell runner also verifies the two C# source snapshots before extraction.
PINNED = {
    "compile-run.ps1": "91209987f8b09f9354cef498ace1b5ac4496a83d26010234ac21a5b7b95df64b",
    "Harness.cs.in": "62fde3efe09f77f40f961cd58a63c298344ab5b423bda80c4ab4c84ec12668d2",
    "cases.sha256.json": "2bfbd141d45cb0844891f173ab12e0664efb561c5c0a8530e6c2925f6f247139",
}


def object_hash(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def run_resolver(fixtures):
    """Execute the local C# resolver on all 22 destination and six identity cases."""
    for name, expected in PINNED.items():
        if sha256((ROOT / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"File digest differs from the archived version: {name}")
    expected = json.loads((ROOT / "cases.sha256.json").read_bytes())
    ids = [case["id"] for case in fixtures]
    if len(ids) != 28 or set(ids) != set(expected):
        raise ValueError("Expected each of the 28 original Aspire case identifiers exactly once")
    for case in fixtures:
        if object_hash(case) != expected[case["id"]]["input"]:
            raise ValueError(f"Fixture differs from the archive: {case['id']}")

    pwsh = shutil.which("pwsh")
    if not pwsh:
        raise RuntimeError("PowerShell 7 with C# 12 support is required. Add pwsh to PATH.")
    with TemporaryDirectory() as tmp:
        src = Path(tmp) / "input.json"
        dst = Path(tmp) / "output.json"
        src.write_bytes(json.dumps(fixtures, ensure_ascii=False).encode("utf-8"))
        result = subprocess.run(
            [pwsh, "-NoProfile", "-NonInteractive", "-File", str(ROOT / "compile-run.ps1"),
             str(src), str(dst)],
            cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
        )
        if result.returncode or not dst.is_file():
            raise RuntimeError("Aspire C# resolver failed.\n" + result.stderr + result.stdout)
        rows = json.loads(dst.read_bytes())
    if [row["id"] for row in rows] != ids:
        raise ValueError("The resolver did not return every input in its original order")
    for row in rows:
        if object_hash(row) != expected[row["id"]]["output"]:
            raise ValueError(f"Native response differs from the archive: {row['id']}")
    return rows
