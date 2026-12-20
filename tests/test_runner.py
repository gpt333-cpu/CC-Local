"""Exercise the real runner using trusted fixtures and disposable directories."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

PLUGIN = Path(__file__).resolve().parents[1] / "plugins" / "cc-local"
sys.path.insert(0, str(PLUGIN))
from cc_local import client, worker  # noqa: E402


def invoke(*argv, code=0):
    result = subprocess.run([sys.executable, "-B", str(PLUGIN / "run.py"), *argv, "--json"],
                            capture_output=True, timeout=50)
    if result.returncode != code:
        raise AssertionError((result.returncode, result.stdout[:500], result.stderr[:500]))
    return json.loads(result.stdout)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="CC Local tests ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.py = self.root / "with spaces & punctuation.py"

    def test_local_and_reference(self):
        doctor = invoke("doctor")
        self.assertEqual(doctor["target"], "local")
        self.assertIn("python", doctor["tools"])
        demo = invoke("demo")
        self.assertTrue(demo["verified"])
        self.assertEqual(demo["stages"][0]["stdout"].strip(), str(1000000 * 1000001 // 2))

    def test_only_file_and_clean_working_directory(self):
        (self.root / "private.txt").write_text("not an input")
        self.py.write_text("from pathlib import Path\nprint(sorted(p.name for p in Path.cwd().iterdir()))\n"
                           "Path('run.out').write_text('ok')\n")
        report = invoke("run", self.py)
        self.assertEqual(report["stages"][0]["stdout"].strip(), "['main.py']")
        self.assertFalse((self.root / "run.out").exists())

    def test_error_code_and_diagnostics(self):
        self.py.write_text("import sys\nprint('data')\nprint('warning', file=sys.stderr)\nsys.exit(7)")
        result = invoke("run", self.py, code=7)
        run = result["stages"][0]
        self.assertEqual(run["code"], 7)
        self.assertEqual(run["stdout"].strip(), "data")
        self.assertEqual(run["stderr"].strip(), "warning")

    def test_timeout(self):
        self.py.write_text("import time\ntime.sleep(15)")
        result = invoke("run", self.py, "--timeout", "1", code=124)
        self.assertTrue(result["stages"][0]["timed_out"])

    def test_bounded_output(self):
        self.py.write_text("import sys\nprint('x'*250000)\nprint('y'*250000,file=sys.stderr)")
        run = invoke("run", self.py)["stages"][0]
        self.assertTrue(run["truncated"])
        for field in ("stdout", "stderr"):
            self.assertEqual(len(run[field]), worker.MAX_OUTPUT)

    def test_no_terminal_control_sequences(self):
        plain = client.safe("normal\x1b[2J\n")
        self.assertNotIn("\x1b", plain)
        self.assertIn("normal", plain)

    def test_inputs_rejected_before_transport(self):
        for suffix, data in [(".txt", b"input"), (".py", b""), (".c", b"x" * (worker.MAX_SOURCE + 1))]:
            f = self.root / ("bad" + suffix)
            f.write_bytes(data)
            with patch.object(client, "request") as transport, self.assertRaises(ValueError):
                client.run(client.parse(["run", str(f), "--ssh", "lab"]))
            transport.assert_not_called()
        self.py.write_text("print(1)")
        self.assertIn("MPI", invoke("run", self.py, "--mpi", "2", code=2)["error"])

    @unittest.skipIf(os.name == "nt", "symbolic links may need Windows developer mode")
    def test_symlink(self):
        self.py.symlink_to(PLUGIN / "run.py")
        self.assertIn("symbolic link", invoke("run", self.py, code=2)["error"])

    @unittest.skipUnless(worker.toolchain()["c"], "C compiler unavailable")
    def test_compile_success_and_failure(self):
        src = self.root / "sum.c"
        src.write_text('#include <stdio.h>\nint main(void){ puts("42"); return 0; }\n')
        stages = invoke("run", src)["stages"]
        self.assertEqual([s["stage"] for s in stages], ["build", "run"])
        self.assertEqual(stages[1]["stdout"].strip(), "42")
        src.write_text("#error expected failure\n")
        report = client.run(client.parse(["run", str(src)]))
        self.assertNotEqual(report["code"], 0)
        self.assertEqual([s["stage"] for s in report["stages"]], ["build"])

    def test_wrong_sum_fails_even_with_zero_exit(self):
        wrong = dict(code=0, stages=[dict(stdout="42", truncated=False)])
        with patch.object(client, "request", return_value=wrong):
            result = client.run(client.parse(["demo"]))
        self.assertFalse(result["verified"])
        self.assertEqual(result["code"], 1)

    def test_missing_wrapper_fails(self):
        with self.assertRaisesRegex(ValueError, "mpifort"):
            worker.commands("main.f90", 2, {"mpi_fortran": None}, self.root)

    def test_mpi_command(self):
        commands = worker.commands("main.f90", 3, {"mpi_fortran": "mpifort", "launcher": "mpiexec"}, self.root)
        self.assertEqual(commands[0][1][:2], ["mpifort", "main.f90"])
        self.assertEqual(commands[1][1][:3], ["mpiexec", "-n", "3"])

        self.assertEqual(Path(commands[1][1][-1]).parent, self.root.resolve())

    def test_run_only_from_build_directory(self):
        plan = worker.commands("main.c", 0, {"c": "cl"}, self.root)
        self.assertEqual(Path(plan[1][1][0]).parent, self.root.resolve())
        self.assertTrue(Path(plan[1][1][0]).is_absolute())

    def test_limit_and_conflict(self):
        for args in [["--mpi", "0"], ["--mpi", "9"], ["--timeout", "601"],
                     ["--wsl", "Ubuntu", "--ssh", "lab"], ["--mpi", "2", "--fortran"]]:
            with patch.object(sys, "stderr"), self.assertRaises(SystemExit):
                client.parse(["demo", *args])

    def test_ssh_target(self):
        for alias in ("-oX", "lab other", "bad/alias", "a;id", "", "user@host"):
            with self.assertRaises(ValueError):
                client.target_command(client.parse(["doctor", "--ssh=" + alias]))
        name, cmd = client.target_command(client.parse(["doctor", "--ssh", "lab-1"]))
        self.assertEqual(name, "ssh")
        self.assertEqual(cmd[-5:], ["lab-1", "python3", "-I", "-B", "-"])
        for option in ("StrictHostKeyChecking=yes", "ForwardAgent=no", "BatchMode=yes"):
            self.assertIn(option, cmd)

    def test_failed_remote_never_retries_locally(self):
        proc = subprocess.CompletedProcess([], 255, b"", b"unknown host")
        with patch.object(client.subprocess, "run", return_value=proc) as call:
            with self.assertRaisesRegex(ValueError, "unknown host"):
                client.run(client.parse(["demo", "--ssh", "lab-1"]))
        self.assertEqual(call.call_count, 1)
        self.assertEqual(call.call_args.args[0][0], "ssh")

    def test_wsl_selection(self):
        with patch.object(client.os, "name", "nt"):
            name, cmd = client.target_command(client.parse(["doctor", "--wsl", "Ubuntu-24.04"]))
        self.assertEqual(name, "wsl")
        self.assertEqual(cmd[:4], ["wsl.exe", "--distribution", "Ubuntu-24.04", "--exec"])

    def test_transfer_omits_local_path(self):
        self.py.write_text("print(42)")
        proc = subprocess.CompletedProcess([], 0, b'{"code":0,"stages":[]}', b"")
        with patch.object(client.subprocess, "run", return_value=proc) as call:
            client.run(client.parse(["run", str(self.py), "--ssh", "lab"]))
        self.assertNotIn(self.py.name.encode(), call.call_args.kwargs["input"])
        self.assertNotIn(str(self.py), call.call_args.args[0])

    def test_invalid_response(self):
        proc = subprocess.CompletedProcess([], 0, b"unexpected login banner", b"")
        with patch.object(client.subprocess, "run", return_value=proc):
            with self.assertRaisesRegex(ValueError, "Unexpected worker reply"):
                client.run(client.parse(["doctor", "--ssh", "lab"]))


if __name__ == "__main__":
    unittest.main()
