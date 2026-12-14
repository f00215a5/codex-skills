"""Validate a private v1 profile. Creation is explicit and exclusive."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

try:
    import yaml
except ImportError:
    yaml = None

CHOICE = ("on_demand", "recommended", "explicit_request")
FLAGS = dict.fromkeys
LOCAL_COMMIT_PREFS = FLAGS(("separate_by_skill", "verify_identity",
                            "descriptive_message"), bool)
SCHEMA = {
    "schema_version": 1,
    "profile": {"name": str, "language": str},
    "workflow": FLAGS(("proposal_before_major_changes", "prefer_question_box",
                       "reuse_confirmed_decisions", "concise_instructions",
                       "prefer_targeted_rework"), bool),
    "local_skill": {
        "ownership": ("personal", "specified"),
        "collaboration": ("primary_skill_led",),
        "prefer_installed_skills": bool, "prefer_shared_references": bool,
        "commit_preferences": LOCAL_COMMIT_PREFS,
        "discovery_roots": list, "repositories": "paths",
        "verification": {"strategy": ("impact_based",), "cross_model": CHOICE}
    },
    "plugin": {
        "repository": str, "marketplace": str, "github_owner": str, "default_branch": str,
        "development": {"isolated_candidate": True, "independent_release_branch": True},
        "verification": {
            "cross_model": CHOICE, "reasoning_levels": CHOICE, "clean_context": True,
            "environment_compatibility": True, "preserve_first_result": True,
            "human_acceptance": ("supported", "required"),
            "models": list, "exclude_models": list, "levels": list
        }
    },
    "git": FLAGS(("baseline_commit", "commit", "push", "pull_request", "merge"),
                 ("explicit_request",)),
    "installation": FLAGS(("verify_file_integrity", "verify_active_version",
                           "preserve_existing_changes"), True)
}


class Invalid(Exception):
    pass


def unique(pairs):
    result = {}
    for k, v in pairs:
        if type(k) is not str or k in result:
            raise Invalid("duplicate or non-text key")
        result[k] = v
    return result


def parse(raw):
    if len(raw) > 65536:
        raise Invalid("file exceeds 64 KiB")
    text = raw.decode("utf-8-sig")
    try:
        return json.loads(text, object_pairs_hook=unique)
    except json.JSONDecodeError:
        if yaml is None:
            raise Invalid("YAML needs PyYAML, or use JSON-form YAML")
    class Loader(yaml.SafeLoader):
        def construct_mapping(self, node, deep=False):
            return unique((self.construct_object(k, deep=True),
                           self.construct_object(v, deep=True)) for k, v in node.value)
    try:
        if any(isinstance(t, (yaml.tokens.AliasToken, yaml.tokens.AnchorToken,
                              yaml.tokens.TagToken)) for t in yaml.scan(text)):
            raise Invalid("use plain YAML without anchors, aliases or tags")
        return yaml.load(text, Loader=Loader)
    except yaml.YAMLError:
        raise Invalid("malformed YAML")


def valid_text(s):
    return (type(s) is str and len(s) <= 2048 and all(c.isprintable() for c in s)
            and not re.search(r"://[^/\s]*@|-----BEGIN |(?:gh[pousr]_|github_pat_|sk-)[\w-]{15,}|(?:token|password|secret)\s*[:=]", s, re.I))


def check(obj, spec, where="root"):
    if isinstance(spec, dict):
        if type(obj) is not dict or not obj.keys() <= spec.keys():
            raise Invalid("expected known fields at " + where)
        for key in obj:
            check(obj[key], spec[key], where + "." + key)
        return
    if spec is str:
        ok = valid_text(obj)
    elif spec is list:
        ok = (type(obj) is list and all(valid_text(x) and x.strip() for x in obj)
              and len({x.strip().casefold() for x in obj}) == len(obj))
    elif spec == "paths":
        ok = (type(obj) is dict and all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", k)
              and valid_text(v) and v.strip() for k, v in obj.items()))
    elif spec is bool:
        ok = type(obj) is bool
    elif isinstance(spec, tuple):
        ok = obj in spec
    else:
        ok = type(obj) is type(spec) and obj == spec
    if not ok:
        raise Invalid("invalid or unsafe value at " + where)


def missing(data, spec=SCHEMA, prefix=""):
    for key, rule in spec.items():
        name = prefix + key
        if key not in data:
            # Earlier complete v1 profiles predate this optional group.
            if name == "local_skill.commit_preferences":
                continue
            yield name
        elif isinstance(rule, dict):
            yield from missing(data[key], rule, name + ".")


def verify(raw, complete=False):
    data = parse(raw)
    check(data, SCHEMA)
    if "schema_version" not in data:
        raise Invalid("missing schema_version")
    v = data.get("plugin", {}).get("verification", {})
    names = lambda key: {s.strip().casefold() for s in v.get(key, [])}
    if names("models") & names("exclude_models"):
        raise Invalid("conflicting model choices")
    if complete:
        fields = list(missing(data))
        if fields:
            raise Invalid("incomplete profile: " + ", ".join(fields))
    return data


def plugin_plan(data, risk=False):
    """Draft only. Never start tests, expose paths, or interpret profile strings."""
    prefs = data.get("plugin", {}).get("verification", {})
    lines = ["建議驗收（未執行）"]
    for key, action in (
        ("cross_model", "固定思考層級，比較不同模型"),
        ("reasoning_levels", "固定模型，比較不同思考層級"),
    ):
        policy = prefs.get(key, "recommended")
        if policy == "recommended" or (risk and policy == "on_demand"):
            lines.append("- 使用相同案例、工具及環境，" + action + "。")
    if prefs.get("human_acceptance", "supported") == "required":
        lines.append("- 必須取得人工驗收結果。")
    else:
        lines.append("- 視需要安排人工驗收。")
    lines.append("- 在乾淨上下文核對一般環境、工具缺失及權限限制，保留首輪結果與未驗項目。")
    return "\n".join(lines)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--complete", action="store_true",
                     help="check field coverage only, never proof of user confirmation")
    cli.add_argument("--plugin-plan", action="store_true",
                     help="read-only plugin verification suggestions, without running tests")
    cli.add_argument("--risk", action="store_true",
                     help="include on-demand comparisons for an identified risk")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--file", type=Path, help="validate another file without saving")
    group.add_argument("--create-from", type=Path, help="validate then create, never replace")
    args = cli.parse_args()
    if args.plugin_plan and args.create_from:
        cli.error("--plugin-plan is read-only")
    if args.risk and not args.plugin_plan:
        cli.error("--risk requires --plugin-plan")
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    target = base / "derick-skill-maintenance" / "profile.yaml"
    src = args.create_from or args.file or target
    try:
        with src.open("rb") as f:
            raw = f.read(65537)
    except FileNotFoundError:
        if not args.plugin_plan or args.file or args.complete or src.is_symlink():
            raise
        raw = b'{"schema_version":1}'
    data = verify(raw, complete=args.complete or bool(args.create_from))
    if args.plugin_plan:
        print(plugin_plan(data, args.risk))
        return
    if args.create_from:
        if target.parent.is_symlink() or getattr(target.parent, "is_junction", lambda: False)():
            raise Invalid("profile directory is a link")
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(target, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            out.write(raw)
        if target.read_bytes() != raw:
            raise Invalid("readback mismatch")
    print("valid schema v1:", target if args.create_from else src)


if __name__ == "__main__":
    try:
        main()
    except (Invalid, OSError, UnicodeError, ValueError, RecursionError) as exc:
        print("ERROR:", str(exc) if isinstance(exc, Invalid) else type(exc).__name__, file=sys.stderr)
        sys.exit(1)
