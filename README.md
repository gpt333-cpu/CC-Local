# CC Local

[![Build and test](https://github.com/gpt333-cpu/CC-Local/actions/workflows/release.yml/badge.svg)](https://github.com/gpt333-cpu/CC-Local/actions/workflows/release.yml)
[![License](https://img.shields.io/badge/license-MIT-2563eb)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-166534)](docs/installation.md)

Run a single Python, C, C++ or Fortran program on your computer, in a Windows
Subsystem for Linux (WSL) distribution, or on a Linux host you already use
over SSH. Compare a numerical result across environments before you move
a larger experiment to a cluster.

**[Install](docs/installation.md) · [Run the experiment](docs/demo.md) · [Inspect the worker](plugins/cc-local/cc_local/worker.py) · [Download a release](https://github.com/gpt333-cpu/CC-Local/releases)**

## Try it in a minute

Clone the repository and run a reference calculation. Python 3.10 or newer
is the only requirement for this example. The runner uses the standard
library and works without a platform account or a hosted service.

```sh
git clone https://github.com/gpt333-cpu/CC-Local.git
cd CC-Local
python3 plugins/cc-local/run.py demo
```

In Windows PowerShell, use `py -3 plugins/cc-local/run.py demo`. A successful
run prints the target, the sum and the check.

```text
local / Windows / Python 3.13.0
500000500000
PASS  sum(1..1000000)
```

Install the shorter `cc-local` command with `python3 -m pip install .` in a
virtual environment. On Windows, use `python -m pip install .` in the activated
environment. The [installation guide](docs/installation.md) also covers the ZIP
and the optional Claude Code plugin.

## One calculation, three implementations

Suppose a Fortran solver gives the right answer on one process, but a
different answer on three. Start with a small reduction where you know the
exact answer. The bundled demo sums 1 through 1,000,000 in 64-bit integers.
A three-rank run also exercises an uneven partition.

| Goal | Command | Requirement on the selected target |
| --- | --- | --- |
| Inspect the WSL toolchain | `cc-local doctor --wsl Ubuntu-24.04` | Python 3.10+ |
| Establish the local reference | `cc-local demo` | Python 3.10+ |
| Compile serial Fortran in WSL | `cc-local demo --fortran --wsl Ubuntu-24.04` | GNU Fortran |
| Check three MPI ranks in WSL | `cc-local demo --mpi 3 --wsl Ubuntu-24.04` | MPI with Fortran bindings |
| Run your own file over SSH | `cc-local run solver.f90 --ssh lab --mpi 2 --json` | Trusted SSH alias, Python and MPI |

Read the [Python reference](plugins/cc-local/cc_local/examples/sum.py),
[serial Fortran](plugins/cc-local/cc_local/examples/sum.f90) and
[MPI reduction](plugins/cc-local/cc_local/examples/sum_mpi.f90) side by side.
The [demo](docs/demo.md) includes observed output and a failure you can reproduce.

## How it works

```mermaid
flowchart TB
    A["Terminal"] --> C["CC Local · Python client"]
    B["Claude Code · optional skill"] --> C
    C -->|"Local process"| L["Windows or Linux"]
    C -->|"wsl.exe"| W["Selected WSL distribution"]
    C -->|"OpenSSH"| S["Trusted Linux host"]
    L --> R
    W --> R
    S --> R
    R["One worker on the chosen target<br/>Temporary directory · single source"] --> P["Python interpreter"]
    R --> F["C / C++ / Fortran compiler"]
    F --> E["Executable · one process or MPI"]
    P --> J["Output · diagnostics · exit status"]
    E --> J
    classDef client fill:#173452,color:#fff,stroke:#173452
    classDef target fill:#edf5ff,color:#163251,stroke:#83acd4
    classDef result fill:#dcf8ee,color:#123e35,stroke:#58ac96
    class C,R client
    class L,W,S target
    class J result
```

The [client](plugins/cc-local/cc_local/client.py) sends the worker, job options
and one selected source file over standard input. The worker selects tools
on the target and returns a JSON result. A failed connection stops that job.
CC Local never retries it on another machine.

- **Local and WSL.** The runner uses the current OS account or the chosen
  distribution's default account. WSL does not require an SSH server.
- **SSH.** Your OpenSSH client handles authentication and verifies the host
  key. No daemon or CC Local installation is required on the target. SSH
  sends the selected source to that machine. Check your data policy first.
- **MPI.** One target, 1–8 ranks. Use a permitted compute host within your
  allocation. CC Local does not submit scheduler jobs or reserve resources.
- **Scope.** Each run accepts one source file up to 1 MiB. Sibling files,
  input datasets and build trees stay behind. The program receives no
  interactive input. Output files are not copied back.

## Safety and limits

**Only run source you trust.** A temporary directory keeps builds separate
but provides no security sandbox. Compilers and programs run with the target
account's privileges and can access files, environment variables and the
network available to that account. The tool sends no telemetry. Your SSH
configuration, the program and an optional AI client have their own behavior.

The default build and execution budget is 30 seconds. Set `--timeout` to
1–600 seconds. Each stage retains the first 64 KiB of stdout and stderr
separately. Use `--json` to inspect `code`, `timed_out` and `truncated`.
If the connection breaks, check the target before resubmitting.

## What is included

This repository contains the runnable CLI, the target worker, the
`/cc-local:workspace` skill, examples, tests and release tooling. Hosted
account management, device pairing and commercial relay services are outside
this repository. The examples work independently of them.

[Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
