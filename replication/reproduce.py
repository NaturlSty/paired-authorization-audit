"""Verify and replay the released study. No network or model requests."""
from argparse import ArgumentParser
from pathlib import Path
from importlib.metadata import version, PackageNotFoundError
import hashlib
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def check_package():
    for line in (ROOT / 'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        expected, name = line.split('  ', 1)
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT) or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SystemExit(f"Content mismatch in {name}. Extract a fresh copy preserving all bytes.")


def check_runtime():
    if sys.version_info[:2] != (3, 12):
        print("The reference environment uses CPython 3.12.16.", flush=True)
    mismatched = []
    for pin in (ROOT/'requirements.txt').read_text(encoding='utf-8-sig').splitlines():
        if not pin.strip():
            continue
        name, expected = pin.strip().split('==')
        try:
            if version(name) != expected:
                mismatched.append(pin)
        except PackageNotFoundError:
            mismatched.append(pin)
    if mismatched:
        raise SystemExit("Install the pinned requirements in your virtual environment. Missing or different: "+", ".join(mismatched))
    if not shutil.which('pwsh'):
        raise SystemExit("The native resolver requires PowerShell 7 with Add-Type and C# 12 support (pwsh on PATH).")


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,help='Write regenerated results to a new folder')
    args=parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    check_package()
    check_runtime()
    folders=[]
    if args.out:
        out=args.out.resolve()
        if out.exists():
            raise SystemExit("Use a new directory for --out")
        out.mkdir(parents=True)
        folders=[str(out/'coverage'),str(out/'static')]
    env=os.environ.copy()
    for key in list(env):
        if key.upper().startswith(('AWS_','BOTO_','PYTHONPATH','PYTHONHOME','PYTHONOPTIMIZE')):
            del env[key]
    for path in ['check_counts.py','billing/verify.py','triage/verify.py','coverage/replay.py','static/replay.py']:
        cmd=[sys.executable,'-E','-s','-B','-X','utf8',str(ROOT/path)]
        if folders and path.endswith('/replay.py'):
            cmd.extend(['--out',folders.pop(0)])
        print("\nRunning",path,flush=True)
        subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    check_package()
    print("\nAll archived outcomes matched. No model was invoked.")


if __name__=='__main__':
    main()
