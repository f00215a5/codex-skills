#!/usr/bin/env python3
"""Prepare a private environment or probe an existing isolated runtime offline."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

REQUIREMENTS = ("python-docx", "Pillow")


def default_venv() -> Path:
    if os.environ.get("CLAUDE_PLUGIN_DATA"):
        return Path(os.environ["CLAUDE_PLUGIN_DATA"]).expanduser() / "venv"
    if os.environ.get("CLAUDECODE") == "1":
        home = os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude"
    else:
        home = os.environ.get("CODEX_HOME") or "~/.codex"
    return Path(home).expanduser() / "venvs/ui-ops-manual-lite"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--venv", type=Path, help="Override the host-specific venv directory.")
    mode.add_argument("--use-current", action="store_true",
                      help="Check this isolated runtime without creating a venv or installing packages.")
    parser.add_argument("--python", default=sys.executable, help="Base interpreter for a new venv.")
    return parser.parse_args()


def run(command: list[str]) -> None:
    print("+ " + " ".join(command))
    subprocess.run(command, check=True)


def probe(python: Path) -> bool:
    result = subprocess.run(
        [str(python), "-B", "-c",
         "import docx, PIL; from docx import Document; from PIL import Image, ImageDraw, ImageFont; "
         "print('docx', docx.__version__, 'Pillow', PIL.__version__)"],
        capture_output=True, text=True,
    )
    if result.returncode:
        return False
    print(result.stdout, end="")
    print(f"VENV_PYTHON={python}")
    return True


def main() -> int:
    args = parse_args()
    if args.use_current:
        if probe(Path(sys.executable)):
            return 0
        print("Current runtime cannot load python-docx and Pillow. Nothing installed.", file=sys.stderr)
        return 1

    directory = (args.venv or default_venv()).expanduser().resolve()
    python = directory / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.is_file():
        run([args.python, "-m", "venv", str(directory)])
    if not (directory / "pyvenv.cfg").is_file():
        print(f"Expected a virtual environment at {directory}. Nothing installed.", file=sys.stderr)
        return 1
    if probe(python):
        return 0
    run([str(python), "-m", "pip", "install", "--quiet", *REQUIREMENTS])
    if not probe(python):
        print(f"Cannot load python-docx and Pillow in {directory}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
