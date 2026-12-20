# Install CC Local

[Overview](../README.md) · [Walkthrough](demo.md)

Use Python 3.10 or newer on the machine running CC Local and on any WSL or SSH
target. Install compilers only where you plan to build. Running the Python
example requires neither a compiler nor an AI subscription.

## 1. Choose one installation method

### Windows PowerShell

Clone the repository, install in a dedicated environment, and run the check.
These commands call the environment directly, so PowerShell activation is
optional.

```powershell
git clone https://github.com/gpt333-cpu/CC-Local.git
cd CC-Local
py -3 --version
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\cc-local.exe demo
```

Use `.\.venv\Scripts\cc-local.exe` in place of `cc-local` below, or activate
that environment first. For native C and C++ with MSVC, open a Visual Studio
Developer PowerShell where `cl` is on PATH. For GNU Fortran, use a target with
`gfortran` installed.

### Linux or a shell inside WSL

```sh
git clone https://github.com/gpt333-cpu/CC-Local.git
cd CC-Local
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cc-local doctor
cc-local demo
```

Installing from source may fetch the build tool setuptools. To run offline
from a checkout, use `python3 plugins/cc-local/run.py` in place of `cc-local`.

### Standalone ZIP

Download **cc-local.zip** and **SHA256SUMS** from the same
[release](https://github.com/gpt333-cpu/CC-Local/releases) at version 1.1.0 or
later. Older releases contain a skill only.

```powershell
$expected = ((Get-Content .\SHA256SUMS -Raw) -split '\s+')[0]
if ((Get-FileHash .\cc-local.zip -Algorithm SHA256).Hash -ne $expected) {
    throw 'Checksum mismatch'
}
Expand-Archive .\cc-local.zip -DestinationPath .\cc-local
py -3 .\cc-local\run.py demo
```

```sh
sha256sum -c SHA256SUMS && unzip cc-local.zip -d cc-local
python3 cc-local/run.py demo
```

A checksum can detect a damaged download. Get both files from a release you
trust. To uninstall this version, remove the extracted directory.

## 2. Choose the target

### Native

```sh
cc-local doctor
cc-local run "examples with spaces/solver.f90" --timeout 60
```

Replace the sample path with one of your own. Supported extensions are
`.py`, `.c`, `.cc`, `.cpp`, `.cxx`, `.f90` and `.f95`.

### From Windows to WSL

List existing distributions on your computer. Replace Ubuntu-24.04 with
a name from the list. CC Local does not install or create a distribution.

```powershell
wsl.exe --list --verbose
cc-local doctor --wsl Ubuntu-24.04
cc-local demo --wsl Ubuntu-24.04
```

For the Fortran examples, install the following inside an Ubuntu distribution
you administer. On a managed machine, use the toolchain provided by the site.

```sh
sudo apt-get update
sudo apt-get install gfortran openmpi-bin libopenmpi-dev
```

From PowerShell, rerun the checks as the normal WSL user.

```powershell
cc-local demo --wsl Ubuntu-24.04 --fortran
cc-local demo --wsl Ubuntu-24.04 --mpi 2
```

### From Windows or Linux to an SSH host

Use an existing Linux host alias from your OpenSSH config. This example
uses `lab`. Confirm the host fingerprint with your administrator before
trusting it. Set up authentication separately. Do not put passwords or
private keys in this repository.

```sh
ssh lab python3 --version
cc-local doctor --ssh lab
cc-local demo --ssh lab
cc-local run "solver.f90" --ssh lab --mpi 2 --json
```

The SSH client uses batch mode and strict host key checking. CC Local disables
agent forwarding, X11 forwarding and port forwarding for this command. Use
a trusted SSH config. A remote shell that writes a banner to standard output
can disrupt the JSON reply. Ensure the noninteractive shell can locate
`python3` and the intended compiler or MPI module.

## 3. Optional Claude Code skill

In Claude Code, add the public marketplace, install the plugin and reload.

```text
/plugin marketplace add gpt333-cpu/CC-Local
/plugin install cc-local@cc-local-marketplace
/reload-plugins
```

Invoke the skill explicitly. For example, enter the following prompt.

```text
/cc-local:workspace Check the toolchain in Ubuntu-24.04 on WSL.
Run the bundled MPI demo with two ranks and report the verified sum.
```

Review tool requests in your client. The skill uses the same local runner.
It does not register an external service. Your AI client may send prompts,
commands and results to its provider. Use the standalone CLI for a workflow
without an AI client.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| A compiler is missing | Run `doctor` with the same target flag. Check PATH there. |
| Host key verification failed | Stop and verify the fingerprint with the administrator. |
| Permission denied in batch mode | Check your normal OpenSSH key or agent and host alias. |
| MPI cannot start enough ranks | Reduce the rank count or obtain an appropriate allocation. |
| A local header or dataset is missing | The runner transfers one file. Use a self-contained example. |
| Exit 124 | Inspect `stages[].timed_out` to distinguish the budget from the program's own status. |
| Unexpected worker reply | Check the target Python version and shell startup messages. |
