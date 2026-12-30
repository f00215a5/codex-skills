---
name: word-render
description: Render DOCX with Microsoft Word first on interactive Windows and macOS, then Documents/LibreOffice if necessary. Use for native Word fidelity, renderer preferences, evidence and page inspection.
---

# Word Render

Use Documents for DOCX authoring, its structural checks and visual review. Keep the installed Documents package unchanged. Use its bundled Python and the entry point below.

## Render a document

1. Finish applicable structure checks before starting Office. For a UI manual use the manual's policy wrapper and current audit report. A corrupt package or failed/stale audit stops both engines.
2. Choose a **new QA session directory per task**, outside the deliverable. Reuse that session for glyphs, samples, revisions and final pages. Use a different output directory per artifact. Keep the Word work root stable. Run the first necessary DOCX directly. Each export checks Word itself. Skip a separate blank-document test during ordinary rendering.

```text
<bundled-python> "<skill>/scripts/render_docx.py" "<input.docx>" --session-dir "<qa>/session" --output-dir "<qa>/final" --emit-pdf
```

3. Inspect the actual `render-evidence.json`, source hash, renderer, version when available, page count and **every listed PNG at 100%**. Check clipping, tables, pagination, labels and glyphs. Rerun affected checks with the final engine if it changes. Follow Documents for subsequent edits and delivery. Do not deliver internal QA files unless requested.
4. Report the actual renderer and any failure in chat. Only successful `Renderer: word` evidence verifies native Word output. A successful LibreOffice fallback verifies its own layout. If neither succeeds, report the limitation and leave visual QA incomplete.

## Selection and permissions

- Default `auto` on **both Windows and macOS** tries Word first, then Documents/LibreOffice on failure. Word requires an interactive desktop and pdftoppm. Use `--renderer libreoffice` for unattended jobs, services or CI. Linux uses Documents automatically.
- A task-specific `--renderer auto|word|libreoffice` overrides the saved preference. `word` requires Word. `libreoffice` skips Word entirely, including checks. Existing `--fallback-policy deny` always bars LibreOffice. `allow` permits fallback without forcing it.
- Only on an explicit request to remember a choice, use `--set-preference auto|word|libreoffice`. Use `--get-preference` to read it. These commands never launch Office. The preference is stored under `--work-dir` (default `~/.codex/tmp/word-render`, or `WORD_RENDER_TEMP_DIR`). It contains no file names, access grants or credentials.
- After a Word failure or denied permission, reuse the session. Do not retry by changing directories. If the user corrects the problem and asks to retry, start a new session. The next independent task checks Word again.
- On macOS keep the Word work directory fixed. Each process stages its own DOCX and PDF directly in that folder. Use separate session and output directories for concurrent tasks. Preserve existing files if a name is already in use.
- On macOS distinguish Automation permission to control Word, file access, and Office activation. A generic denial alone cannot identify the cause. Do not expand permissions or install tools, fonts or Office automatically.
- For a standalone environment query only, run `--check-only --session-dir "<qa>/session"`. It may trigger one blank PDF export and reuses a prior result. A proposed LibreOffice route and `DocumentsLocated` do not prove a successful conversion. Check for `Blocked` and the exit status.
- If Documents discovery fails, pass its unmodified `--documents-renderer <path>` (or `DOCUMENTS_RENDER_DOCX`) and optionally `--documents-python <path>`. Use the Python entry point on Windows too. The PowerShell file is an internal adapter.
