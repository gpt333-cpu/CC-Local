# Contributing

Start with a small program that demonstrates the behavior. For a bug report,
include your operating system, Python version, compiler and MPI implementation,
plus the smallest command that reproduces it. Replace hostnames, account names,
absolute paths and confidential inputs with test values.

The source is in [plugins/cc-local/cc_local](plugins/cc-local/cc_local).
The client prepares one request. The worker runs on the selected target
without an installed copy of this package. Keep the worker self-contained.

## Local checks

From the repository root with Python 3.10 or newer, run the following.

```sh
python3 -B -m unittest discover -s tests -v
python3 plugins/cc-local/run.py demo
python3 -I tools/package.py
```

If you change a compiler adapter, include a build error case and a successful
calculation. If you change a transport, check paths containing spaces and a
target that cannot connect. Do not add a local fallback after a remote failure.
On a host that permits MPI jobs, verify both the serial and MPI demos.

Only reviewed files in the packager's allowlist ship in the plugin archive.
Keep the two license copies identical. Keep versions consistent across
the manifest, the Python package and `pyproject.toml`. Do not include
private infrastructure, environment files or machine-specific settings.

Contributions to this repository are offered under its [MIT license](LICENSE).
