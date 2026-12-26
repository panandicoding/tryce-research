"""Deterministic byte manifest. No import or execution of study files."""
from pathlib import Path
from . import canonical, closed, digest, file, load, load_state, read, require, safe
from .schemas import fields, names, norm, sha, token


def split_identity(split):
    if isinstance(split, str):
        return {norm(token(split, "split"))}
    fields(split, "id sha256", "split", "")
    return {norm(token(split["id"], "split.id")), sha(split["sha256"], "split.sha256")}


@closed
def validate_splits(config):
    fields(config, "dev_split heldout_test_split", "eval config")
    dev = split_identity(config["dev_split"])
    test = split_identity(config["heldout_test_split"])
    require(dev.isdisjoint(test), "Coach and Judge split identifiers or hashes overlap")
    if "ablations" in config:
        names(config["ablations"], "ablations")
    return True


def split_id(split):
    return split if isinstance(split, str) else split["id"]


@closed
def manifest(root, directory):
    base = file(root, directory)
    require(base.is_dir(), "missing source directory")
    rows = []

    def scan(folder):
        for p in folder.iterdir():
            safe(p)
            if p.is_dir():
                if p.name != "__pycache__":
                    scan(p)
            else:
                require(p.is_file(), "unexpected filesystem entry")
                rows.append({"path": p.relative_to(base).as_posix(), "sha256": digest(p.read_bytes())})

    scan(base)
    rows.sort(key=lambda r: r["path"])
    require(rows and len({r["path"].casefold() for r in rows}) == len(rows), "empty or ambiguous source tree")
    return rows


@closed
def inspect_eval(project_dir):
    root = Path(project_dir)
    config = load(root, "eval_harness/config.json")
    validate_splits(config)
    rows = manifest(root, "eval_harness")
    require(any(r["path"].endswith(".py") and r["sha256"] != digest(b"") for r in rows),
            "missing evaluator source")
    require(load(root, "eval_harness/config.json") == config, "configuration changed during inspection")
    return {"files": rows, "sha256": digest(canonical(rows)), "dev_split": config["dev_split"],
            "heldout_test_split": config["heldout_test_split"]}


@closed
def verify_eval_lock(project_dir):
    lock = load(project_dir, "eval_lock.json")
    require(canonical(lock) == canonical(inspect_eval(project_dir)), "eval_harness fingerprint mismatch")
    # A manifest regenerated behind the CLI must not replace an already committed lock.
    state = load_state(project_dir)
    require(state["lock_sha256"] == digest(read(project_dir, "eval_lock.json")), "uncommitted eval lock")
    return lock
