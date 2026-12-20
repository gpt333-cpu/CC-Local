CC Local now includes a standalone Python runner and an optional Claude Code skill.

1. Download **cc-local.zip** and **SHA256SUMS**. Verify the checksum, then extract the ZIP.
2. With Python 3.10 or newer, run `py -3 run.py demo` on Windows or `python3 run.py demo` on Linux.
3. Expect `500000500000` and a passing check. Use `doctor` to inspect a target before trying the Fortran or MPI examples.

The runner sends a single selected file to one target. Use only trusted programs and SSH hosts. Compiling or running a file can change the target system.

[Installation](https://github.com/gpt333-cpu/CC-Local/blob/v1.1.0/docs/installation.md) · [Demonstration](https://github.com/gpt333-cpu/CC-Local/blob/v1.1.0/docs/demo.md)
