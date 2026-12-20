"""Local, WSL and OpenSSH front ends for the same single-file job."""

import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import __version__, worker

ROOT = Path(__file__).resolve().parent
EXPECTED = "500000500000"


def integer(lo, hi):
    def check(raw):
        value = int(raw)
        if not lo <= value <= hi:
            raise argparse.ArgumentTypeError(f"expected {lo} to {hi}")
        return value
    return check


def parse(argv):
    cli = argparse.ArgumentParser(prog="cc-local", description=__doc__)
    cli.add_argument("--version", action="version", version=__version__)
    actions = cli.add_subparsers(dest="action", required=True)
    for name, help_text in [
        ("doctor", "check the target toolchain"),
        ("demo", "verify a known sum using a bundled example"),
        ("run", "build and run one trusted source file"),
    ]:
        cmd = actions.add_parser(name, help=help_text)
        target = cmd.add_mutually_exclusive_group()
        target.add_argument("--ssh", metavar="ALIAS", help="a trusted OpenSSH host alias")
        target.add_argument("--wsl", metavar="DISTRO", help="an existing WSL distribution")
        cmd.add_argument("--json", action="store_true", help="print one JSON object")
        cmd.add_argument("--timeout", type=integer(1, 600), default=30, metavar="SECONDS",
                         help="shared build and run budget, 1 to 600 seconds (default 30)")
        cmd.set_defaults(mpi=0, fortran=False)
        if name == "run":
            cmd.add_argument("file", type=Path, help="one .py, .c, .cc, .cpp, .cxx, .f90 or .f95 file")
        if name != "doctor":
            modes = cmd.add_mutually_exclusive_group()
            if name == "demo":
                modes.add_argument("--fortran", action="store_true", help="use serial Fortran")
            modes.add_argument("--mpi", type=integer(1, worker.MAX_RANKS), metavar="RANKS",
                               help="use MPI with 1 to 8 ranks (Fortran for the demo)")
    return cli.parse_args(argv)


def target_command(args):
    python = ["python3", "-I", "-B", "-"]
    if args.ssh:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,126}", args.ssh):
            raise ValueError("Use a host alias from your SSH config, without user or flags.")
        return "ssh", ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                       "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
                       "-o", "ClearAllForwardings=yes", "-o", "ConnectTimeout=10",
                       args.ssh, *python]
    if args.wsl:
        if os.name != "nt":
            raise ValueError("Run --wsl from Windows, or run locally inside WSL.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,126}", args.wsl):
            raise ValueError("Specify an existing WSL distribution by name.")
        return "wsl", ["wsl.exe", "--distribution", args.wsl, "--exec", *python]
    if args.ssh is not None or args.wsl is not None:
        raise ValueError("The selected target name is empty.")
    return "local", [sys.executable, "-I", "-B", "-"]


def make_job(args):
    if args.action == "doctor":
        return {"action": "doctor"}
    if args.action == "demo":
        filename = "sum_mpi.f90" if args.mpi else "sum.f90" if args.fortran else "sum.py"
        source = ROOT / "examples" / filename
    else:
        source = args.file
    suffix = source.suffix.lower()
    if suffix not in worker.LANGUAGES:
        raise ValueError("Unsupported file extension. See cc-local run --help.")
    if args.mpi and suffix == ".py":
        raise ValueError("MPI mode requires a C, C++ or Fortran source.")
    if source.is_symlink() or not source.is_file():
        raise ValueError("Select a regular source file, not a directory or symbolic link.")
    with source.open("rb") as stream:
        data = stream.read(worker.MAX_SOURCE + 1)
    if not 0 < len(data) <= worker.MAX_SOURCE:
        raise ValueError("Expected one nonempty file up to 1 MiB.")
    return dict(action="run", source=base64.b64encode(data).decode("ascii"),
                suffix=suffix, preprocess=source.suffix == ".F90",
                ranks=args.mpi, timeout=args.timeout)


def request(command, job, timeout):
    # Send the public worker and a JSON value over stdin. No file paths, shell
    # snippets or source text are interpolated into the remote command line.
    program = (ROOT / "worker.py").read_bytes()
    config = repr(json.dumps(job, ensure_ascii=True)).encode("ascii")
    body = program + b"\nrespond(json.loads(" + config + b"))\n"
    try:
        proc = subprocess.run(command, input=body, capture_output=True, timeout=timeout + 15)
    except subprocess.TimeoutExpired:
        raise ValueError("Transport timed out. Check the target before retrying.") from None
    if proc.returncode:
        message = proc.stderr[:2048].decode("utf-8", "replace").strip()
        raise ValueError(f"Target command exited {proc.returncode}. {message}")
    try:
        result = json.loads(proc.stdout)
        if not (isinstance(result, dict) and isinstance(result.get("code"), int)
                and isinstance(result.get("stages"), list)):
            raise ValueError()
    except ValueError:
        raise ValueError("Unexpected worker reply. Check Python and shell startup output.") from None
    return result


def run(args):
    target, command = target_command(args)
    result = request(command, make_job(args), args.timeout)
    result.update(target=target, action=args.action, ranks=args.mpi)
    if args.action == "demo" and result["code"] == 0:
        value = result["stages"][-1]
        result["verified"] = not value["truncated"] and value["stdout"].strip() == EXPECTED
        if not result["verified"]:
            result.update(code=1, error=f"Expected {EXPECTED}. Check the target output.")
    return result


def safe(text):
    text = text.replace("\r\n", "\n")
    return "".join(c if c.isprintable() or c in "\n\t" else ascii(c)[1:-1] for c in text)


def display(result):
    if "system" in result:
        print(f"{result['target']} / {result['system']} / Python {result['tools']['python']}", flush=True)
    if result.get("action") == "doctor" and "tools" in result:
        for key, value in result["tools"].items():
            if key != "python":
                print(f"{key:12} {value or 'missing'}")
    for stage in result["stages"]:
        for field, stream in (("stdout", sys.stdout), ("stderr", sys.stderr)):
            text = safe(stage[field])
            if text:
                print(text, end="" if text.endswith("\n") else "\n", file=stream)
        if stage["truncated"]:
            print("Output truncated.", file=sys.stderr)
        if stage["timed_out"]:
            print(f"Timeout during {stage['stage']}.", file=sys.stderr)
        elif stage["code"]:
            print(f"{stage['stage']} exited {stage['code']}.", file=sys.stderr)
    if result.get("verified"):
        print("PASS  sum(1..1000000)" + (f"  MPI ranks={result['ranks']}" if result["ranks"] else ""))
    if result.get("error"):
        print(safe(result["error"]), file=sys.stderr)


def main(argv=None):
    args = parse(argv)
    try:
        result = run(args)
    except (ValueError, OSError) as exc:
        result = dict(action=args.action, code=2, error=str(exc), stages=[])
    if args.json:
        print(json.dumps(result, ensure_ascii=True))
    else:
        display(result)
    code = result["code"]
    return code if 0 <= code <= 255 else 1
