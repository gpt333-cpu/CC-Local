# A reduction you can check by hand

[Overview](../README.md) · [Installation](installation.md)

A small integer sum makes three things visible at once. Each environment
must find its own tools, every input must be counted exactly once, and the
final answer must fit the selected integer type.

Run the commands with the installed CLI. From the standalone ZIP, use
`py -3 run.py` on Windows or `python3 run.py` on Linux in place of `cc-local`.

## 1. Establish a reference

```powershell
cc-local demo
```

```text
local / Windows / Python 3.13.0
500000500000
PASS  sum(1..1000000)
```

The [reference](../plugins/cc-local/cc_local/examples/sum.py) uses Python's
integer arithmetic. The independent check is (1,000,000 × 1,000,001 ÷ 2).
A signed 32-bit accumulator would overflow. In
[serial Fortran](../plugins/cc-local/cc_local/examples/sum.f90), the loop
index and accumulator are both 64-bit.

## 2. Check the build environment

Run these from Windows with the WSL distribution you intend to use.

```powershell
cc-local doctor --wsl Ubuntu-24.04
cc-local demo --fortran --wsl Ubuntu-24.04
```

The tested distribution used GNU Fortran 13.3 and Open MPI 4.1.6.
The serial calculation produced the following output.

```text
wsl / Linux / Python 3.12.3
500000500000
PASS  sum(1..1000000)
```

## 3. Change the partition

```powershell
cc-local demo --mpi 2 --wsl Ubuntu-24.04
cc-local demo --mpi 3 --wsl Ubuntu-24.04
```

```text
wsl / Linux / Python 3.12.3
500000500000
PASS  sum(1..1000000)  MPI ranks=2
wsl / Linux / Python 3.12.3
500000500000
PASS  sum(1..1000000)  MPI ranks=3
```

With three ranks, dividing the input into three equal blocks would leave
one number unassigned. The [MPI version](../plugins/cc-local/cc_local/examples/sum_mpi.f90)
instead gives rank `r` every third integer starting at `r + 1`.

| Rank | First three inputs | Last input | Count |
| ---: | --- | ---: | ---: |
| 0 | 1, 4, 7 | 1,000,000 | 333,334 |
| 1 | 2, 5, 8 | 999,998 | 333,333 |
| 2 | 3, 6, 9 | 999,999 | 333,333 |

`MPI_Reduce` adds the partial sums and rank zero prints once. The demo
checks the output as well as the process exit status. A mismatch returns
a nonzero status.

## 4. Inspect the result from a script

```powershell
$result = cc-local demo --wsl Ubuntu-24.04 --mpi 2 --json | ConvertFrom-Json
$result.stages | Select-Object stage, code, seconds, timed_out, truncated
if (-not $result.verified) { throw 'Unexpected result' }
```

Run your own source from the repository root using the same command shape.

```sh
cc-local run plugins/cc-local/cc_local/examples/sum_mpi.f90 --ssh lab --mpi 2 --json
```

Replace `lab` with a trusted alias that allows MPI jobs. For your own
source, `run` reports the exit status and output. You supply the correctness
check. For floating-point reductions, choose a tolerance appropriate to the
algorithm and record the rank count.

## 5. Reproduce a failure

Run this in a scratch directory from PowerShell.

```powershell
@'
import time
time.sleep(10)
'@ | Set-Content -Encoding ascii wait.py
cc-local run wait.py --timeout 1 --json
```

The run stage should have `code: 124` and `timed_out: true`. Compilation
errors instead stop at the build stage. Do not automatically resubmit a
job after losing its SSH connection. A remote program can have side effects
even when the caller received no result.

## Verification scope

The results above came from a Windows host with an Ubuntu 24.04 WSL
distribution. Native Windows checks using MSVC also compiled and ran C
and C++ programs with spaces in the source path. The SSH adapter was also exercised with a local OpenSSH
client and server over a private test channel, running the Python demo and
a C program on Linux. External cluster logins, scheduler integration and
multi-node MPI were outside this test. Repeating the experiment elsewhere
may show different tool names, Python versions and timings.
