"""The permanent record. state/ledger.json is committed and pushed after every change,
so a crashed or repeated run can always tell what was already sent."""
import json, os, subprocess
from .config import ROOT

PATH = ROOT / "state" / "ledger.json"

def load():
    if PATH.exists():
        return json.loads(PATH.read_text(encoding="utf-8"))  # a corrupt file must stop the run
    return {"videos": {}}

def _git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)

def save(data, message="update ledger"):
    PATH.parent.mkdir(exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(PATH)
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    _git("add", "state/ledger.json")
    if _git("diff", "--cached", "--quiet").returncode == 0:
        return
    for args in (("commit", "-m", f"ledger: {message}"), ("pull", "--rebase"), ("push",)):
        p = _git(*args)
        if p.returncode != 0:
            raise RuntimeError(f"cannot persist ledger (git {args[0]}): {p.stderr[-300:]}")
