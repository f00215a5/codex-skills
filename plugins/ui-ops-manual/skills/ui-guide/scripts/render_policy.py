#!/usr/bin/env python3
"""Apply UI-manual fallback preferences and gate Word Render on structural evidence.

The file deliberately stores only an allow/deny fallback policy.  It never
records document paths, repository URLs, account details, or font selections.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence


POLICY_FILE_NAME = "ui-ops-manual-render-policy.json"
SCHEMA_VERSION = 1
ALLOWED_POLICIES = {"allow", "deny"}


def policy_path(work_root: Path) -> Path:
    return work_root.expanduser().resolve() / POLICY_FILE_NAME


def ask_response() -> dict[str, str]:
    return {"mode": "ask"}


def read_policy(work_root: Path) -> dict[str, str]:
    """A new installation prefers Word. Never erase a possibly damaged deny."""

    path = policy_path(work_root)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"mode": "default", "fallbackPolicy": "auto"}
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ask_response()

    if (
        not isinstance(payload, dict)
        or payload.get("schemaVersion") != SCHEMA_VERSION
        or payload.get("scope") != "ui-ops-manual"
        or not isinstance(payload.get("fallbackPolicy"), str)
        or payload.get("fallbackPolicy") not in ALLOWED_POLICIES
    ):
        return ask_response()
    return {"mode": "remember", "fallbackPolicy": payload["fallbackPolicy"]}


def save_policy(work_root: Path, fallback_policy: str) -> dict[str, str]:
    if fallback_policy not in ALLOWED_POLICIES:
        raise ValueError(f"Unsupported fallback policy: {fallback_policy}")

    path = policy_path(work_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    payload = {
        "schemaVersion": SCHEMA_VERSION,
        "scope": "ui-ops-manual",
        "fallbackPolicy": fallback_policy,
    }
    temporary_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_path, path)
    return {"mode": "remember", "fallbackPolicy": fallback_policy}


def reset_policy(work_root: Path) -> dict[str, str]:
    try:
        policy_path(work_root).unlink(missing_ok=True)
    except OSError as error:
        raise RuntimeError(f"Cannot reset UI manual render policy: {error}") from error
    return read_policy(work_root)


def render_manual(args: argparse.Namespace, work_root: Path) -> int:
    """Keep policy, audit and task identity on every rendering call."""
    import subprocess

    policy = read_policy(work_root)
    if policy["mode"] == "ask":
        raise ValueError("Unreadable UI policy. Confirm or reset it before rendering.")
    renderer = Path(args.word_render).expanduser().resolve(strict=True)
    source = Path(args.docx).expanduser().resolve(strict=True)
    output = Path(args.output_dir).expanduser().resolve()
    options = [sys.executable, "-X", "utf8", str(renderer), str(source), "--output-dir", str(output),
               "--work-dir", str(work_root.expanduser().resolve()),
               "--session-dir", args.session_dir, "--fallback-policy", policy["fallbackPolicy"]]
    if args.renderer:
        options.extend(["--renderer", args.renderer])
    if args.emit_pdf:
        options.append("--emit-pdf")
    if args.stage in ("sample", "manual"):
        if not args.structure_report:
            raise ValueError("Final manual requires an audit_delivery.py --output report.")
        report = Path(args.structure_report).expanduser().resolve(strict=True)
        data = json.loads(report.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or not isinstance(data.get("package"), dict):
            raise ValueError("Missing DOCX package audit.")
        package = data["package"]
        if package.get("status") != "pass" or not isinstance(package.get("media"), list):
            raise ValueError("Review package media before rendering.")
        images = data.get("image_evidence")
        if package["media"] and (not isinstance(images, dict) or images.get("status") != "pass"):
            raise ValueError("Manual media require verified --image-evidence before rendering.")
        options.extend(["--structure-report", str(report)])
    elif args.structure_report:
        raise ValueError("Use stage manual when supplying a final audit.")
    from render_receipt import environment, freeze, verify
    settings = Path(args.settings).expanduser().resolve(strict=True)
    environment(settings)
    if args.stage != "glyph":
        from render_receipt import sha
        if (data.get("schema_version") != 1 or data.get("mechanical_status") not in ("pass", "manual_review")
                or not isinstance(data.get("docx"), dict) or data["docx"].get("sha256") != sha(source)):
            raise ValueError("stale or failed structure audit")
    if args.reuse:
        if args.stage == "glyph":
            raise ValueError("Only audited exports can be reused")
        receipt = output / "render-receipt.json"
        saved = json.loads(receipt.read_text(encoding="utf-8-sig"))
        if not isinstance(saved, dict):
            raise ValueError("invalid receipt")
        selected = args.renderer
        if selected is None:
            pref = work_root / "word-render-preference.json"
            selected = json.loads(pref.read_text(encoding="utf-8-sig"))["renderer"] if pref.exists() else "auto"
            if selected not in ("auto", "word", "libreoffice"):
                raise ValueError("Unreadable renderer preference")
        if (selected == "word" or policy["fallbackPolicy"] == "deny") and saved.get("renderer") != "word":
            raise ValueError("Word-only policy forbids this export")
        if selected == "libreoffice" and saved.get("renderer") != "libreoffice":
            raise ValueError("Different renderer required")
        pages = verify(source, receipt, settings, args.stage)
        print(json.dumps({"reused": True, "page_count": len(pages), "visual": "not_performed"}))
        return 0
    if output.exists() and any(output.iterdir()):
        raise ValueError("Use a fresh output directory or explicitly request --reuse.")
    options.extend(["--dpi", "180"])
    status = subprocess.run(options, check=False).returncode
    if status == 0:
        freeze(source, output, settings, args.stage, 180)
    return status


def parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Render a UI manual or manage the manual's Word fallback policy."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("get", "reset"):
        command = subparsers.add_parser(name)
        command.add_argument("--work-root", required=True)
    set_command = subparsers.add_parser("set")
    set_command.add_argument("--work-root", required=True)
    set_command.add_argument("--fallback-policy", choices=sorted(ALLOWED_POLICIES), required=True)
    render = subparsers.add_parser("render", help="Run the session-aware Word Render entry point.")
    for option in ("work-root", "session-dir", "word-render", "docx", "output-dir"):
        render.add_argument("--" + option, required=True)
    render.add_argument("--stage", choices=("glyph", "sample", "manual"), default="manual")
    render.add_argument("--renderer", choices=("auto", "word", "libreoffice"))
    render.add_argument("--settings", required=True, help="Task render settings JSON.")
    render.add_argument("--reuse", action="store_true", help="Verify existing output and exit without exporting.")
    render.add_argument("--structure-report")
    render.add_argument("--emit-pdf", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv if argv is not None else sys.argv[1:])
    work_root = Path(args.work_root)
    try:
        if args.command == "render":
            return render_manual(args, work_root)
        if args.command == "get":
            response = read_policy(work_root)
        elif args.command == "set":
            response = save_policy(work_root, args.fallback_policy)
        else:
            response = reset_policy(work_root)
    except (OSError, ValueError, RuntimeError, SyntaxError, TypeError, KeyError) as error:
        print(f"render_policy.py: {error}", file=sys.stderr)
        return 1
    print(json.dumps(response, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
