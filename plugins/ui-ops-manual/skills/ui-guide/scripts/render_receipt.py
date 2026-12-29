"""Freeze a renderer export once. Recheck bytes, never infer a visual verdict."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Mapping

from PIL import Image


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def environment(settings):
    data = json.loads(settings.read_text(encoding="utf-8-sig"))
    for name in ("fonts", "layout", "rendererVersion"):
        if not isinstance(data, dict) or not isinstance(data.get(name), str) or not data[name].strip():
            raise ValueError("render_settings_invalid")
    fontconfig = os.getenv("FONTCONFIG_FILE")
    return {"settings": sha(settings), "fontconfig": sha(fontconfig) if fontconfig else None}


def inspect_export(docx, evidence):
    meta = json.loads(evidence.read_text(encoding="utf-8-sig"))
    if not isinstance(meta, dict) or meta.get("Renderer") not in ("word", "libreoffice"):
        raise ValueError("render_engine_invalid")
    digest = sha(docx)
    if str(meta.get("SourceSha256")).lower() != digest:
        raise ValueError("render_source_changed")
    count, names = meta.get("PageCount"), meta.get("Pages")
    if type(count) is not int or count < 1 or not isinstance(names, list) or len(names) != count:
        raise ValueError("render_count_invalid")
    pages = []
    for index, name in enumerate(names, 1):
        path = (evidence.parent / name).resolve(strict=True)
        # Poppler pads page numbers when exporting a document with ten or more pages.
        if (path.parent != evidence.parent or not path.is_file()
                or not re.fullmatch(rf"page-0*{index}\.png", path.name)):
            raise ValueError("render_page_sequence_invalid")
        with Image.open(path) as png:
            if png.format != "PNG":
                raise ValueError("render_page_not_png")
            png.verify()
        pages.append({"path": path.name, "sha256": sha(path)})
    if set(evidence.parent.glob("page-*.png")) != {evidence.parent / p["path"] for p in pages}:
        raise ValueError("render_page_set_invalid")
    return {"source": digest, "export": sha(evidence), "renderer": meta["Renderer"],
            "version": meta.get("WordVersion") or meta.get("LibreOfficeVersion"),
            "backend": meta.get("Backend"), "pages": pages}


def freeze(docx, folder, settings, stage, dpi):
    folder = folder.resolve()
    receipt = inspect_export(docx, folder / "render-evidence.json")
    receipt.update(environment(settings), stage=stage, dpi=dpi, schema_version=1)
    with (folder / "render-receipt.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, ensure_ascii=False, indent=2)


def verify(docx, receipt_file, settings, stage="manual", dpi=180):
    receipt_file = receipt_file.resolve(strict=True)
    saved = json.loads(receipt_file.read_text(encoding="utf-8-sig"))
    current = inspect_export(docx, receipt_file.parent / "render-evidence.json")
    current.update(environment(settings), stage=stage, dpi=dpi, schema_version=1)
    if saved != current:
        raise ValueError("render_receipt_stale")
    return {receipt_file.parent / item["path"]: item["sha256"] for item in current["pages"]}


def review_error(review, base, docx, files):
    """Both the independent page list and visual evidence must cover this export."""
    try:
        supports = {}
        actual = []
        for entry in files:
            if not isinstance(entry, Mapping):
                return "render_entry_invalid"
            path = (base / entry["path"]).resolve(strict=True)
            if entry.get("kind") == "support":
                supports[path] = str(entry.get("sha256")).lower()
            if entry.get("kind") == "page":
                actual.append((path, str(entry.get("sha256")).lower()))
        receipt = (base / review["render_receipt"]).resolve(strict=True)
        settings = (base / review["render_settings"]).resolve(strict=True)
        if any(supports.get(p) != sha(p) for p in (receipt, settings)):
            return "render_support_unbound"
        expected = verify(docx, receipt, settings)
        if len(actual) != len(expected) or dict(actual) != expected:
            return "render_page_coverage_mismatch"
        visual = review["checks"]["visual"]["evidence"]
        if not isinstance(visual, list) or not expected.keys() <= {(base / s).resolve() for s in visual}:
            return "render_visual_coverage_mismatch"
    except (OSError, TypeError, KeyError, ValueError, RuntimeError, AttributeError,
            SyntaxError, Image.DecompressionBombError):
        return "render_evidence_missing_or_stale"
    return None
