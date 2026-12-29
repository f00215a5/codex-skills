"""Fail a candidate build on drift in shared requirements or executable helpers."""
import json
import re
from pathlib import Path


def compare(root):
    skills = [root / "plugins" / name / "skills" / skill
              for name, skill in [("ui-ops-manual", "ui-guide"), ("ui-ops-manual-lite", "ui-guide-lite")]]
    full, lite = skills
    errors = []
    catalogs = []
    for skill in skills:
        catalog = json.loads((skill / "references/acceptance-rule-catalog.json").read_text(encoding="utf-8"))
        items = {r["id"]: r.copy() for r in catalog["items"]}
        if len(items) != len(catalog["items"]):
            errors.append("duplicate rule")
        covered = [k for group in catalog["major_checks"] for k in group["atomic_item_ids"]]
        if sorted(covered) != sorted(items):
            errors.append("missing or duplicate roll-up")
        specific = "full-render-all-pages" if skill == full else "lite-readback-render-scope"
        if not items.pop(specific, None):
            errors.append("missing profile rule")
        for name in ("layout-container-centered", "layout-flexible-dimensions"):
            if items[name]["major_check"] != ("visual" if skill == full else "layout_structure"):
                errors.append("incorrect layout scope")
            items[name].pop("major_check")
        defaults = catalog["defaults"].copy()
        defaults.pop("render")
        catalogs.append((items, defaults, catalog["result_contract"]))
        for md in skill.rglob("*.md"):
            text = md.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^)#]+)", text):
                if ":" not in target and "<" not in target and not (md.parent / target).is_file():
                    errors.append(f"{md.name}: missing {target}")
            for line in text.splitlines():
                if 'annotate.py"' in line and " check --image" in line and "--verify-output" in line:
                    errors.append(f"{md.name}: duplicate pixel check")
    if catalogs[0] != catalogs[1]:
        errors.append("shared rule drift")
    def writing_section(skill, filename):
        text = (skill / filename).read_text(encoding="utf-8")
        start = text.index("## 操作文字")
        return text[start:text.index("\n## ", start)].strip()

    for filename in ["SKILL.md", "references/independent-delivery-review.md"]:
        if writing_section(full, filename) != writing_section(lite, filename):
            errors.append(f"writing instructions differ: {filename}")
    shared_files = ["references/manual-writing-standard.md", "scripts/annotate.py",
                    "scripts/annotation_pixels.py", "scripts/evidence.py", "scripts/review_checklist.py",
                    "scripts/content_candidates.py", "scripts/build_docx.py", "tests/writing.tests.py"]
    for path in shared_files:
        if (full / path).read_bytes() != (lite / path).read_bytes():
            errors.append(f"shared file drift: {path}")
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"PASS: {len(catalogs[0][0])} shared rules, profile gates, roll-ups, links, writing instructions and {len(shared_files)} shared files")


if __name__ == "__main__":
    compare(Path(__file__).resolve().parents[1])
