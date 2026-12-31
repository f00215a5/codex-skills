"""Bootstrap path isolation and offline behavior."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "bootstrap.py"
sys.path.insert(0, str(SCRIPT.parent))
import bootstrap


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="手冊 環境 ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def test_defaults_are_platform_specific(self):
        with patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": str(self.work)}, clear=True):
            self.assertEqual(bootstrap.default_venv(), self.work / "venv")
        with patch.dict(os.environ, {"CLAUDECODE": "1", "CLAUDE_CONFIG_DIR": str(self.work)}, clear=True):
            self.assertEqual(bootstrap.default_venv(), self.work / "venvs/ui-ops-manual-lite")
        with patch.dict(os.environ, {"CODEX_HOME": str(self.work)}, clear=True):
            self.assertEqual(bootstrap.default_venv(), self.work / "venvs/ui-ops-manual-lite")

    def test_cloud_probe_does_not_install_or_create_files(self):
        result = subprocess.run([sys.executable, "-B", SCRIPT, "--use-current"],
                                cwd=self.work, capture_output=True, encoding="utf8",
                                env=dict(os.environ, CLAUDE_PLUGIN_DATA=str(self.work)))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("VENV_PYTHON=" + sys.executable, result.stdout)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_ready_venv_skips_pip_and_explicit_path_wins(self):
        target = self.work / "指定環境"
        python = target / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        python.parent.mkdir(parents=True)
        python.touch()
        (target / "pyvenv.cfg").touch()
        with patch.dict(os.environ, {"CLAUDE_PLUGIN_DATA": str(self.work)}), \
             patch.object(sys, "argv", ["bootstrap.py", "--venv", str(target)]), \
             patch.object(bootstrap, "probe", return_value=True) as probe, \
             patch.object(bootstrap, "run") as run:
            self.assertEqual(bootstrap.main(), 0)
            probe.assert_called_once_with(python)
            run.assert_not_called()

    def test_failed_cloud_probe_never_installs(self):
        with patch.object(sys, "argv", ["bootstrap.py", "--use-current"]), \
             patch.object(bootstrap, "probe", return_value=False), \
             patch.object(bootstrap, "run") as run:
            self.assertNotEqual(bootstrap.main(), 0)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
