"""Local pilot evidence. Git writes only to a per-study repository and snapshots only method/."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

from . import canonical, closed, digest, file, now, read, require, write
from .eval_lock import manifest
from .schemas import token

LOG = "experiments.tsv"
REPO = ".method-history"
HEADER = b"timestamp\trun_id\tdecision\tprimary\tgain\tcost\tmethod_sha256\n"


def initialize(root, state):
    write(root, LOG, HEADER)
    state["ledger_sha256"] = digest(HEADER)


def verified(root, state):
    data = read(root, LOG)
    require(digest(data) == state["ledger_sha256"], "ledger mismatch")
    return data


def append(root, state, decision, run_id, *, primary="", gain="", cost="", method=""):
    require(decision in ("KEEP", "DISCARD", "CRASH", "KILLED"), "unknown decision")
    token(run_id, "run id")
    row = "\t".join(map(str, (now(), run_id, decision, primary, gain, cost, method))) + "\n"
    require(row.count("\t") == 6 and row.count("\n") == 1, "invalid ledger row")
    data = verified(root, state) + row.encode()
    write(root, LOG, data)
    state["ledger_sha256"] = digest(data)


def method_digest(root):
    rows = manifest(root, "method")
    for item in rows:
        path = Path(item["path"])
        require(all(not part.startswith(".") for part in path.parts)
                and path.suffix.lower() in {".py", ".json", ".toml", ".yaml", ".yml", ".md", ".txt"}
                and not re.search(r"credential|secret|token\.json|local-compute|local-models", path.name, re.I),
                "method contains unsupported or private files")
        content = read(root, Path("method")/path)
        require(not re.search(rb"(?:sk-|gh[pousr]_|github_pat_|hf_)[A-Za-z0-9_-]{16,}|"
                              rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
                              rb"(?i:bearer\s+[a-z0-9._-]{15,}|(?:api[_-]?key|token|password|secret)"
                              rb"""["']?\s*[:=]\s*["'][^"'\s]{12,}["'])""", content),
                "possible credential in method source")
    return digest(canonical(rows))


@closed
def _git(root, *args):
    repo = file(root, REPO)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_ATTR_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="")
    cmd = [shutil.which("git"), "--git-dir="+str(repo.resolve()), "--work-tree="+str(Path(root).resolve()),
           "-c", "core.hooksPath="+os.devnull, "-c", "core.autocrlf=false", "-c", "core.fsmonitor=false",
           "-c", "user.name=Tryce Harness", "-c", "user.email=harness@localhost", *args]
    subprocess.run(cmd, cwd=root, env=env, check=True, timeout=30, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


def snapshot(root, state, run_id):
    value = method_digest(root)
    if state["incumbent_sha256"] is None:
        file(root, REPO).mkdir()
        _git(root, "init", "-q", "--template=", "-b", "pilot")
    else:
        require(file(root, REPO+"/HEAD").is_file(), "missing pilot repository")
    _git(root, "add", "-A", "--", "method", ":(exclude,glob)**/__pycache__/**")
    _git(root, "commit", "-q", "--allow-empty", "-m", "pilot "+run_id, "--", "method")
    require(method_digest(root) == value, "method changed during snapshot")
    state["incumbent_sha256"] = value


def record_trial(root, state, run, decision):
    candidate = method_digest(root)
    require(run["method_sha256"] == candidate, "method changed before recording")
    if decision["decision"] == "KEEP":
        snapshot(root, state, run["run_id"])
        require(state["incumbent_sha256"] == candidate, "method changed during commit")
    elif candidate != state["incumbent_sha256"]:
        # Preserve the entire rejected tree, including files untracked by git.
        file(root, "method").rename(file(root, "archive/discard-"+uuid4().hex))
        _git(root, "checkout", "HEAD", "--", "method")
        require(method_digest(root) == state["incumbent_sha256"], "rollback mismatch")
    append(root, state, decision["decision"], run["run_id"], primary=run["metrics"]["primary"],
           gain=decision["gain"], cost=decision["cost"], method=candidate)
