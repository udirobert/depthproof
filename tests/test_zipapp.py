from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import PROJECT_ROOT, las_text


class ZipappArtifactTests(unittest.TestCase):
    def test_built_zipapp_runs_cli_and_validates_external_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "depthproof.pyz"
            build = subprocess.run(
                [
                    sys.executable,
                    str(PROJECT_ROOT / "scripts/build_zipapp.py"),
                    "--output",
                    str(artifact),
                ],
                cwd=PROJECT_ROOT,
                capture_output=True,
                check=False,
                timeout=20,
            )
            self.assertEqual(0, build.returncode, build.stderr.decode())
            version = subprocess.run(
                [sys.executable, str(artifact), "--version"],
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(0, version.returncode)
            self.assertIn(b"depthproof", version.stdout)

            sample = Path(tmp) / "sample.las"
            sample.write_bytes(las_text().encode("ascii"))
            validation = subprocess.run(
                [sys.executable, str(artifact), "validate", str(sample)],
                capture_output=True,
                check=False,
                timeout=10,
            )
            self.assertEqual(0, validation.returncode, validation.stderr.decode())
            self.assertIn(b"VALID", validation.stdout)
            self.assertNotIn(b"Traceback", validation.stderr)


if __name__ == "__main__":
    unittest.main()
