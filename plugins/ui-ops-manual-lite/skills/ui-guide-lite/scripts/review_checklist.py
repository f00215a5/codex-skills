"""Prepare a pending review, or roll up a reviewer's own atomic decisions."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "references" / "acceptance-rule-catalog.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(docx, inventory, base, catalog):
    data = read(inventory)
    files = data["reviewed_files"]
    for item in files:
        path = (base / item["path"]).resolve(strict=True)
        if path == docx or item["kind"] not in {"image", "page", "support"}:
            raise ValueError("Invalid reviewed file")
        item["sha256"] = digest(path)
    items = []
    for rule in catalog["items"]:
        always = rule["applicability"] == "always"
        items.append({"id": rule["id"], "applicable": True if always else None,
                      "applies_when": rule["applies_when"], "status": "pending", "reason": "",
                      "evidence": [], "actual_artifacts": []})
    result = {k: data[k] for k in ("render_receipt", "render_settings", "imageEvidence") if k in data}
    result.update(schema_version=1, builder=data["builder"], reviewer={"id": ""},
                  artifact={"sha256": digest(docx)}, reviewed_files=files, checks={},
                  acceptance={"schema_version": 1, "items": items}, overall="blocked")
    if catalog["plugin"].endswith("-lite"):
        result["render_visual"] = {"status": "not_performed", "reason": "Python content and package review only"}
    return result


def summarize(review, docx, base, catalog):
    """Never infer a reviewer, fill missing decisions, or rebind a modified artifact."""
    if review["artifact"]["sha256"] != digest(docx):
        raise ValueError("Document changed")
    if not review["reviewer"]["id"].strip() or review["reviewer"]["id"].casefold() == review["builder"]["id"].casefold():
        raise ValueError("Independent reviewer required")
    files = {f["path"]: f for f in review["reviewed_files"]}
    if len(files) != len(review["reviewed_files"]):
        raise ValueError("Duplicate evidence")
    for name, item in files.items():
        if digest(base / name) != item["sha256"]:
            raise ValueError("Evidence changed")
    items = {item["id"]: item for item in review["acceptance"]["items"]}
    if len(items) != len(review["acceptance"]["items"]) or set(items) != {r["id"] for r in catalog["items"]}:
        raise ValueError("Missing, duplicate or unexpected decisions")
    for rule in catalog["items"]:
        item = items[rule["id"]]
        if type(item["applicable"]) is not bool or not item["reason"].strip():
            raise ValueError("Complete applicability and justification for " + rule["id"])
        if not item["applicable"]:
            if rule["applicability"] == "always" or item["status"] not in ("na", "not_applicable"):
                raise ValueError("Invalid exemption")
            continue
        if item["status"] not in ("pass", "blocked", "fail", "pending"):
            raise ValueError("Invalid reviewer decision")
        if not set(item["evidence"]) <= files.keys():
            raise ValueError("Unknown evidence")
        if item["status"] == "pass" and not item["evidence"]:
            raise ValueError("Missing evidence")
        if item["status"] == "pass" and not item["actual_artifacts"]:
            scope = item.get("target_scope") or rule["final_output"]["target_scope"]
            item["actual_artifacts"] = [{"path": str(docx), "sha256": review["artifact"]["sha256"], "scope": scope}]
            for name in item["evidence"]:
                if files[name]["kind"] in ("page", "image"):
                    item["actual_artifacts"].append({"path": name, "sha256": files[name]["sha256"], "scope": scope})
    checks = {}
    for group in catalog["major_checks"]:
        subset = [items[k] for k in group["atomic_item_ids"]]
        active = [s for s in subset if s["applicable"]]
        values = {s["status"] for s in active}
        status = "fail" if "fail" in values else ("blocked" if values - {"pass"} else ("pass" if active else "na"))
        checks[group["id"]] = {"status": status, "reason": ", ".join(i["id"] for i in subset),
                               "evidence": sorted({e for i in active for e in i["evidence"]})}
        if not active:
            checks[group["id"]]["not_applicable"] = True
    review["checks"] = checks
    # Only the reviewer may set the final verdict. audit_delivery validates all bindings.
    return review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--inventory", type=Path)
    source.add_argument("--decisions", type=Path)
    parser.add_argument("--docx", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    args = parser.parse_args()
    path = args.inventory or args.decisions
    base = path.resolve().parent
    if args.output.resolve().parent != base:
        parser.error("Write beside input to preserve relative paths")
    try:
        docx = args.docx.resolve(strict=True)
        catalog = read(args.catalog)
        data = (prepare(docx, path, base, catalog) if args.inventory
                else summarize(read(path), docx, base, catalog))
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
    except (KeyError, ValueError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
