from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "render_policy.py"


class RenderPolicyTests(unittest.TestCase):
    def run_tool(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT_PATH), *arguments],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_missing_policy_defaults_to_word_first_with_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_root = Path(temporary_directory) / "word-render"
            result = self.run_tool("get", "--work-root", str(work_root))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({"mode": "default", "fallbackPolicy": "auto"}, json.loads(result.stdout))

    def test_remembered_fallback_can_be_read_and_reset(self) -> None:
        """Only the UI-manual renderer policy survives between tasks on this device."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_root = Path(temporary_directory) / "word-render"
            saved = self.run_tool(
                "set",
                "--work-root",
                str(work_root),
                "--fallback-policy",
                "allow",
            )
            restored = self.run_tool("get", "--work-root", str(work_root))
            reset = self.run_tool("reset", "--work-root", str(work_root))
            after_reset = self.run_tool("get", "--work-root", str(work_root))

        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertEqual(
            {"mode": "remember", "fallbackPolicy": "allow"},
            json.loads(restored.stdout),
        )
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertEqual({"mode": "default", "fallbackPolicy": "auto"}, json.loads(after_reset.stdout))

    def test_invalid_policy_fails_closed_by_requesting_a_choice(self) -> None:
        """A corrupted local file must never enable an implicit renderer fallback."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_root = Path(temporary_directory) / "word-render"
            work_root.mkdir()
            (work_root / "ui-ops-manual-render-policy.json").write_text(
                '{"fallbackPolicy":"anything"}',
                encoding="utf-8",
            )
            result = self.run_tool("get", "--work-root", str(work_root))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({"mode": "ask"}, json.loads(result.stdout))


    def test_render_defaults_to_audited_manual_and_passes_deny_to_all_stages(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            adapter = root / "adapter.py"
            adapter.write_text("import json,sys; print(json.dumps(sys.argv[1:]))", encoding="utf-8")
            source = root / "doc.docx"
            source.touch()
            settings = root / "settings.json"
            settings.write_text(json.dumps(dict(fonts="CJK",layout="A4",rendererVersion="test")))
            base = ["render", "--settings", str(settings), "--work-root", d, "--word-render", str(adapter), "--session-dir", d,
                    "--docx", str(source), "--output-dir", str(root / "out")]
            self.assertNotEqual(0, self.run_tool(*base).returncode)
            audit = root / "audit.json"
            package = {"status": "pass", "media": ["one.png"]}
            audit.write_text(json.dumps({"package": package}))
            final = base + ["--structure-report", str(audit)]
            self.assertNotEqual(0, self.run_tool(*final).returncode)
            audit.write_text(json.dumps({"package": package, "image_evidence": {"status": "pass"},
                                         "schema_version": 1, "mechanical_status": "pass",
                                         "docx": {"sha256": hashlib.sha256(source.read_bytes()).hexdigest()}}))
            original = json.loads(self.run_tool(*final).stdout)
            # Stub only prints args. Missing export evidence must block success.
            self.assertNotEqual(self.run_tool(*final).returncode, 0)
            self.assertIn("--structure-report", original)
            self.assertEqual("auto", original[original.index("--fallback-policy") + 1])
            self.run_tool("set", "--work-root", d, "--fallback-policy", "deny")
            self.assertNotEqual(0, self.run_tool(*base, "--stage", "sample").returncode)
            for args in (final, final + ["--stage", "sample"], base + ["--stage", "glyph"]):
                received = json.loads(self.run_tool(*args).stdout)
                self.assertEqual("deny", received[received.index("--fallback-policy") + 1])
                self.assertEqual(d, received[received.index("--session-dir") + 1])


if __name__ == "__main__":
    unittest.main()
