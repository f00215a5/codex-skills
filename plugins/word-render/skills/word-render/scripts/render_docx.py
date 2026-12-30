#!/usr/bin/env python3
"""Render DOCX files with Word when an interactive platform can prove it.

This is the portable entry point for the ``word-render`` skill.  It never
modifies the Documents plugin: Windows delegates to the local PowerShell Word
adapter, macOS uses Word's AppleScript interface, and every unsupported or
failed Word path delegates to Documents' canonical LibreOffice renderer.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from contextlib import ExitStack, contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence
from zipfile import BadZipFile, ZipFile


@dataclass(frozen=True)
class WordCapability:
    """Whether the complete Word-to-PNG route is safe and usable."""

    available: bool
    backend: str
    version: str | None
    converter_path: str | None
    reason: str | None = None
    pdf_export_available: bool | None = None
    reason_code: str | None = None


@dataclass(frozen=True)
class RenderPlan:
    renderer: str
    backend: str
    fallback_reason: str | None = None


WINDOWS_BACKEND = "word-com"
MACOS_BACKEND = "word-mac-applescript"
LIBREOFFICE_BACKEND = "documents-libreoffice"
MACOS_PDF_SETTLE_TIMEOUT_SECONDS = 30.0
MACOS_PDF_SETTLE_POLL_SECONDS = 0.1


MACOS_WORD_EXPORT_SCRIPT = r'''on run argv
set sourceFile to POSIX file (item 1 of argv)
set pdfFile to item 2 of argv
set sourceName to item 3 of argv
tell application "Microsoft Word"
    if exists document sourceName then error "WORD_WORKSPACE_BUSY: staged document already open"
    open sourceFile
    set sourceDocument to active document
    if (name of sourceDocument) is not sourceName then
        set sourceDocument to document sourceName
    end if
    try
        set wordVersion to version
        save as sourceDocument file name pdfFile file format format PDF
        close sourceDocument saving no
    on error msg number errnum
        try
            close sourceDocument saving no
        end try
        error msg number errnum
    end try
end tell
return wordVersion
end run'''


MACOS_WORD_PROBE_SCRIPT = r'''on run argv
set pdfFile to item 1 of argv
tell application "Microsoft Word"
    set wordVersion to version
    set probeDocument to make new document
    try
        set content of text object of probeDocument to "Codex Word renderer capability probe."
        save as probeDocument file name pdfFile file format format PDF
        close probeDocument saving no
    on error msg number errnum
        try
            close probeDocument saving no
        end try
        error msg number errnum
    end try
end tell
return wordVersion
end run'''


class RenderError(RuntimeError):
    """A render operation could not produce a complete set of page images."""


def policy_error(code: str, message: str) -> RenderError:
    """Return a stable, human-readable error for strict callers to classify."""

    return RenderError(f"[{code}] {message}")


def failure_code(detail: str) -> str:
    """Prefer explicit OS diagnostics. A generic refusal does not identify its owner."""
    text = detail.casefold()
    for code, markers in (
        ("WORD_WORKSPACE_BUSY", ("word_workspace_busy",)),
        ("WORK_DIR_UNAVAILABLE", ("work_dir_unavailable", "work directory failed")),
        ("PDF_CONVERTER_UNAVAILABLE", ("pdf_converter_unavailable", "pdftoppm was not found")),
        ("AUTOMATION_DENIED", ("-1743", "not authorized to send apple events")),
        ("WORD_CANCELLED", ("(-128)", "user canceled", "user cancelled", "使用者取消")),
        ("OFFICE_ACTIVATION_REQUIRED", ("activation required", "unlicensed product", "產品尚未啟用")),
        ("SANDBOX_DENIED", ("sandbox: deny", "sandbox access denied", "sandbox denied")),
        ("FILE_ACCESS_DENIED", ("(-54)", "file access denied", "grant file access", "file permission")),
        ("ACCESS_DENIED", ("access denied", "access is denied", "permission denied",
                           "operation not permitted", "0x80070005", "拒絕存取", "存取被拒")),
        ("WORD_UNAVAILABLE", ("(-10814)", "0x80040154", "class not registered", "word was not found",
                              "adapter or powershell is unavailable")),
    ):
        if any(marker in text for marker in markers):
            return code
    return "WORD_EXPORT_FAILED"


@contextmanager
def exclusive_directory(path: Path):
    """Atomic reservation. Never reuse, truncate or delete somebody else's directory."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.mkdir(mode=0o700)
    except FileExistsError as exc:
        raise policy_error("WORD_WORKSPACE_BUSY", f"Another job or an interrupted job owns {path}") from exc
    try:
        yield path
    finally:
        path.rmdir()


@contextmanager
def macos_work_files(root: Path, *, probe: bool = False):
    """Keep Word in one folder, isolating simultaneous exports by process ID."""
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    pid = os.getpid()
    source = root / f".word-render-input-{pid}.docx"
    pdf = root / f".word-render-{'probe' if probe else 'output'}-{pid}.pdf"
    # A reused PID must never overwrite a previous output or follow a stale link.
    # Claim only this process's names, including for re-entrant calls.
    claim = pdf.with_suffix(".lock")
    try:
        claim.touch(mode=0o600, exist_ok=False)
    except FileExistsError as exc:
        raise policy_error("WORD_WORKSPACE_BUSY", "Word files for this process are in use.") from exc
    with ExitStack() as cleanup:
        cleanup.callback(claim.unlink, missing_ok=True)
        if pdf.exists() or pdf.is_symlink():
            raise policy_error("WORD_WORKSPACE_BUSY", "Previous Word PDF remains in the work directory.")
        if not probe:
            try:
                source.touch(mode=0o600, exist_ok=False)
            except FileExistsError as exc:
                raise policy_error("WORD_WORKSPACE_BUSY", "Previous Word input remains in the work directory.") from exc
            cleanup.callback(source.unlink, missing_ok=True)
        cleanup.callback(pdf.unlink, missing_ok=True)
        yield source, pdf


def validate_input(source: Path, report_path: str | None) -> str:
    """Reject broken packages and stale/failed optional UI audits before touching Office."""
    try:
        with ZipFile(source) as package:
            for name, tag in (("[Content_Types].xml", "Types"), ("_rels/.rels", "Relationships"),
                              ("word/document.xml", "document")):
                root = ET.fromstring(package.read(name))
                if root.tag.rsplit("}", 1)[-1] != tag:
                    raise ValueError(f"invalid {name}")
            if root.find("{*}body") is None:
                raise ValueError("missing Word document body")
        digest = sha256(source)
        if report_path:
            audit = json.loads(Path(report_path).expanduser().read_text(encoding="utf-8-sig"))
            if (not isinstance(audit, dict) or audit.get("schema_version") != 1
                    or audit.get("mechanical_status") not in ("pass", "manual_review")
                    or not isinstance(audit.get("docx"), dict)
                    or str(audit["docx"].get("sha256")).upper() != digest
                    or ("image_evidence" in audit and (
                        not isinstance(audit["image_evidence"], dict)
                        or audit["image_evidence"].get("status") != "pass"))):
                raise ValueError("failed, incomplete or outdated structure audit")
        return digest
    except (OSError, KeyError, ValueError, ET.ParseError, BadZipFile, RuntimeError) as exc:
        raise policy_error("STRUCTURE_INVALID", str(exc)) from exc


def is_windows(platform_name: str) -> bool:
    return platform_name.lower().startswith("win")


def is_macos(platform_name: str) -> bool:
    return platform_name.lower() in {"darwin", "macos", "mac"}


def choose_renderer(
    platform_name: str,
    word_capability: WordCapability,
    documents_renderer: Path | None,
) -> RenderPlan:
    """Select the supported route without invoking an external renderer."""

    if is_windows(platform_name) and word_capability.available:
        return RenderPlan(renderer="word", backend=WINDOWS_BACKEND)
    if is_macos(platform_name) and word_capability.available:
        return RenderPlan(renderer="word", backend=MACOS_BACKEND)

    if is_windows(platform_name) or is_macos(platform_name):
        reason = word_capability.reason or "Word PNG rendering is unavailable."
    else:
        reason = "Word automation is not a supported renderer on this platform."
    if documents_renderer is None:
        reason += " Documents render_docx.py could not be located."
    return RenderPlan(
        renderer="libreoffice",
        backend=LIBREOFFICE_BACKEND,
        fallback_reason=reason,
    )


def find_executable(name: str, explicit_path: str | None = None) -> str | None:
    if explicit_path:
        candidate = Path(explicit_path).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        return None
    return shutil.which(name)


def run_command(command: Sequence[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(list(command), check=False, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return subprocess.CompletedProcess(command, 1, "", str(exc))


def format_command_failure(label: str, result: subprocess.CompletedProcess[str]) -> str:
    details = (result.stderr or result.stdout or "no diagnostic output").strip()
    return f"{label} failed with exit code {result.returncode}: {details}"


def wait_for_nonempty_file(
    path: Path,
    timeout_seconds: float = MACOS_PDF_SETTLE_TIMEOUT_SECONDS,
    poll_seconds: float = MACOS_PDF_SETTLE_POLL_SECONDS,
) -> bool:
    """Wait briefly for an asynchronously published file to become visible."""

    deadline = time.monotonic() + timeout_seconds
    while True:
        try:
            if path.is_file() and path.stat().st_size > 0:
                return True
        except OSError:
            pass

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        time.sleep(min(poll_seconds, remaining))


def format_missing_pdf(label: str, result: subprocess.CompletedProcess[str], pdf_path: Path) -> str:
    details = (result.stderr or result.stdout or "no diagnostic output").strip()
    timeout = f"{MACOS_PDF_SETTLE_TIMEOUT_SECONDS:g}"
    return (
        f"{label} completed with exit code 0 but did not produce a non-empty PDF at "
        f"{pdf_path} within {timeout} seconds: {details}"
    )


def probe_windows_word(script_dir: Path, work_dir: Path | None = None) -> WordCapability:
    adapter = script_dir / "render_with_word.ps1"
    shell = find_executable("pwsh") or find_executable("powershell")
    if not adapter.is_file():
        return WordCapability(False, WINDOWS_BACKEND, None, None, "Windows Word adapter was not found.")
    if not shell:
        return WordCapability(False, WINDOWS_BACKEND, None, None, "PowerShell was not found.")

    command = [shell, "-NoProfile", "-File", str(adapter), "-CheckOnly"]
    if work_dir is not None:
        command.extend(["-WorkDir", str(work_dir)])
    result = run_command(command)
    if result.returncode != 0:
        return WordCapability(False, WINDOWS_BACKEND, None, None, format_command_failure("Word capability probe", result))
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return WordCapability(False, WINDOWS_BACKEND, None, None, "Word capability probe did not return JSON.")

    pdf_export = payload.get("WordPdfExport")
    png_render = bool(payload.get("WordPngRender"))
    converter_path = payload.get("PdfToPpmPath")
    code = payload.get("ReasonCode")
    if not png_render and code in (None, "WORD_AUTOMATION_UNAVAILABLE"):
        specific = failure_code(payload.get("Reason") or "")
        if specific != "WORD_EXPORT_FAILED" or not code:
            code = specific
    return WordCapability(
        available=png_render,
        backend=WINDOWS_BACKEND,
        version=payload.get("WordVersion"),
        converter_path=converter_path,
        reason=payload.get("Reason"),
        pdf_export_available=pdf_export,
        reason_code=code,
    )


def macos_word_export_command(source_path: Path, pdf_path: Path) -> list[str]:
    """Return an argument-safe osascript invocation for a source/PDF pair."""

    return ["osascript", "-e", MACOS_WORD_EXPORT_SCRIPT, str(source_path), str(pdf_path), source_path.name]


def macos_word_probe_command(pdf_path: Path) -> list[str]:
    return ["osascript", "-e", MACOS_WORD_PROBE_SCRIPT, str(pdf_path)]


def word_work_dir(work_dir: Path | None = None) -> Path:
    """Return the user's persistent Word workspace on either desktop platform."""

    if work_dir is not None:
        return work_dir.expanduser().resolve()
    configured = os.environ.get("WORD_RENDER_TEMP_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return (home / "tmp" / "word-render").resolve()


# Preserve the existing module API used by the Mac adapter and its tests.
macos_word_work_dir = word_work_dir


def probe_macos_word(work_dir: Path | None = None) -> WordCapability:
    osascript = find_executable("osascript")
    converter = find_executable("pdftoppm", os.environ.get("PDFTOPPM_PATH"))
    if not osascript or not converter:
        missing = "osascript" if not osascript else "pdftoppm"
        return WordCapability(False, MACOS_BACKEND, None, converter, f"{missing} was not found.",
                              reason_code="WORD_UNAVAILABLE" if not osascript else "PDF_CONVERTER_UNAVAILABLE")

    work_dir = macos_word_work_dir(work_dir)
    try:
        with macos_work_files(work_dir, probe=True) as (_, probe_pdf):
            command = macos_word_probe_command(probe_pdf)
            command[0] = osascript
            result = run_command(command)
            version = result.stdout.strip() or None
            pdf_export = result.returncode == 0 and wait_for_nonempty_file(probe_pdf)
    except (OSError, RenderError) as error:
        return WordCapability(
            False,
            MACOS_BACKEND,
            None,
            converter,
            f"Word for Mac work directory is unavailable: {error}",
            pdf_export_available=False,
            reason_code="WORD_WORKSPACE_BUSY" if isinstance(error, RenderError) else "WORK_DIR_UNAVAILABLE",
        )

    if not pdf_export:
        reason = (
            format_command_failure("Word for Mac capability probe", result)
            if result.returncode != 0
            else format_missing_pdf("Word for Mac capability probe", result, probe_pdf)
        )
        return WordCapability(
            False,
            MACOS_BACKEND,
            version,
            converter,
            reason,
            pdf_export_available=False,
            reason_code=failure_code(reason),
        )
    return WordCapability(True, MACOS_BACKEND, version, converter, pdf_export_available=True)


def detect_word_capability(
    platform_name: str,
    script_dir: Path,
    work_dir: Path | None = None,
) -> WordCapability:
    if is_windows(platform_name):
        return probe_windows_word(script_dir, work_dir)
    if is_macos(platform_name):
        return probe_macos_word(work_dir)
    return WordCapability(
        False,
        "unsupported",
        None,
        None,
        "Word automation is not a supported renderer on this platform.",
        pdf_export_available=False,
        reason_code="UNSUPPORTED_PLATFORM",
    )


def resolve_documents_renderer(explicit_path: str | None) -> Path | None:
    """Locate, but never modify, the installed Documents renderer."""

    configured = explicit_path or os.environ.get("DOCUMENTS_RENDER_DOCX")
    if configured:
        candidate = Path(configured).expanduser()
        return candidate.resolve() if candidate.is_file() else None

    documents_root = (
        Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        / "plugins"
        / "cache"
        / "openai-primary-runtime"
        / "documents"
    )
    candidates = list(documents_root.glob("*/skills/documents/render_docx.py"))
    if not candidates:
        return None
    return max(candidates, key=lambda candidate: candidate.stat().st_mtime).resolve()


def page_images(output_dir: Path) -> list[Path]:
    def page_number(path: Path) -> tuple[int, str]:
        try:
            return int(path.stem.removeprefix("page-") or "0"), path.name
        except ValueError:
            return 0, path.name

    return sorted(output_dir.glob("page-*.png"), key=page_number)


def require_pages(output_dir: Path) -> list[Path]:
    pages = page_images(output_dir)
    if not pages or any(not p.is_file() or not p.stat().st_size or not p.stem[5:].isdigit()
                        or int(p.stem[5:]) != n for n, p in enumerate(pages, 1)):
        raise RenderError("The renderer did not produce a complete positive page-<N>.png sequence.")
    return pages


def publish_pages(result: dict, destination: Path, emit_pdf: bool) -> None:
    """Publish only files created by this attempt, never pages left by another engine."""
    pages = [Path(p) for p in result["Pages"]]
    pdf = Path(result["Pdf"]) if result.get("Pdf") else None
    if emit_pdf and (not pdf or not pdf.is_file() or not pdf.stat().st_size):
        raise RenderError("Renderer did not return the requested PDF.")
    if pdf:
        result["Pdf"] = str(pdf.replace(destination / pdf.name))
    result["Pages"] = [str(p.replace(destination / p.name)) for p in pages]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def write_evidence(output_dir: Path, payload: dict) -> Path:
    evidence_path = output_dir / "render-evidence.json"
    evidence_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return evidence_path


def run_windows_word(
    script_dir: Path,
    source_path: Path,
    output_dir: Path,
    dpi: int,
    emit_pdf: bool,
    work_dir: Path | None = None,
) -> dict:
    adapter = script_dir / "render_with_word.ps1"
    shell = find_executable("pwsh") or find_executable("powershell")
    if not adapter.is_file() or not shell:
        raise RenderError("Windows Word adapter or PowerShell is unavailable.")

    command = [
        shell,
        "-NoProfile",
        "-File",
        str(adapter),
        "-InputPath",
        str(source_path),
        "-OutputDir",
        str(output_dir),
        "-Dpi",
        str(dpi),
    ]
    if work_dir is not None:
        command.extend(["-WorkDir", str(work_dir)])
    if emit_pdf:
        command.append("-EmitPdf")
    result = run_command(command)
    if result.returncode != 0:
        raise RenderError(format_command_failure("Windows Word render", result))

    evidence_path = output_dir / "render-evidence.json"
    if not evidence_path.is_file():
        raise RenderError("Windows Word renderer did not write render-evidence.json.")
    try:
        evidence = json.loads(evidence_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise RenderError("Windows Word renderer wrote invalid JSON evidence.") from error
    if (not isinstance(evidence, dict) or evidence.get("Renderer") != "word"
            or evidence.get("PageCount") != len(require_pages(output_dir))
            or not evidence.get("SourceSha256")):
        raise RenderError("Invalid Windows Word evidence or incomplete page sequence.")
    if emit_pdf and (not evidence.get("Pdf") or not Path(evidence["Pdf"]).is_file()
                     or not Path(evidence["Pdf"]).stat().st_size):
        raise RenderError("Missing Windows Word PDF.")
    return evidence


def run_macos_word(
    capability: WordCapability,
    source_path: Path,
    output_dir: Path,
    dpi: int,
    emit_pdf: bool,
    work_dir: Path | None = None,
) -> dict:
    if not capability.converter_path:
        raise RenderError("pdftoppm is required for Word for Mac PNG QA.")

    work_dir = macos_word_work_dir(work_dir)
    output_pdf = output_dir / f"{source_path.stem}.pdf"
    try:
        with macos_work_files(work_dir) as (working_source, working_pdf):
            shutil.copyfile(source_path, working_source)
            result = run_command(macos_word_export_command(working_source, working_pdf))
            if result.returncode != 0:
                raise RenderError(format_command_failure("Word for Mac render", result))
            if not wait_for_nonempty_file(working_pdf):
                raise RenderError(format_missing_pdf("Word for Mac render", result, working_pdf))
            converter = run_command([capability.converter_path, "-png", "-r", str(dpi),
                                     str(working_pdf), str(output_dir / "page")])
            if emit_pdf and converter.returncode == 0:
                shutil.copyfile(working_pdf, output_pdf)
        if converter.returncode != 0:
            raise RenderError(format_command_failure("pdftoppm", converter))
        pages = require_pages(output_dir)
        evidence = {
            "Renderer": "word",
            "Backend": MACOS_BACKEND,
            "Platform": sys.platform,
            "WordVersion": result.stdout.strip() or capability.version,
            "WorkDir": str(work_dir),
            "Source": str(source_path),
            "SourceSha256": sha256(source_path),
            "Pdf": str(output_pdf) if emit_pdf else None,
            "PageCount": len(pages),
            "Pages": [str(page) for page in pages],
        }
        write_evidence(output_dir, evidence)
        return evidence
    except OSError as error:
        raise RenderError(f"Word for Mac work directory failed: {error}") from error


def run_documents_fallback(
    documents_renderer: Path,
    documents_python: str,
    source_path: Path,
    output_dir: Path,
    dpi: int,
    emit_pdf: bool,
    platform_name: str,
    fallback_reason: str | None,
    word_attempt_error: str | None,
) -> dict:
    command = [
        documents_python,
        str(documents_renderer),
        str(source_path),
        "--output_dir",
        str(output_dir),
        "--dpi",
        str(dpi),
    ]
    if emit_pdf:
        command.append("--emit_pdf")
    result = run_command(command)
    if result.returncode != 0:
        raise RenderError(format_command_failure("Documents LibreOffice render", result))

    pages = require_pages(output_dir)
    pdf_path = output_dir / f"{source_path.stem}.pdf"
    evidence = {
        "Renderer": "libreoffice",
        "Backend": LIBREOFFICE_BACKEND,
        "Platform": platform_name,
        "Source": str(source_path),
        "SourceSha256": sha256(source_path),
        "Pdf": str(pdf_path) if emit_pdf and pdf_path.is_file() else None,
        "PageCount": len(pages),
        "Pages": [str(page) for page in pages],
        "FallbackReason": fallback_reason,
        "WordAttemptError": word_attempt_error,
        "DocumentsRenderer": str(documents_renderer),
    }
    write_evidence(output_dir, evidence)
    return evidence


def capability_payload(
    platform_name: str,
    capability: WordCapability,
    plan: RenderPlan,
    documents_renderer: Path | None,
    work_dir: Path | None = None,
) -> dict:
    return {
        "Renderer": plan.renderer,
        "Backend": plan.backend,
        "Platform": platform_name,
        "WordPdfExport": capability.pdf_export_available
        if capability.pdf_export_available is not None
        else capability.available,
        "WordPngRender": capability.available,
        "WordVersion": capability.version,
        "PdfToPpmPath": capability.converter_path,
        "Reason": capability.reason,
        "ReasonCode": capability.reason_code,
        "FallbackReason": plan.fallback_reason,
        "DocumentsRenderer": str(documents_renderer) if documents_renderer else None,
        "WorkDir": str(work_dir) if work_dir else None,
    }


def render(
    source_path: Path,
    output_dir: Path,
    dpi: int,
    emit_pdf: bool,
    platform_name: str,
    script_dir: Path,
    documents_renderer: Path | None,
    documents_python: str,
    capability: WordCapability,
    plan: RenderPlan,
    work_dir: Path | None = None,
    fallback_policy: str = "auto",
    session: Path | None = None,
    direct_lo: bool = False,
) -> dict:
    if not source_path.is_file():
        raise RenderError(f"Input DOCX does not exist: {source_path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    if fallback_policy not in {"auto", "allow", "deny"}:
        raise RenderError(f"Unsupported fallback policy: {fallback_policy}")

    word_attempt_error = None
    reason_code = capability.reason_code
    if plan.renderer != "word" and not direct_lo:
        remember_failure(session, reason_code or "WORD_UNAVAILABLE")

    if plan.renderer != "word" and fallback_policy == "deny":
        detail = plan.fallback_reason or "Word rendering was not selected."
        raise policy_error("WORD_RENDER_BLOCKED", f"LibreOffice fallback is denied. [{reason_code}] {detail}")

    if plan.renderer == "word":
        try:
            with tempfile.TemporaryDirectory(dir=output_dir) as scratch:
                if plan.backend == WINDOWS_BACKEND:
                    evidence = run_windows_word(script_dir, source_path, Path(scratch), dpi, emit_pdf, work_dir)
                    evidence.update(Backend=WINDOWS_BACKEND, Platform=platform_name, WordAttemptError=None)
                else:
                    evidence = run_macos_word(capability, source_path, Path(scratch), dpi, emit_pdf, work_dir)
                publish_pages(evidence, output_dir, emit_pdf)
                return evidence
        except RenderError as error:
            word_attempt_error = str(error)
            reason_code = failure_code(word_attempt_error)
            remember_failure(session, reason_code)
            if fallback_policy == "deny":
                raise policy_error(
                    "WORD_RENDER_BLOCKED",
                    f"Word render failed and LibreOffice fallback is denied. [{reason_code}] {word_attempt_error}",
                ) from error
            plan = RenderPlan(
                renderer="libreoffice",
                backend=LIBREOFFICE_BACKEND,
                fallback_reason=f"Word render failed ({reason_code}).",
            )

    if documents_renderer is None:
        detail = plan.fallback_reason or ""
        if word_attempt_error:
            detail += f" Word attempt: {word_attempt_error}"
        raise policy_error("DOCUMENTS_UNAVAILABLE", f"{detail} Documents render_docx.py not found.")

    try:
        result = run_documents_fallback(
            documents_renderer, documents_python, source_path, output_dir, dpi, emit_pdf,
            platform_name, plan.fallback_reason, word_attempt_error,
        )
        result["ReasonCode"] = reason_code
        return result
    except RenderError as error:
        reason = f"[{reason_code}] {word_attempt_error or plan.fallback_reason} " if reason_code else ""
        raise policy_error("LIBREOFFICE_FAILED", f"{reason}{error}") from error


RENDERERS = ("auto", "word", "libreoffice")


def save_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(value, stream)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_preference(path: Path) -> str:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        return "auto"
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise policy_error("PREFERENCE_INVALID", "Cannot read saved preference. Select a mode or reset it.") from exc
    if not isinstance(data, dict) or data.get("version") != 1 or data.get("renderer") not in RENDERERS:
        raise policy_error("PREFERENCE_INVALID", "Select a renderer explicitly or reset the saved preference.")
    return data["renderer"]


def remember_failure(session: Path | None, code: str) -> None:
    if session:
        save_json(session, {"platform": sys.platform, "failure": code})


def session_capability(session: Path | None, work_dir: Path, checking: bool) -> WordCapability:
    """Persist only the outcome, never a trusted executable path or document details."""
    platform = sys.platform
    backend = WINDOWS_BACKEND if is_windows(platform) else MACOS_BACKEND
    if os.environ.get("CI", "").casefold() in {"true", "1", "yes"} or (
        is_windows(platform) and os.environ.get("SESSIONNAME", "").casefold() == "services"
    ):
        return WordCapability(False, backend, None, None, "Word automation disabled outside interactive use.",
                              reason_code="NON_INTERACTIVE")
    if not is_windows(platform) and not is_macos(platform):
        return detect_word_capability(platform, Path(__file__).parent, work_dir)
    state = {}
    if session and session.exists():
        state = json.loads(session.read_text(encoding="utf-8"))
        if (not isinstance(state, dict) or state.get("platform") != platform or
                not (state.get("verified") is True or
                     (isinstance(state.get("failure"), str) and state["failure"]))):
            raise policy_error("SESSION_INVALID", "Use a fresh session directory for this task.")
        if state.get("failure"):
            return WordCapability(False, backend, None, None,
                                  f"Previous Word failure in this task ({state['failure']}).",
                                  reason_code=state["failure"])
    if work_dir.exists() and not work_dir.is_dir():
        return WordCapability(False, backend, None, None, "The Word work root is not a directory.",
                              reason_code="WORK_DIR_UNAVAILABLE")
    if checking and not state.get("verified"):
        cap = detect_word_capability(platform, Path(__file__).resolve().parent, work_dir)
        if cap.available and session:
            save_json(session, {"platform": platform, "verified": True, "version": cap.version})
        return cap
    # On actual jobs the first real DOCX export is the probe. No blank document.
    converter = find_executable("pdftoppm", os.environ.get("PDFTOPPM_PATH") if is_macos(platform) else None)
    if not converter:
        return WordCapability(False, backend, None, None, "pdftoppm was not found.",
                              reason_code="PDF_CONVERTER_UNAVAILABLE")
    if is_macos(platform) and not find_executable("osascript"):
        return WordCapability(False, backend, None, converter, "osascript was not found.",
                              reason_code="WORD_UNAVAILABLE")
    return WordCapability(True, backend, state.get("version"), converter)


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render DOCX to page PNGs with Word first and Documents/LibreOffice fallback."
    )
    parser.add_argument("input_path", nargs="?", help="DOCX file to render.")
    parser.add_argument("--output-dir", help="Directory for page PNGs and render-evidence.json.")
    parser.add_argument("--dpi", type=int, default=180, help="PNG resolution (72-600, default: 180).")
    parser.add_argument("--emit-pdf", action="store_true", help="Keep the intermediate PDF.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check-only", action="store_true", help="Test Word with one blank PDF if no session result exists.")
    modes.add_argument("--set-preference", choices=RENDERERS, help="Remember a mode without launching Office.")
    modes.add_argument("--get-preference", action="store_true", help="Read the saved mode without launching Office.")
    parser.add_argument("--renderer", choices=RENDERERS, help="auto prefers Word, word requires it, libreoffice skips it.")
    parser.add_argument("--session-dir", help="Fresh private QA folder shared by all calls in one task.")
    parser.add_argument("--structure-report", help="Check a UI manual audit report against this DOCX before rendering.")
    parser.add_argument(
        "--work-dir",
        help="Optional persistent directory that Word alone may use for probes and temporary document copies.",
    )
    parser.add_argument(
        "--fallback-policy",
        choices=("auto", "allow", "deny"),
        default="auto",
        help="LibreOffice behavior after Word is unavailable or fails (default: auto).",
    )
    parser.add_argument(
        "--documents-renderer",
        help="Explicit path to Documents' unmodified render_docx.py (or set DOCUMENTS_RENDER_DOCX).",
    )
    parser.add_argument(
        "--documents-python",
        default=sys.executable,
        help="Python interpreter used only for Documents' renderer (default: current interpreter).",
    )
    args = parser.parse_args(argv)
    if args.set_preference or args.get_preference:
        if args.input_path or args.renderer or args.structure_report:
            parser.error("preference management is a separate command")
    elif not args.check_only and not args.input_path:
        parser.error("input_path is required unless --check-only is used.")
    if args.check_only and (args.input_path or args.structure_report):
        parser.error("--check-only does not accept a document or an audit")
    if not 72 <= args.dpi <= 600:
        parser.error("--dpi must be between 72 and 600.")
    return args


def run_job(args: argparse.Namespace) -> dict:
    work_dir = word_work_dir(Path(args.work_dir) if args.work_dir else None)
    preference_file = work_dir / "word-render-preference.json"
    if args.set_preference:
        save_json(preference_file, {"version": 1, "renderer": args.set_preference})
    mode = args.renderer or read_preference(preference_file)
    if args.get_preference or args.set_preference:
        return {"Preference": mode}
    direct = mode == "libreoffice"
    strict = mode == "word" or args.fallback_policy == "deny"
    if direct and strict:
        raise policy_error("WORD_RENDER_BLOCKED", "LibreOffice conflicts with a Word-only policy.")
    if not args.check_only:
        source = Path(args.input_path).expanduser().resolve()
        digest = validate_input(source, args.structure_report)
        output = Path(args.output_dir).expanduser().resolve() if args.output_dir else source.with_suffix("")
        output.mkdir(parents=True, exist_ok=True)
    documents = resolve_documents_renderer(args.documents_renderer)
    session = Path(args.session_dir).expanduser().resolve() / "word-session.json" if args.session_dir else None
    with exclusive_directory(session.parent / ".word-session-lock") if session else nullcontext():
        if direct:
            capability = WordCapability(False, "skipped", None, None)
            plan = RenderPlan("libreoffice", LIBREOFFICE_BACKEND)
        else:
            capability = session_capability(session, work_dir, args.check_only)
            plan = choose_renderer(sys.platform, capability, documents)
        if args.check_only:
            report = capability_payload(sys.platform, capability, plan, documents, work_dir)
            report["Preference"] = mode
            if direct:
                report.update(WordPdfExport=None, WordPngRender=None)
            elif not capability.available:
                remember_failure(session, capability.reason_code or "WORD_UNAVAILABLE")
            if not capability.available and (strict or documents is None):
                report.update(Renderer=None, Backend=None, Blocked=True)
            report["DocumentsLocated"] = documents is not None
            return report
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            evidence = render(
                source_path=source, output_dir=Path(tmp), dpi=args.dpi, emit_pdf=args.emit_pdf,
                platform_name=sys.platform, script_dir=Path(__file__).resolve().parent,
                documents_renderer=documents, documents_python=args.documents_python,
                capability=capability, plan=plan, work_dir=work_dir,
                fallback_policy="deny" if strict else args.fallback_policy,
                session=session, direct_lo=direct,
            )
            if digest != sha256(source) or digest != evidence["SourceSha256"]:
                raise policy_error("SOURCE_CHANGED", "Source changed during the render.")
            pages = require_pages(Path(tmp))
            if len(pages) != evidence["PageCount"]:
                raise RenderError("Page count mismatch.")
            evidence["Pages"] = [str(p) for p in pages]
            publish_pages(evidence, output, args.emit_pdf)
        if evidence["Renderer"] == "word" and session:
            save_json(session, {"platform": sys.platform, "verified": True, "version": evidence.get("WordVersion")})
        evidence["Preference"] = mode
        evidence["Structure"] = "package+audit" if args.structure_report else "package"
        write_evidence(output, evidence)
        return evidence


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    try:
        evidence = run_job(args)
    except (OSError, RenderError, ValueError) as error:
        print(f"render_docx.py: {error}", file=sys.stderr)
        return 1
    print(json.dumps(evidence, ensure_ascii=True))
    return 1 if evidence.get("Blocked") else 0


if __name__ == "__main__":
    raise SystemExit(main())
