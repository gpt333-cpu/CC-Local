from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import package  # noqa: E402


class PackagingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.plugin = self.root / "plugins" / "cc-local"
        for path in ["LICENSE", "pyproject.toml", ".claude-plugin/marketplace.json"]:
            (self.root / path).parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(ROOT / path, self.root / path)
        shutil.copytree(ROOT / "plugins/cc-local", self.plugin)
        context = patch.multiple(package, ROOT=self.root, PLUGIN=self.plugin)
        context.start()
        self.addCleanup(context.stop)

    def test_unknown_file_and_tag_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "tag"):
            package.package("v0.0.0")
        (self.plugin / "unreviewed.txt").write_text("do not distribute")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            package.package()

    def test_reproducible_and_runnable(self):
        package.package()
        archive = self.root / "dist/cc-local.zip"
        reference = archive.read_bytes()
        package.package()
        self.assertEqual(archive.read_bytes(), reference)
        self.assertEqual((archive.parent / "SHA256SUMS").read_text().split()[0],
                         sha256(reference).hexdigest())
        target = self.root / "fresh install"
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.namelist(), list(package.FILES))
            z.extractall(target)
        out = subprocess.check_output([sys.executable, "-B", "run.py", "demo"], cwd=target)
        self.assertIn(b"500000500000", out)
        self.assertIn(b"PASS", out)
