import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "render_docx.py"
WORD_ADAPTER_PATH = Path(__file__).parents[1] / "scripts" / "render_with_word.ps1"


def write_one_page_docx(output_path: Path) -> None:
    content_types = '''<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>'''
    relationships = '''<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>'''
    document_xml = '''<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:r><w:t>One-page Word renderer regression probe.</w:t></w:r></w:p>
    <w:sectPr><w:pgSz w:w="12240" w:h="15840"/></w:sectPr>
  </w:body>
</w:document>'''
    with ZipFile(output_path, "w", ZIP_DEFLATED) as document:
        document.writestr("[Content_Types].xml", content_types)
        document.writestr("_rels/.rels", relationships)
        document.writestr("word/document.xml", document_xml)


def load_renderer_module():
    spec = importlib.util.spec_from_file_location("word_render_docx", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class RendererSelectionTests(unittest.TestCase):
    def setUp(self):
        self.renderer = load_renderer_module()
        self.documents_renderer = Path("/opt/codex/documents/render_docx.py")

    def test_windows_routes_a_working_word_probe_to_word_com(self):
        """A regression where Windows ignores a successful Word probe must fail here."""
        plan = self.renderer.choose_renderer(
            platform_name="win32",
            word_capability=self.renderer.WordCapability(
                available=True,
                backend="word-com",
                version="16.0",
                converter_path="C:/tools/pdftoppm.exe",
            ),
            documents_renderer=self.documents_renderer,
        )

        self.assertEqual("word", plan.renderer)
        self.assertEqual("word-com", plan.backend)

    def test_windows_probe_forwards_an_explicit_persistent_work_directory(self):
        """A strict caller must be able to keep every Word probe under one approved root."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            work_dir = root / "word-render"
            script_dir = root / "scripts"
            script_dir.mkdir()
            (script_dir / "render_with_word.ps1").write_text("# adapter", encoding="utf-8")
            result = subprocess.CompletedProcess(
                [],
                0,
                json.dumps(
                    {
                        "WordPdfExport": True,
                        "WordPngRender": True,
                        "WordVersion": "16.0",
                        "PdfToPpmPath": "C:/tools/pdftoppm.exe",
                    }
                ),
                "",
            )
            with (
                patch.object(self.renderer, "find_executable", return_value="pwsh"),
                patch.object(self.renderer, "run_command", return_value=result) as run_command,
            ):
                capability = self.renderer.probe_windows_word(
                    script_dir,
                    work_dir=work_dir,
                )

        self.assertTrue(capability.available)
        command = run_command.call_args.args[0]
        self.assertEqual(str(work_dir), command[command.index("-WorkDir") + 1])

    def test_deny_fallback_never_invokes_libreoffice_after_word_failure(self):
        """UI manuals must be able to stop safely when Word loses file permissions."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source.docx"
            source.write_bytes(b"DOCX")
            output = root / "output"
            capability = self.renderer.WordCapability(
                available=True,
                backend="word-com",
                version="16.0",
                converter_path="C:/tools/pdftoppm.exe",
            )
            plan = self.renderer.RenderPlan("word", "word-com", None)
            with (
                patch.object(
                    self.renderer,
                    "run_windows_word",
                    side_effect=self.renderer.RenderError("access denied"),
                ),
                patch.object(self.renderer, "run_documents_fallback") as fallback,
            ):
                with self.assertRaisesRegex(self.renderer.RenderError, "WORD_RENDER_BLOCKED"):
                    self.renderer.render(
                        source,
                        output,
                        dpi=180,
                        emit_pdf=False,
                        platform_name="win32",
                        script_dir=Path("C:/word-render/scripts"),
                        documents_renderer=self.documents_renderer,
                        documents_python=sys.executable,
                        capability=capability,
                        plan=plan,
                        work_dir=root / "persistent-word-root",
                        fallback_policy="deny",
                    )

        fallback.assert_not_called()

    def test_macos_word_export_keeps_paths_out_of_applescript_source(self):
        """A path containing quotes must be passed as an argument, never script text."""
        source_path = Path('/tmp/quoted "source".docx')
        pdf_path = Path('/tmp/quoted "render".pdf')
        command = self.renderer.macos_word_export_command(source_path, pdf_path)

        self.assertEqual("osascript", command[0])
        self.assertEqual([str(source_path), str(pdf_path), source_path.name], command[3:])
        self.assertNotIn(str(source_path), command[2])
        self.assertIn("set pdfFile to item 2 of argv", command[2])
        self.assertNotIn("set pdfFile to POSIX file", command[2])
        self.assertIn("open sourceFile", command[2])
        self.assertIn("set sourceDocument to active document", command[2])
        self.assertIn("set sourceName to item 3 of argv", command[2])
        self.assertIn("set sourceDocument to document sourceName", command[2])
        self.assertNotIn("set display alerts", command[2])
        self.assertNotIn("set sourceDocument to open sourceFile", command[2])
        self.assertIn("file format format PDF", command[2])

    def test_macos_probe_uses_a_persistent_work_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            configured = Path(temporary_directory) / "word-render"
            with patch.dict(os.environ, {"WORD_RENDER_TEMP_DIR": str(configured)}):
                first = self.renderer.macos_word_work_dir()
                second = self.renderer.macos_word_work_dir()

        self.assertEqual(configured.resolve(), first)
        self.assertEqual(first, second)
        probe_pdf = first / f".word-render-probe-{os.getpid()}.pdf"
        self.assertEqual(probe_pdf, Path(self.renderer.macos_word_probe_command(probe_pdf)[-1]))

    def test_macos_probe_pdf_path_is_plain_text_for_word(self):
        command = self.renderer.macos_word_probe_command(Path('/tmp/quoted "probe".pdf'))

        self.assertIn("set pdfFile to item 1 of argv", command[2])
        self.assertNotIn("set pdfFile to POSIX file", command[2])

    def test_wait_for_nonempty_file_handles_delayed_visibility(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            pdf_path = Path(temporary_directory) / "delayed.pdf"

            def publish_pdf(_seconds):
                pdf_path.write_bytes(b"PDF")

            with (
                patch.object(self.renderer.time, "monotonic", side_effect=[0.0, 0.0]),
                patch.object(self.renderer.time, "sleep", side_effect=publish_pdf),
            ):
                available = self.renderer.wait_for_nonempty_file(
                    pdf_path,
                    timeout_seconds=1.0,
                    poll_seconds=0.1,
                )

        self.assertTrue(available)

    def test_wait_for_nonempty_file_stops_at_the_deadline(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            pdf_path = Path(temporary_directory) / "missing.pdf"
            with patch.object(
                self.renderer.time,
                "monotonic",
                side_effect=[0.0, 1.0],
            ):
                available = self.renderer.wait_for_nonempty_file(
                    pdf_path,
                    timeout_seconds=1.0,
                    poll_seconds=0.1,
                )

        self.assertFalse(available)

    def test_macos_capability_probe_reuses_and_cleans_the_persistent_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_dir = Path(temporary_directory) / "word-render"
            commands = []

            def fake_run(command):
                commands.append(command)
                return subprocess.CompletedProcess(command, 0, "16.111.2", "")

            def publish_delayed_pdf(path):
                path.write_bytes(b"PDF")
                return True

            with (
                patch.object(self.renderer, "macos_word_work_dir", return_value=work_dir),
                patch.object(
                    self.renderer,
                    "find_executable",
                    side_effect=lambda name, explicit_path=None: f"/usr/bin/{name}",
                ),
                patch.object(self.renderer, "run_command", side_effect=fake_run),
                patch.object(
                    self.renderer,
                    "wait_for_nonempty_file",
                    side_effect=publish_delayed_pdf,
                ),
            ):
                capability = self.renderer.probe_macos_word()

            probe_pdf = Path(commands[0][-1])
            self.assertTrue(capability.available)
            self.assertEqual(work_dir / f".word-render-probe-{os.getpid()}.pdf", probe_pdf)
            self.assertFalse(probe_pdf.exists())
            self.assertEqual([], list(probe_pdf.parent.iterdir()))

    def test_macos_capability_probe_reports_missing_pdf_after_successful_command(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            work_dir = Path(temporary_directory) / "word-render"
            result = subprocess.CompletedProcess([], 0, "16.111.2", "")
            with (
                patch.object(self.renderer, "macos_word_work_dir", return_value=work_dir),
                patch.object(
                    self.renderer,
                    "find_executable",
                    side_effect=lambda name, explicit_path=None: f"/usr/bin/{name}",
                ),
                patch.object(self.renderer, "run_command", return_value=result),
                patch.object(self.renderer, "wait_for_nonempty_file", return_value=False),
            ):
                capability = self.renderer.probe_macos_word()

        self.assertFalse(capability.available)
        self.assertEqual("16.111.2", capability.version)
        self.assertIn("completed with exit code 0", capability.reason)
        self.assertNotIn("failed with exit code 0", capability.reason)

    def test_macos_render_keeps_all_word_file_access_in_the_persistent_work_directory(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source.docx"
            source.write_bytes(b"DOCX")
            output = root / "output"
            output.mkdir()
            work_dir = root / "word-render"
            commands = []

            def fake_run(command):
                commands.append(command)
                if command[0] == "osascript":
                    self.assertEqual(b"DOCX", Path(command[3]).read_bytes())
                    Path(command[4]).write_bytes(b"PDF")
                else:
                    Path(f"{command[-1]}-1.png").write_bytes(b"PNG")
                return subprocess.CompletedProcess(command, 0, "16.111.2", "")

            capability = self.renderer.WordCapability(
                available=True,
                backend="word-mac-applescript",
                version="16.111.2",
                converter_path="/usr/bin/pdftoppm",
            )
            with (
                patch.object(self.renderer, "macos_word_work_dir", return_value=work_dir),
                patch.object(self.renderer, "run_command", side_effect=fake_run),
            ):
                evidence = self.renderer.run_macos_word(
                    capability,
                    source,
                    output,
                    dpi=96,
                    emit_pdf=True,
                )

            working_source = Path(commands[0][3])
            working_pdf = Path(commands[0][4])
            self.assertEqual(work_dir / f".word-render-input-{os.getpid()}.docx", working_source)
            self.assertEqual(work_dir / f".word-render-output-{os.getpid()}.pdf", working_pdf)
            self.assertEqual(working_source.name, commands[0][5])
            self.assertEqual(output / "source.pdf", Path(evidence["Pdf"]))
            self.assertTrue((output / "source.pdf").is_file())
            self.assertEqual([], list(working_source.parent.iterdir()))

    def test_macos_render_uses_distinct_work_files_for_different_processes(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "source.docx"
            source.write_bytes(b"DOCX")
            work_dir = root / "word-render"
            commands = []

            def fake_run(command):
                commands.append(command)
                if command[0] == "osascript":
                    Path(command[4]).write_bytes(b"PDF")
                else:
                    Path(f"{command[-1]}-1.png").write_bytes(b"PNG")
                return subprocess.CompletedProcess(command, 0, "", "")

            capability = self.renderer.WordCapability(
                available=True,
                backend="word-mac-applescript",
                version="16.111.2",
                converter_path="/usr/bin/pdftoppm",
            )
            for process_id in (1001, 2002):
                output = root / f"output-{process_id}"
                output.mkdir()
                with (
                    patch.object(self.renderer, "macos_word_work_dir", return_value=work_dir),
                    patch.object(self.renderer.os, "getpid", return_value=process_id),
                    patch.object(self.renderer, "run_command", side_effect=fake_run),
                ):
                    self.renderer.run_macos_word(
                        capability,
                        source,
                        output,
                        dpi=96,
                        emit_pdf=False,
                    )

            word_commands = [command for command in commands if command[0] == "osascript"]
            self.assertEqual(2, len(word_commands))
            for pid, command in zip((1001, 2002), word_commands):
                self.assertEqual(work_dir / f".word-render-input-{pid}.docx", Path(command[3]))
                self.assertEqual(work_dir / f".word-render-output-{pid}.pdf", Path(command[4]))
            self.assertEqual([], list(work_dir.iterdir()))

    def test_linux_always_uses_documents_libreoffice(self):
        """A future Linux Word/Wine detection must not bypass the supported fallback."""
        plan = self.renderer.choose_renderer(
            platform_name="linux",
            word_capability=self.renderer.WordCapability(
                available=True,
                backend="word-com",
                version="16.0",
                converter_path="/usr/bin/pdftoppm",
            ),
            documents_renderer=self.documents_renderer,
        )

        self.assertEqual("libreoffice", plan.renderer)
        self.assertEqual("documents-libreoffice", plan.backend)

    def test_command_runner_decodes_utf8_chinese_output_on_windows(self):
        """A locale-default decoder must not corrupt Word evidence with Chinese paths."""
        result = self.renderer.run_command(
            [
                sys.executable,
                "-c",
                "import sys; sys.stdout.buffer.write('測試'.encode('utf-8'))",
            ]
        )

        self.assertEqual(0, result.returncode)
        self.assertEqual("測試", result.stdout)

    @unittest.skipUnless(
        os.environ.get("WORD_RENDER_TEST_DESKTOP") == "1" and sys.platform.startswith("win") and shutil.which("pwsh") and shutil.which("pdftoppm"),
        "requires an interactive Windows Word and pdftoppm environment",
    )
    def test_windows_adapter_writes_evidence_for_a_single_rendered_page(self):
        """A scalar one-page result must not prevent evidence from being written."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "one-page.docx"
            output = root / "output"
            work_dir = root / "persistent-word-root"
            write_one_page_docx(source)

            result = subprocess.run(
                [
                    shutil.which("pwsh"),
                    "-NoProfile",
                    "-File",
                    str(WORD_ADAPTER_PATH),
                    "-InputPath",
                    str(source),
                    "-OutputDir",
                    str(output),
                    "-WorkDir",
                    str(work_dir),
                    "-EmitPdf",
                ],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, result.returncode, result.stderr)
            evidence = json.loads((output / "render-evidence.json").read_text(encoding="utf-8-sig"))
            self.assertEqual("word", evidence["Renderer"])
            self.assertEqual(1, evidence["PageCount"])
            self.assertEqual(1, len(evidence["Pages"]))
            self.assertEqual(work_dir.resolve(), Path(evidence["WorkDir"]).resolve())
            self.assertEqual([], list(work_dir.glob("codex-word-job-*")))

    @unittest.skipUnless(
        os.environ.get("WORD_RENDER_TEST_DESKTOP") == "1" and sys.platform.startswith("win") and shutil.which("pwsh") and shutil.which("pdftoppm"),
        "requires an interactive Windows Word and pdftoppm environment",
    )
    def test_windows_entrypoint_uses_the_work_root_and_strict_fallback_policy(self):
        """The public CLI must pass the UI-safe options all the way to Word."""
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            source = root / "entrypoint.docx"
            output = root / "output"
            work_dir = root / "persistent-word-root"
            write_one_page_docx(source)

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    str(source),
                    "--output-dir",
                    str(output),
                    "--work-dir",
                    str(work_dir),
                    "--fallback-policy",
                    "deny",
                    "--emit-pdf",
                ],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, result.returncode, result.stderr)
            evidence = json.loads((output / "render-evidence.json").read_text(encoding="utf-8-sig"))
            self.assertEqual("word", evidence["Renderer"])
            self.assertEqual(work_dir.resolve(), Path(evidence["WorkDir"]).resolve())
            self.assertEqual([], list(work_dir.glob("codex-word-job-*")))


class NativeMacAcceptance(unittest.TestCase):
    """Opt in at a real Mac desktop and separately record visible permission prompts."""

    @unittest.skipUnless(sys.platform == "darwin" and os.environ.get("WORD_RENDER_TEST_MAC") == "1",
                         "requires an interactive Mac, Word and pdftoppm")
    def test_two_documents_and_fresh_task_with_same_work_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            work = base / "Word 驗收"
            for index, task in enumerate(("first", "first", "second"), 1):
                source = base / f"文件 {index}.docx"
                write_one_page_docx(source)
                output = base / f"pages-{index}"
                result = subprocess.run(
                    [sys.executable, str(SCRIPT_PATH), str(source), "--output-dir", str(output),
                     "--work-dir", str(work), "--session-dir", str(base / task),
                     "--renderer", "word", "--emit-pdf"],
                    capture_output=True, text=True, encoding="utf-8", check=False,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                evidence = json.loads(result.stdout)
                self.assertEqual("word-mac-applescript", evidence["Backend"])
                self.assertEqual(1, evidence["PageCount"])
                self.assertTrue(Path(evidence["Pages"][0]).is_file())
                self.assertTrue(Path(evidence["Pdf"]).is_file())
                self.assertEqual([], list(work.glob(".word-render-*")))
                self.assertFalse(any(p.is_dir() for p in work.iterdir()))


class SessionTests(unittest.TestCase):
    """Exercise the CLI across separate calls, faking only the OS integration points."""

    def setUp(self):
        self.r = load_renderer_module()
        runtime = patch.dict(os.environ, {"CI": "", "SESSIONNAME": "Console"})
        runtime.start()
        self.addCleanup(runtime.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "Word 測試"
        self.session = self.root / "session"
        self.doc = self.root / "測試 case.docx"
        write_one_page_docx(self.doc)
        self.docs = self.root / "documents.py"
        self.docs.touch()
        self.calls = []
        self.failure = ""
        self.documents_failure = False
        self.platform = "darwin"
        self.out = self.root / "out"

    def command(self, command):
        if self.r.MACOS_WORD_PROBE_SCRIPT in command:
            self.calls.append("probe")
            pdf = command[-1]
        elif self.r.MACOS_WORD_EXPORT_SCRIPT in command:
            self.calls.append("word")
            self.assertEqual(self.doc.read_bytes(), Path(command[3]).read_bytes())
            pdf = command[4]
        elif "--output_dir" in command and Path(command[1]) == self.docs.resolve():
            self.calls.append("libreoffice")
            if self.documents_failure:
                return subprocess.CompletedProcess(command, 1, "", "soffice.exe not found")
            output = Path(command[command.index("--output_dir") + 1])
            (output / "page-1.png").write_bytes(b"page")
            if "--emit_pdf" in command:
                (output / (self.doc.stem + ".pdf")).write_bytes(b"pdf")
            return subprocess.CompletedProcess(command, 0, "", "")
        else:
            self.calls.append("pdftoppm")
            Path(command[-1] + "-1.png").write_bytes(b"image")
            return subprocess.CompletedProcess(command, 0, "", "")
        if self.failure:
            return subprocess.CompletedProcess(command, 1, "", self.failure)
        Path(pdf).write_bytes(b"PDF")
        return subprocess.CompletedProcess(command, 0, "16.0", "")

    def job(self, *flags, file=True):
        args = ["--work-dir", str(self.work), "--session-dir", str(self.session),
                "--documents-renderer", str(self.docs), *flags]
        if file:
            args.extend([str(self.doc), "--output-dir", str(self.out), "--emit-pdf"])
        with (patch.object(self.r.sys, "platform", self.platform),
              patch.object(self.r, "find_executable", side_effect=lambda name, *args: name),
              patch.object(self.r, "run_command", side_effect=self.command)):
            return self.r.run_job(self.r.parse_args(args))

    def test_three_jobs_use_three_exports_no_extra_probe(self):
        for _ in range(3):
            result = self.job()
            self.assertEqual("word", result["Renderer"])
            self.assertEqual("16.0", result["WordVersion"])
            self.assertTrue(Path(result["Pdf"]).is_file())
        self.assertEqual(["word", "pdftoppm"] * 3, self.calls)
        self.assertEqual([], list(self.work.iterdir()))
        self.assertEqual("word", self.job("--check-only", file=False)["Renderer"])
        self.assertNotIn("probe", self.calls)

    def test_explicit_check_only_probes_once_across_calls(self):
        for _ in range(2):
            self.assertTrue(self.job("--check-only", file=False)["WordPngRender"])
        self.job()
        self.assertEqual(["probe", "word", "pdftoppm"], self.calls)

    def test_denial_triggers_one_attempt_per_task_and_resets_on_new_task(self):
        self.failure = "not authorized to send Apple events (-1743)"
        for _ in range(3):
            result = self.job()
            self.assertEqual("libreoffice", result["Renderer"])
            self.assertEqual("AUTOMATION_DENIED", result["ReasonCode"])
            self.assertTrue(result["FallbackReason"])
        self.assertEqual(["word"] + ["libreoffice"] * 3, self.calls)
        self.assertNotIn(self.doc.name, (self.session / "word-session.json").read_text())
        self.session = self.root / "new task"
        self.failure = ""
        self.assertEqual("word", self.job()["Renderer"])

    def test_probe_denial_is_not_retried_by_render(self):
        self.failure = "File permission error (-54)"
        self.assertEqual("FILE_ACCESS_DENIED", self.job("--check-only", file=False)["ReasonCode"])
        self.assertEqual("libreoffice", self.job()["Renderer"])
        self.assertEqual(["probe", "libreoffice"], self.calls)

    def test_strict_denial_stops_once_and_blocks_check_only(self):
        self.failure = "User canceled (-128)"
        for flags in [("--renderer", "word"), ("--fallback-policy", "deny")]:
            with self.assertRaisesRegex(self.r.RenderError, "WORD_RENDER_BLOCKED.*WORD_CANCELLED"):
                self.job(*flags)
        self.assertTrue(self.job("--check-only", "--renderer", "word", file=False)["Blocked"])
        self.assertEqual(["word"], self.calls)

    def test_both_failed_no_repeated_authorization_or_false_success(self):
        self.failure = "permission denied"
        self.documents_failure = True
        for _ in range(2):
            with self.assertRaisesRegex(self.r.RenderError, "LIBREOFFICE_FAILED.*soffice.exe"):
                self.job()
        self.assertEqual(["word", "libreoffice", "libreoffice"], self.calls)
        self.assertFalse((self.out / "render-evidence.json").exists())
        self.assertEqual([], list(self.work.iterdir()))

    def test_same_task_or_process_cannot_overwrite_an_active_export(self):
        with self.r.exclusive_directory(self.session / ".word-session-lock"):
            with self.assertRaisesRegex(self.r.RenderError, "WORD_WORKSPACE_BUSY"):
                self.job()
        with self.r.macos_work_files(self.work) as (other, pdf):
            other.write_bytes(b"other document")
            pdf.write_bytes(b"other pdf")
            self.assertEqual("WORD_WORKSPACE_BUSY", self.job()["ReasonCode"])
            self.assertEqual(b"other document", other.read_bytes())
            self.assertEqual(b"other pdf", pdf.read_bytes())
        self.assertEqual(["libreoffice"], self.calls)

    def test_overlapping_mac_processes_share_only_the_root(self):
        self.work.mkdir()
        preference = self.work / "word-render-preference.json"
        preference.write_text('{"version": 1, "renderer": "auto"}')
        with patch.object(self.r.os, "getpid", return_value=1001):
            with self.r.macos_work_files(self.work) as (doc1, pdf1):
                doc1.write_bytes(b"first input")
                pdf1.write_bytes(b"first output")
                with patch.object(self.r.os, "getpid", return_value=2002):
                    self.assertEqual("word", self.job()["Renderer"])
                    self.assertFalse((self.work / ".word-render-output-2002.pdf").exists())
                    self.assertFalse((self.work / ".word-render-input-2002.docx").exists())
                self.assertEqual(b"first input", doc1.read_bytes())
                self.assertEqual(b"first output", pdf1.read_bytes())
        self.assertEqual([preference], list(self.work.iterdir()))
        self.assertEqual(["word", "pdftoppm"], self.calls)

    def test_reused_pid_never_consumes_or_discards_a_stale_pdf(self):
        self.work.mkdir()
        for probe, kind in ((True, "probe"), (False, "output")):
            with self.subTest(kind=kind):
                stale = self.work / f".word-render-{kind}-{os.getpid()}.pdf"
                stale.write_bytes(b"stale output")
                with self.assertRaisesRegex(self.r.RenderError, "WORD_WORKSPACE_BUSY"):
                    with self.r.macos_work_files(self.work, probe=probe):
                        self.fail("must reject a stale PDF")
                self.assertEqual(b"stale output", stale.read_bytes())
                self.assertEqual([stale], list(self.work.iterdir()))
                stale.unlink()

    def test_real_process_can_share_mac_root_during_another_export(self):
        # This tests the filesystem contract without launching Word or emulating os.getpid().
        child = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from render_docx import macos_work_files
root = Path(sys.argv[2])
with macos_work_files(root) as (source, pdf):
    source.write_bytes(b'child input')
    pdf.write_bytes(b'child output')
    print(source.name, pdf.name)
    assert Path(sys.argv[3]).read_bytes() == b'parent input'
    assert Path(sys.argv[4]).read_bytes() == b'parent output'
"""
        with self.r.macos_work_files(self.work) as (source, pdf):
            source.write_bytes(b"parent input")
            pdf.write_bytes(b"parent output")
            result = subprocess.run(
                [sys.executable, "-B", "-c", child, str(SCRIPT_PATH.parent),
                 str(self.work), str(source), str(pdf)],
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            child_doc, child_pdf = result.stdout.split()
            self.assertNotEqual(source.name, child_doc)
            self.assertNotEqual(pdf.name, child_pdf)
            self.assertFalse((self.work / child_doc).exists())
            self.assertFalse((self.work / child_pdf).exists())
            self.assertEqual(b"parent input", source.read_bytes())
            self.assertEqual(b"parent output", pdf.read_bytes())
        self.assertEqual([], list(self.work.iterdir()))

    def test_direct_mode_remember_override_and_reset(self):
        self.assertEqual("auto", self.job("--get-preference", file=False)["Preference"])
        self.job("--set-preference", "libreoffice", file=False)
        self.assertIsNone(self.job("--check-only", file=False)["WordPngRender"])
        self.assertIsNone(self.job()["FallbackReason"])
        with self.assertRaisesRegex(self.r.RenderError, "WORD_RENDER_BLOCKED"):
            self.job("--fallback-policy", "deny")
        self.assertEqual(["libreoffice"], self.calls)
        self.assertEqual("word", self.job("--renderer", "auto")["Renderer"])
        self.assertEqual("libreoffice", self.job("--get-preference", file=False)["Preference"])
        self.job("--set-preference", "auto", file=False)
        self.assertEqual("word", self.job()["Renderer"])

    def test_corrupt_saved_preference_fails_closed(self):
        self.work.mkdir()
        (self.work / "word-render-preference.json").write_text("{}")
        with self.assertRaisesRegex(self.r.RenderError, "PREFERENCE_INVALID"):
            self.job()
        self.assertFalse(self.calls)

    def test_missing_renderer_and_unsupported_platform(self):
        self.platform = "linux"
        self.assertEqual("libreoffice", self.job()["Renderer"])
        self.docs.unlink()
        with self.assertRaisesRegex(self.r.RenderError, "DOCUMENTS_UNAVAILABLE"):
            self.job()
        self.assertEqual(["libreoffice"], self.calls)

    def test_audit_mismatch_and_broken_zip_stop_before_office(self):
        report = self.root / "audit.json"
        audit = {"schema_version": 1, "mechanical_status": "pass", "docx": {"sha256": self.r.sha256(self.doc)}}
        for bad in [{"docx": {"sha256": "old"}}, {"image_evidence": {"status": "blocked"}},
                    {"mechanical_status": "failed"}]:
            report.write_text(json.dumps({**audit, **bad}))
            with self.assertRaisesRegex(self.r.RenderError, "STRUCTURE_INVALID"):
                self.job("--structure-report", str(report))
        self.doc.write_bytes(b"broken")
        with self.assertRaisesRegex(self.r.RenderError, "STRUCTURE_INVALID"):
            self.job()
        self.assertFalse(self.calls)

    def test_error_hints_are_distinct(self):
        for detail, expected in [("sandbox: deny", "SANDBOX_DENIED"),
                                 ("Unlicensed Product", "OFFICE_ACTIVATION_REQUIRED"),
                                 ("access denied", "ACCESS_DENIED"), ("(-54)", "FILE_ACCESS_DENIED"),
                                 ("Unknown", "WORD_EXPORT_FAILED")]:
            self.assertEqual(expected, self.r.failure_code(detail))

    def test_partial_word_files_and_old_output_are_not_evidence_for_fallback(self):
        self.platform = "win32"
        self.out.mkdir()
        (self.out / "page-9.png").write_bytes(b"old")
        def partial(script, source, output, *args):
            (output / "page-2.png").write_bytes(b"bad Word output")
            raise self.r.RenderError("Word failed halfway")
        with patch.object(self.r, "run_windows_word", side_effect=partial):
            result = self.job()
        self.assertEqual("libreoffice", result["Renderer"])
        self.assertEqual(1, result["PageCount"])
        self.assertEqual(["page-1.png"], [Path(p).name for p in result["Pages"]])
        self.assertFalse((self.out / "page-2.png").exists())
        self.assertEqual(b"old", (self.out / "page-9.png").read_bytes())

    def test_no_reuse_of_leftover_mac_document(self):
        self.work.mkdir(parents=True)
        leftover = self.work / f".word-render-input-{os.getpid()}.docx"
        leftover.write_bytes(b"other document")
        self.assertEqual("WORD_WORKSPACE_BUSY", self.job()["ReasonCode"])
        self.assertEqual(b"other document", leftover.read_bytes())
        self.assertEqual(["libreoffice"], self.calls)

    def test_missing_converter_never_launches_word(self):
        with patch.object(self.r, "find_executable", side_effect=lambda name, *args: None if name == "pdftoppm" else name):
            with patch.object(self.r, "run_command") as run:
                result = self.r.probe_macos_word(self.work)
                run.assert_not_called()
                self.assertFalse(result.available)
                self.assertEqual("PDF_CONVERTER_UNAVAILABLE", result.reason_code)

    def test_default_check_reports_missing_both_engines(self):
        self.docs.unlink()
        self.failure = "permission denied"
        report = self.job("--check-only", file=False)
        self.assertTrue(report["Blocked"])
        self.assertIsNone(report["Renderer"])
        self.assertEqual(["probe"], self.calls)

    def test_ci_host_never_starts_office_automation(self):
        with patch.dict(os.environ, {"CI": "true"}):
            self.assertEqual("NON_INTERACTIVE", self.job()["ReasonCode"])
        self.assertEqual(["libreoffice"], self.calls)

    def test_work_root_that_is_a_file_cannot_be_overwritten(self):
        self.platform = "win32"
        self.work.write_bytes(b"preserve")
        self.assertEqual("WORK_DIR_UNAVAILABLE", self.job()["ReasonCode"])
        self.assertEqual(b"preserve", self.work.read_bytes())
        self.assertEqual(["libreoffice"], self.calls)

    def test_windows_real_job_prefers_word_without_probe(self):
        self.platform = "win32"
        def windows(script, source, output, *args):
            page = output / "page-1.png"
            page.write_bytes(b"test")
            pdf = output / "test.pdf"
            pdf.write_bytes(b"pdf")
            return {"Renderer": "word", "SourceSha256": self.r.sha256(source), "Pdf": str(pdf),
                    "Pages": [str(page)], "PageCount": 1, "WordVersion": "16.0"}
        with patch.object(self.r, "run_windows_word", side_effect=windows) as native:
            self.assertEqual("word", self.job()["Renderer"])
            native.assert_called_once()
        self.assertFalse(self.calls)

    def test_windows_native_failure_falls_back_and_is_remembered_for_task(self):
        self.platform = "win32"
        with patch.object(self.r, "run_windows_word", side_effect=self.r.RenderError("0x80070005")) as native:
            self.assertEqual("ACCESS_DENIED", self.job()["ReasonCode"])
            self.assertEqual("libreoffice", self.job()["Renderer"])
            native.assert_called_once()
        self.assertEqual(["libreoffice", "libreoffice"], self.calls)


if __name__ == "__main__":
    unittest.main(verbosity=2)
