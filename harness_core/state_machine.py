"""Local stage transitions. All public mutations re-read state under a single writer lock."""
from datetime import datetime
import getpass
from pathlib import Path
import re
import shutil
import sys
from uuid import uuid4

from . import GateFailure, canonical, closed, digest, file, load, now, read, require, safe, write, writer
from . import gates, ledger, load_state, save_state
from .eval_lock import inspect_eval, split_id, split_identity, verify_eval_lock
from .schemas import ARCHIVED, HUMAN, STAGES, TRACKS, fields, items, norm, number, sha, text, venue

SKELETON = Path(__file__).resolve().parents[1] / "templates" / "project_skeleton"
STATE = "STAGE.json"
TOPIC = "S0_topic.json"
LOCK = "eval_lock.json"
VERIFIED = "results/verified/"
BASE = VERIFIED+"s1_baselines.json"
RECEIPT = VERIFIED+"run_receipt.json"
PILOT = VERIFIED+"s2_pilot.json"
FULL, ABLATION, JUDGE = (VERIFIED+"s3_"+key+".json" for key in ("full", "ablation", "heldout"))
APPROVAL_FILES = {"S0": TOPIC, "S2": PILOT, "S5": "reviews/final_review.json"}
TASKS = (
    "Complete S0_topic.json and literature/anchors.json. Request human S0 approval.",
    "Reproduce external baselines. Inspect the evaluator and lock it after validation.",
    "Edit method/ only. Compare on the development split. Submit one verified receipt per round.",
    "Keep method/ frozen. Complete the matrix and ablations. Submit one paired Judge bundle including every external baseline.",
    "Render verified tables, write the manuscript and run audit-paper before transition.",
    "Run a cross-family review, resolve defects, re-audit changes and request human S5 approval.",
)


def _note(value):
    text(value, "note", high=500)
    require(not re.search(r"(?i)bearer\s|(?:api[_-]?key|token|password|secret)\s*[:=]|"
                          r"(?:sk-|gh[pousr]_|github_pat_)[\w-]{12,}", value), "possible credential in note")
    return value


def _time(value):
    require(datetime.fromisoformat(value).tzinfo is not None, "invalid timestamp")


@closed
def init_project(root, track="mainstream_app", venue_name="ACL"):
    require(track in TRACKS, "unknown track")
    venue(venue_name)
    root = safe(Path(root).absolute())
    root.mkdir(parents=True, exist_ok=True)
    require(not any(root.iterdir()), "init requires an empty directory")
    shutil.copytree(SKELETON, root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    for d in ("literature", "method", "archive", VERIFIED, "results/_smoke_only", "paper/tables",
              "paper/figures", "reviews", "exports"):
        file(root, d).mkdir(parents=True, exist_ok=True)
    write(root, "literature/anchors.json", [])
    for f in ("paper/main.tex", "paper/refs.bib", "method/__init__.py"):
        write(root, f, b"")
    state, topic = load(root, STATE), load(root, TOPIC)
    state.update(track=track, venue=venue_name)
    topic.update(track=track, target_venue=venue_name)
    if track == "pure_theory":
        topic["contribution_type"] = "theory"
        for key in ("planned_models", "planned_benchmarks", "external_baselines", "kill_criteria"):
            del topic[key]
    write(root, TOPIC, topic)
    ledger.initialize(root, state)
    save_state(root, state)
    return _summary(state)


def _summary(state):
    result = {"current_stage": state["current_stage"], "track": state["track"], "rounds": state["rounds"]}
    if state["track"] == "legacy_sandbox":
        result["publication"] = "NON_PUBLISHABLE"
    return result


@closed
def _state(root):
    s = load_state(root)
    s.setdefault("cloud_matrix", {})
    s.setdefault("audit_sha256", None)
    s.setdefault("bibliography_sha256", None)
    s.setdefault("reviews", [])
    require(type(s["cloud_matrix"]) is dict, "invalid matrix bindings")
    require(type(s) is dict and s.keys() == load(SKELETON, STATE).keys(), "invalid state schema")
    require(type(s["version"]) is int and s["version"] == 1 and s["track"] in TRACKS, "invalid state")
    venue(s["venue"])
    number(s["redteam_rounds"], "redteam rounds", integer=True, lo=0, hi=2)
    number(s["rounds"], "rounds", integer=True, lo=0, hi=12)
    for key in ("used_run_ids", "used_judges"):
        for fingerprint in items(s[key], key, 0):
            sha(fingerprint, key)
    approvals = s["human_approvals"]
    require(type(approvals) is dict and approvals.keys() <= set(HUMAN), "invalid approvals")
    stage = STAGES[0]
    for event in items(s["history"], "history", 0):
        fields(event, "from to timestamp gate", "history entry", "reason")
        _time(event["timestamp"])
        require(event["from"] == stage and stage not in (ARCHIVED, STAGES[-1]), "broken history")
        target, result = event["to"], event["gate"]
        if target == ARCHIVED:
            require(result == "KILLED", "invalid archive")
        elif result == "RESET":
            require(stage in STAGES[1:5] and target == STAGES[1], "illegal reset")
            _note(event["reason"])
        else:
            index = STAGES.index(stage)
            require(index < 6 and target == STAGES[index+1] and result == f"G{index} PASS", "illegal jump")
        stage = target
    require(stage == s["current_stage"], "history does not match current stage")
    require(file(root, "kill_report.json").exists() == (stage == ARCHIVED), "archive marker mismatch")
    if stage in STAGES[:3]:
        require(s["judge_sha256"] is None and not file(root, JUDGE).exists(), "premature Judge evidence")
    ledger.verified(root, s)
    return s


def _active(root):
    state = _state(root)
    require(state["current_stage"] not in (ARCHIVED, STAGES[-1]), "terminal stage")
    require(state["track"] != "legacy_sandbox", "NON_PUBLISHABLE")
    return state


def _move(root, s, target, result, **details):
    s["history"].append({"from": s["current_stage"], "to": target, "timestamp": now(),
                         "gate": result, **details})
    s["current_stage"] = target
    save_state(root, s)
    file(root, "CURRENT_TASK.md").unlink(missing_ok=True)
    return _summary(s)


def _approved(root, s, stage):
    a = s["human_approvals"].get(stage)
    require(a is not None, f"human approval required: {stage}")
    fields(a, "approved approver timestamp note artifact_sha256", "approval", "")
    _time(a["timestamp"])
    text(a["approver"], "approver")
    _note(a["note"])
    require(a["approved"] is True and a["artifact_sha256"] == digest(read(root, APPROVAL_FILES[stage])),
            f"{stage} changed: human reapproval required")


def _topic(root, s):
    t = load(root, TOPIC)
    anchors = load(root, "literature/anchors.json")
    require(isinstance(anchors, list), "missing anchor evidence")
    require(t["track"] == s["track"] and t["target_venue"] == s["venue"], "track or venue drift")
    gates.check_g0(t, anchors)
    if s["current_stage"] != STAGES[0]:
        _approved(root, s, "S0")
    return t


def _baseline(root, s, t):
    lock = verify_eval_lock(root)
    require(digest(read(root, BASE)) == s["baseline_sha256"], "baseline evidence changed")
    base = load(root, BASE)
    gates.check_g1(base, t, lock)
    return lock, base


def _pilot(root, s, t, lock, base):
    if not s["rounds"]:
        require(s["pilot_sha256"] is None and not file(root, PILOT).exists(), "unrecorded pilot")
        return {"runs": []}, None
    require(digest(read(root, PILOT)) == s["pilot_sha256"], "pilot evidence changed")
    pilot = load(root, PILOT)
    result = gates.evaluate_pilot(pilot, base, t, lock)
    require(len(result["decisions"]) == s["rounds"], "pilot count mismatch")
    return pilot, result


def _winner(root, s, t, lock, base):
    _, result = _pilot(root, s, t, lock, base)
    require(result and result["verdict"] == "PASS", "G2: no qualifying pilot")
    require(ledger.method_digest(root) == s["incumbent_sha256"] == result["best"]["method_sha256"], "method differs from accepted pilot")
    return result["best"]


def verify_matrix_files(root, s):
    bindings = s["cloud_matrix"]
    for path in (FULL, ABLATION, JUDGE):
        if path in bindings:
            require(digest(read(root, path)) == bindings[path], "cloud matrix evidence replaced")
    if bindings and JUDGE not in bindings:
        require(not file(root, JUDGE).exists(), "unbound Judge file")


def _matrix(root, s, t, lock, winner):
    require(digest(read(root, JUDGE)) == s["judge_sha256"], "Judge result changed or not submitted")
    fingerprint = digest(read(root, FULL) + b"\x00" + read(root, ABLATION))
    if s["current_stage"] != STAGES[3]:
        require(fingerprint == s["matrix_sha256"], "accepted matrix changed")
    gates.check_g3(load(root, FULL), load(root, ABLATION), load(root, JUDGE), t, lock,
                   winner, load(root, "eval_harness/config.json"))
    return fingerprint


def _new_run(s, run):
    key = digest(norm(run["run_id"]).encode())
    require(key not in s["used_run_ids"], "run ID already consumed in this project")
    s["used_run_ids"].append(key)


def _judge_keys(lock):
    return {digest(x.encode()) for x in split_identity(lock["heldout_test_split"])}


@closed
def lock_eval(root):
    with writer(root):
        s = _active(root)
        require(s["current_stage"] == STAGES[1] and s["lock_sha256"] is None
                and not file(root, LOCK).exists(), "lock requires unlocked S1")
        t = _topic(root, s)
        lock = inspect_eval(root)
        baseline_sha = digest(read(root, BASE))
        require(_judge_keys(lock).isdisjoint(s["used_judges"]), "Judge split was already submitted")
        baselines = load(root, BASE)
        gates.check_g1(baselines, t, lock)
        for run in baselines["runs"]:
            _new_run(s, run)
        require(baseline_sha == digest(read(root, BASE)), "baseline changed")
        write(root, LOCK, lock)
        s.update(lock_sha256=digest(read(root, LOCK)), baseline_sha256=baseline_sha)
        save_state(root, s)
        verify_eval_lock(root)
        return {"sha256": lock["sha256"], "gate": "G1 PASS"}


@closed
def unlock_eval(root, reason):
    with writer(root):
        s = _active(root)
        _note(reason)
        require(s["current_stage"] in STAGES[1:5] and s["lock_sha256"], "no active lock")
        _topic(root, s)
        dest = file(root, "archive/reset-"+uuid4().hex)
        dest.mkdir()
        write(dest, STATE, s)
        for name in (VERIFIED, ledger.LOG, LOCK, ledger.REPO):
            src = file(root, name)
            if src.exists():
                src.rename(dest/src.name)
        file(root, VERIFIED).mkdir()
        for key in ("S2", "S5"):
            s["human_approvals"].pop(key, None)
        s.update(lock_sha256=None, baseline_sha256=None, pilot_sha256=None, incumbent_sha256=None,
                 rounds=0, judge_sha256=None, matrix_sha256=None, cloud_matrix={}, audit_sha256=None)
        ledger.initialize(root, s)
        return _move(root, s, STAGES[1], "RESET", reason=reason)


@closed
def approve(root, stage, note, *, typed=None):
    with writer(root):
        s = _active(root)
        require(stage in APPROVAL_FILES and s["current_stage"].startswith(stage+"_"),
                "approval unavailable for this stage")
        _note(note)
        artifact = digest(read(root, APPROVAL_FILES[stage]))
        t = _topic(root, s)
        if stage == "S2":
            _winner(root, s, t, *_baseline(root, s, t))
        if stage == "S5":
            from .redteam import check_g5
            from .latex_pipeline import _context
            check_g5(root, _context(root))
        challenge = f"APPROVE {stage} {artifact[:12]}"
        if typed is None:
            require(sys.stdin.isatty() and sys.stdout.isatty(), "approval requires an interactive human terminal")
            typed = input(f"Review {APPROVAL_FILES[stage]} SHA256 {artifact}\nType {challenge} to sign: ")
        require(typed == challenge, "approval declined")
        require(artifact == digest(read(root, APPROVAL_FILES[stage])), "artifact changed during review")
        if stage == "S5":
            check_g5(root, _context(root))
        s["human_approvals"][stage] = dict(approved=True, approver=text(getpass.getuser(), "approver"),
                                           timestamp=now(), note=note, artifact_sha256=artifact)
        save_state(root, s)
        return {"approved": stage, "artifact_sha256": artifact}


def _archive(root, s, reason, decisions=None):
    report = dict(reason=_note(reason), timestamp=now(), stage=s["current_stage"], rounds=s["rounds"],
                  decisions=decisions or [], pilot_sha256=s["pilot_sha256"],
                  baseline_sha256=s["baseline_sha256"], lesson="Revisit the evidence before a new study.")
    ledger.append(root, s, "KILLED", "archive")
    write(root, "kill_report.json", report)
    return _move(root, s, ARCHIVED, "KILLED")


@closed
def kill(root, reason):
    with writer(root):
        return _archive(root, _active(root), reason)


def _trial(root, s):
    t = _topic(root, s)
    lock, base = _baseline(root, s, t)
    pilot, result = _pilot(root, s, t, lock, base)
    require(not result or result["verdict"] == "IN_PROGRESS", "pilot already decided")
    run = load(root, RECEIPT)
    pilot["runs"].append(run)
    result = gates.evaluate_pilot(pilot, base, t, lock)
    decision = result["decisions"][-1]
    require(run["method_sha256"] == ledger.method_digest(root), "trial method digest mismatch")
    _new_run(s, run)
    ledger.record_trial(root, s, run, decision)
    write(root, PILOT, pilot)
    s.update(rounds=len(pilot["runs"]), pilot_sha256=digest(read(root, PILOT)))
    if result["verdict"] == "KILLED":
        return _archive(root, s, "Pilot budget exhausted without meeting gain and cost criteria",
                        result["decisions"])
    save_state(root, s)
    return {**_summary(s), **decision, "G2": result["verdict"]}


def _gate(root, s, *, committing):
    i = STAGES.index(s["current_stage"])
    t = _topic(root, s)
    if i == 0:
        require(t["track"] != "pure_theory" or "kill_criteria" in t,
                "pure_theory: proof-only review at S0. Register a numerical validation plan to enter S1")
        _approved(root, s, "S0")
        return
    lock, base = _baseline(root, s, t)
    if i == 1:
        return
    winner = _winner(root, s, t, lock, base)
    _approved(root, s, "S2")
    if i == 2:
        return
    if i == 3:
        require(s["judge_sha256"] is None, "Judge already submitted, reset with a new split")
    if i == 3:
        verify_matrix_files(root, s)
        require(not s["cloud_matrix"].get("pending"), "Judge job already reserved")
    if committing and i == 3:
        # Bind the first submission even if its gate fails. No selection among retries.
        s["judge_sha256"] = digest(read(root, JUDGE))
        s["used_judges"] = sorted(set(s["used_judges"]) | _judge_keys(lock))
        save_state(root, s)
    s["matrix_sha256"] = _matrix(root, s, t, lock, winner)
    if committing and i == 3:
        for path in (FULL, ABLATION, JUDGE):
            for run in load(root, path)["runs"]:
                _new_run(s, run)
    if i >= 4:
        from .latex_pipeline import check_g4
        check_g4(root,s)
    if i == 5:
        from .redteam import check_g5
        check_g5(root,s)
        _approved(root,s,"S5")


def _transition(root, s, target=None):
    i = STAGES.index(s["current_stage"])
    require(i < len(STAGES)-1 and target in (None, STAGES[i+1]), "only adjacent transitions are allowed")
    _gate(root, s, committing=True)
    if i <= 2:
        require(not any(file(root, name).exists() for name in (FULL, ABLATION, JUDGE)),
                "S3 evidence before method freeze")
    if i == 1:
        require(not file(root, PILOT).exists() and not s["rounds"], "unexpected pilot evidence")
        ledger.snapshot(root, s, "initial")
    if i == 5:
        from .latex_pipeline import submission_bundle
        archive = submission_bundle(root,s)
        return {**_move(root, s, STAGES[6], "G5 PASS"), "bundle":archive}
    return _move(root, s, STAGES[i+1], f"G{i} PASS")


@closed
def transition(root, target=None):
    with writer(root):
        return _transition(root, _active(root), target)


@closed
def submit(root):
    with writer(root):
        s = _active(root)
        if s["current_stage"] == STAGES[2]:
            return _trial(root, s)
        return _transition(root, s)


@closed
def _inspect_gate(root, s, result):
    if s["current_stage"] in STAGES[2:5]:
        t = _topic(root, s)
        lock, base = _baseline(root, s, t)
        _, pilot = _pilot(root, s, t, lock, base)
        best = pilot["best"] if pilot else gates.check_g1(base, t, lock)
        result["best_primary"] = best["metrics"]["primary"]
        if s["current_stage"] == STAGES[2] and pilot and pilot["verdict"] == "IN_PROGRESS":
            result["G2"] = "IN_PROGRESS"
            return True
    _gate(root, s, committing=False)
    return True


@closed
def status(root):
    s = _state(root)
    result = _summary(s)
    if s["current_stage"] in (ARCHIVED, STAGES[-1]):
        return {**result, "gate": "TERMINAL"}
    try:
        _inspect_gate(root, s, result)
    except GateFailure as exc:
        return {**result, "gate": "FAIL", "blocker": str(exc)}
    return {**result, "gate": result.get("G2", "PASS")}


@closed
def advance(root):
    with writer(root):
        s = _active(root)
        i = STAGES.index(s["current_stage"])
        lines = ["# "+s["current_stage"], TASKS[i]]
        if i >= 1:
            t = _topic(root, s)
        if i >= 2:
            lock, base = _baseline(root, s, t)
            if i == 2:
                _, pilot = _pilot(root, s, t, lock, base)
                if pilot and pilot["verdict"] == "PASS":
                    lines[1] = "Request human S2 approval, then transition. Do not run another pilot."
                lines.extend(["Development split: "+split_id(lock["dev_split"]),
                              "Criteria: "+canonical(t["kill_criteria"]).decode()])
                hidden = lock["heldout_test_split"]
                forbidden = [hidden] if isinstance(hidden, str) else hidden.values()
                require(not any(v in "\n".join(lines) for v in forbidden), "task packet split collision")
            else:
                winner = _winner(root, s, t, lock, base)
                _approved(root, s, "S2")
                if i >= 4:
                    _matrix(root, s, t, lock, winner)
        write(root, "CURRENT_TASK.md", ("\n\n".join(lines)+"\n").encode())
        return {**_summary(s), "packet": "CURRENT_TASK.md"}
