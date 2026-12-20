"""Target-side single-file builder. Keep this file portable and stdlib-only."""

import base64
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

MAX_SOURCE = 1024 * 1024
MAX_OUTPUT = 64 * 1024
LANGUAGES = {".py": "python", ".c": "c", ".cpp": "cpp", ".cc": "cpp",
             ".cxx": "cpp", ".f90": "fortran", ".f95": "fortran"}
COMPILERS = {"c": ("cc", "gcc", "clang"), "cpp": ("c++", "g++", "clang++"),
             "fortran": ("gfortran",)}
WRAPPERS = {"c": ("mpicc",), "cpp": ("mpicxx", "mpic++"), "fortran": ("mpifort",)}
MAX_RANKS = 8


def available(names):
    return next((name for name in names if shutil.which(name)), None)


def toolchain():
    tools = {"python": platform.python_version()}
    for lang, names in COMPILERS.items():
        if os.name == "nt" and lang in ("c", "cpp"):
            names = ("cl",) + names
        tools[lang] = available(names)
        tools["mpi_" + lang] = available(WRAPPERS[lang])
    tools["launcher"] = available(("mpiexec", "mpirun"))
    return tools


def commands(filename, ranks, tools, directory):
    """Use only fixed filenames and compiler options inside the temporary project."""
    lang = LANGUAGES[Path(filename).suffix.lower()]
    if lang == "python":
        if ranks:
            raise ValueError("MPI mode requires a C, C++ or Fortran source.")
        return [("run", [sys.executable, "-I", "-B", filename])]
    compiler = tools[("mpi_" if ranks else "") + lang]
    if not compiler:
        names = WRAPPERS[lang] if ranks else COMPILERS[lang]
        raise ValueError("Missing compiler on target. Install " + " or ".join(names) + ".")
    exe = "job.exe" if os.name == "nt" else "job"
    if compiler == "cl":
        options = ["/EHsc"] if lang == "cpp" else []
        build = ["cl", "/nologo", *options, filename, f"/Fe:{exe}"]
    else:
        build = [compiler, filename, "-o", exe]
    # Windows resolves a bare executable relative to the parent process, even
    # when Popen has a different cwd. Run only the file we just built.
    run = [str(Path(directory).resolve() / exe)]
    if ranks:
        if not tools["launcher"]:
            raise ValueError("Missing mpiexec or mpirun on target.")
        run = [tools["launcher"], "-n", str(ranks), *run]
    return [("build", build), ("run", run)]


def stop_job(proc):
    if os.name == "nt":
        try:
            subprocess.run(["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=3)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def execute(stage, command, directory, deadline):
    """Drain both streams concurrently, keeping just the first 64 KiB of each."""
    start = time.monotonic()
    if deadline <= start:
        return dict(stage=stage, code=124, stdout="", stderr="Time budget exhausted.",
                    truncated=False, seconds=0, timed_out=True)
    proc = subprocess.Popen(command, cwd=directory, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=os.name != "nt")
    output = [bytearray(), bytearray()]

    def drain(stream, dest):
        with stream:
            for chunk in iter(lambda: stream.read(16384), b""):
                space = MAX_OUTPUT + 1 - len(dest)
                if space:
                    dest.extend(chunk[:space])

    readers = [threading.Thread(target=drain, args=pair, daemon=True)
               for pair in zip((proc.stdout, proc.stderr), output)]
    for reader in readers:
        reader.start()
    timeout = False
    try:
        proc.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timeout = True
        stop_job(proc)
    except BaseException:
        stop_job(proc)
        raise
    for reader in readers:
        reader.join(timeout=1)
    stdout, stderr = (bytes(b[:MAX_OUTPUT]).decode("utf-8", "replace") for b in output)
    return dict(stage=stage, code=124 if timeout else proc.returncode,
                stdout=stdout, stderr=stderr, timed_out=timeout,
                truncated=any(len(b) > MAX_OUTPUT for b in output) or
                          any(r.is_alive() for r in readers),
                seconds=round(time.monotonic() - start, 3))


def handle(job):
    tools = toolchain()
    result = dict(system=platform.system(), tools=tools, stages=[], code=0)
    if job["action"] == "doctor":
        return result
    suffix = job["suffix"]
    ranks, timeout = job["ranks"], job["timeout"]
    if suffix not in LANGUAGES or not 0 <= ranks <= MAX_RANKS or not 1 <= timeout <= 600:
        raise ValueError("Invalid job parameters.")
    source = base64.b64decode(job["source"], validate=True)
    if not 0 < len(source) <= MAX_SOURCE:
        raise ValueError("Expected one nonempty file up to 1 MiB.")
    # Uppercase .F90 enables preprocessing in GNU Fortran.
    filename = "main" + (".F90" if job.get("preprocess") and suffix == ".f90" else suffix)
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryDirectory(prefix="cc-local-") as work:
        plan = commands(filename, ranks, tools, work)
        (Path(work) / filename).write_bytes(source)
        for stage, cmd in plan:
            report = execute(stage, cmd, work, deadline)
            result["stages"].append(report)
            result["code"] = report["code"]
            if report["code"]:
                break
    return result


def respond(job):
    try:
        report = handle(job)
    except (OSError, ValueError) as exc:
        report = dict(code=2, error=str(exc), stages=[])
    print(json.dumps(report, ensure_ascii=True))
