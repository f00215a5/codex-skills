"""Generate the Claude catalog and manifests from the opt-in Codex plugins.

Run without arguments to sync, or with --check to report drift without writing.
Only add a plugin here after checking its runtime and packaged skill on Claude.
"""
import argparse
import json
from pathlib import Path
import re
import sys


PLUGINS = {
    "slides-generate": "slides-generate",
    "ui-ops-manual-lite": "ui-guide-lite",
}
RELEASE = re.compile(
    r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
    r"(?:-[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*)?(?:\+[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*)?"
)
CATALOG = Path(".claude-plugin/marketplace.json")
MANIFEST = Path(".claude-plugin/plugin.json")


def required(data, key, source):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{source}: missing or invalid {key}")
    return value


def generate(root):
    catalog = json.loads((root / ".agents/plugins/marketplace.json").read_bytes())
    entries = []
    outputs = {}
    for name, skill_name in PLUGINS.items():
        matches = [p for p in catalog["plugins"] if p["name"] == name]
        source = f"./plugins/{name}"
        if len(matches) != 1 or matches[0].get("source") != {"source": "local", "path": source}:
            raise ValueError(f"{name}: expected one local source at {source}")
        plugin = root / source
        path = plugin / ".codex-plugin/plugin.json"
        meta = json.loads(path.read_bytes())
        if meta["name"] != name or meta["skills"].rstrip("/") != "./skills":
            raise ValueError(f"{path}: unexpected name or skills directory")
        skill = plugin / "skills" / skill_name
        entry = skill / "SKILL.md"
        header = re.split(r"(?m)^---[ \t]*$", entry.read_text(encoding="utf-8-sig"), maxsplit=2)
        if (len(header) != 3 or header[0].strip() or
                f"name: {skill_name}" not in header[1].splitlines() or
                not re.search(r"(?m)^description: \S", header[1])):
            raise ValueError(f"{entry}: check skill name and description")
        for folder in ("scripts", "references", "assets"):
            if not any(p.is_file() for p in (skill / folder).glob("*")):
                raise ValueError(f"{skill}: missing {folder}")
        version = required(meta, "version", path)
        if not RELEASE.fullmatch(version):
            raise ValueError(f"{path}: invalid version {version}")
        description = required(meta, "description", path)
        outputs[plugin / MANIFEST] = {
            "name": name,
            "displayName": required(meta["interface"], "displayName", path),
            "version": version,
            "description": description,
            "author": {"name": required(meta["author"], "name", path)},
            "license": "MIT",
        }
        entries.append({"name": name, "source": source, "description": description})
    outputs[root / CATALOG] = {
        "name": "derick-skills",
        "description": required(catalog["interface"], "displayName", "Codex marketplace"),
        "owner": {"name": "Derick"},
        "plugins": entries,
    }
    return outputs


def sync(root, check=False):
    changed = []
    for path, payload in generate(root).items():
        expected = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        if path.is_file() and path.read_text(encoding="utf-8") == expected:
            continue
        changed.append(path.relative_to(root))
        if not check:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(expected.encode("utf-8"))
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail on missing or outdated files.")
    args = parser.parse_args()
    try:
        changes = sync(Path(__file__).resolve().parents[1], args.check)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"Cannot sync marketplaces: {exc}", file=sys.stderr)
        return 1
    for path in changes:
        print("Out of sync:" if args.check else "Updated:", path.as_posix())
    if args.check and changes:
        print("Run python scripts/sync_marketplaces.py", file=sys.stderr)
        return 1
    print(f"Marketplaces in sync ({len(PLUGINS)} Claude plugins).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
