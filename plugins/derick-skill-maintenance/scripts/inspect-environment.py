"""Read-only, bounded discovery for the two maintenance skills. No network."""
import argparse
import importlib.util
import json
import locale
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
try:
    import tomllib
except ImportError:
    tomllib = None

ID = re.compile(r"[A-Za-z0-9_.-]{1,120}")
def label(value):
    return value if isinstance(value,str) and ID.fullmatch(value) else None

def git(path, *args):
    if not shutil.which("git"):
        return ""
    try:
        proc=subprocess.run(["git","-C",str(path),*args],capture_output=True,
                            timeout=4,encoding="utf-8",errors="replace")
        return proc.stdout.strip() if proc.returncode==0 else ""
    except (OSError,subprocess.TimeoutExpired):
        return ""

def owner(raw):
    match=re.fullmatch(r"(?:git@github(?:\.com|-[\w.-]+)?:|https://github\.com/|ssh://git@github\.com/)([\w-]+)/([\w.-]+)/?",raw or "",re.I)
    return match[1] if match else None

def usable(path):
    return isinstance(path,str) and path and "://" not in path and not re.search(
        r"[\x00-\x1f]|(?:token|password|secret)\s*[:=]",path,re.I)

def inventory(base, extra, repos):
    out={"profile_exists":(base/"derick-skill-maintenance/profile.yaml").is_file(),
         "locale_hint":locale.getlocale()[0],
         "tools":{k:bool(shutil.which(k)) for k in ("git","gh","codex")},
         "python":sys.version.split()[0],
         "PyYAML":bool(importlib.util.find_spec("yaml")),
         "skill_roots":[],"linked_skills":{},"marketplaces":[],
         "repositories":[],"unknown":[]}
    roots=[base/"skills"]
    if base.resolve()==(Path.home()/".codex").resolve():
        roots.append(Path.home()/".agents/skills")
    roots.extend(extra)
    for path in dict.fromkeys(roots):
        if not path.is_dir():
            continue
        try:
            count=0
            for d in path.iterdir():
                if not label(d.name) or d.name.startswith(".") or not (d/"SKILL.md").is_file():
                    continue
                count+=1
                if d.is_symlink() or getattr(d,"is_junction",lambda:False)() or d.resolve()!=path.resolve()/d.name:
                    out["linked_skills"].setdefault(d.name,[]).append(str(d.resolve()))
            out["skill_roots"].append({"path":str(path),"direct_skill_count":count})
        except OSError:
            out["unknown"].append("skill root unavailable")
    config=base/"config.toml"
    sources={}
    if config.is_file() and tomllib is not None:
        try:
            settings=tomllib.loads(config.read_text(encoding="utf-8-sig"))
            sources=settings.get("marketplaces",{})
        except (OSError,ValueError):
            out["unknown"].append("config unavailable")
    else:
        out["unknown"].append("no config.toml or no tomllib")
    if not isinstance(sources,dict):
        sources={}
        out["unknown"].append("invalid marketplace table")
    for key,row in sources.items():
        if not label(key) or not isinstance(row,dict):
            continue
        src=row.get("source")
        typ=label(row.get("source_type"))
        ref=row.get("ref")
        item={"id":key,"type":typ,"owner_hint":owner(src) if isinstance(src,str) else None,
              "ref":ref if isinstance(ref,str) and re.fullmatch(r"[\w./-]{1,160}",ref) else None}
        if typ=="local" and usable(src) and Path(src).is_absolute():
            item["local_source"]=src
        out["marketplaces"].append(item)
    seen = set()
    for repo in repos:
        try:
            repo = repo.resolve()
            if repo in seen or not repo.is_dir():
                continue
            seen.add(repo)
            if (base / "plugins/cache").resolve() in (repo, *repo.parents):
                continue
            idx=repo/".agents/plugins/marketplace.json"
            manifest=repo/".codex-plugin/plugin.json"
            if not (idx.is_file() or manifest.is_file()):
                continue
            names = {}
            for key, file in (("marketplace", idx), ("plugin", manifest)):
                if not file.is_file():
                    continue
                try:
                    data = json.loads(file.read_text(encoding="utf-8-sig"))
                    name = label(data.get("name")) if isinstance(data, dict) else None
                    if not name:
                        raise ValueError("invalid name")
                    names[key] = name
                except (OSError, ValueError, RecursionError):
                    out["unknown"].append("cannot read candidate " + key)
            if not names:
                continue
            # A nested folder must not inherit an unrelated parent repository.
            root = git(repo,"rev-parse","--show-toplevel") if (repo/".git").exists() else ""
            is_root = bool(root) and Path(root).resolve()==repo
            remote=git(repo,"config","--local","--get","remote.origin.url") if is_root else ""
            branch=git(repo,"symbolic-ref","--short","refs/remotes/origin/HEAD") if is_root else ""
            out["repositories"].append({"path":str(repo),"marketplace":names.get("marketplace"),
                "plugin":names.get("plugin"),
                "owner_hint":owner(remote),"default_ref_hint":branch[7:] if branch.startswith("origin/") else None,
                "git_root":is_root})
        except (OSError,ValueError,RuntimeError):
            out["unknown"].append("cannot inspect local source")
    return out

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-root",action="append",type=Path,default=[])
    parser.add_argument("--repo",action="append",type=Path,default=[])
    args=parser.parse_args()
    home=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").expanduser().absolute()
    print(json.dumps(inventory(home,args.skill_root,args.repo),ensure_ascii=False,indent=2))
