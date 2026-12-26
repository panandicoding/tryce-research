"""Web coordination over CLI project files. Never accept paths, runner code or a gate verdict."""
from hashlib import file_digest
import re

from . import GateFailure, canonical, closed, digest, file, load, read, require, safe, write
from . import gates, ledger, state_machine as sm, latex_pipeline as tex, redteam as rt
from .schemas import ARCHIVED, HUMAN, STAGES, TRACKS, VENUES, fields, norm, text, venue

ACTIONS = {
    "advance": "", "submit": "", "transition": "", "lock-eval": "", "unlock-eval": "reason",
    "approve": "stage note confirmation", "kill": "reason confirmation", "save-topic": "topic",
    "save-response": "response",
    "init-paper": "", "render-tables": "", "audit-paper": "", "redteam": "dispatch confirmation",
}
SECRET = re.compile(
    r"(?i)(?<![a-z0-9])(?:sk-|gh[pousr]_|github_pat_|hf_)|bearer\s+\S{8,}|-----BEGIN [^\r\n]*PRIVATE KEY|"
    r"(?:api[_-]?key|(?:access|auth|refresh)[_-]?token|client[_-]?secret|secret[_-]?key|password)"
    r"(?:\\?[\"'])?\s*[:=]|"
    r"(?:token|secret)(?:\\?[\"'])?\s*[:=]\s*(?:\\?[\"'])?[a-z0-9._~+/=-]{16,}"
)


def clean(value):
    require(not SECRET.search(canonical(value).decode()), "possible credential in project data")
    return value


def settings():
    return dict(tracks=TRACKS, venues=sorted(VENUES), stages=(*STAGES,ARCHIVED), mandatory=HUMAN)


@closed
def create(root, data):
    fields(data, "topic track venue providers", "project", "")
    clean(data)
    track = data["track"]
    require(track in TRACKS[:2], "invalid publication track")
    venue(data["venue"])
    rt.check_providers(data["providers"])
    sm.init_project(root, track, data["venue"])
    write(root,rt.CONFIG,data["providers"])
    write(root,"DIRECTION.md",text(data["topic"],"topic",high=500).encode())
    return sm.advance(root)


@closed
def fingerprint(root):
    """Include external CLI edits in optimistic locking, without reading datasets or git history."""
    paths = [sm.STATE, ".stage.sha256", sm.TOPIC, sm.LOCK, ledger.LOG, "kill_report.json",
             "CURRENT_TASK.md", "DIRECTION.md"]
    for name in ("literature","method","eval_harness","results/verified","paper","reviews"):
        base = file(root,name)
        for item in base.rglob("*"):
            safe(item)
            if item.suffix == ".jsonl" and name == "results/verified":
                continue  # Commands consume receipt digests, never the potentially huge prediction files.
            if item.is_file() and "__pycache__" not in item.parts:
                paths.append(item.relative_to(root).as_posix())
    hashes = {}
    for name in sorted(paths):
        path = file(root,name)
        if path.is_file():
            with path.open("rb") as stream:
                hashes[name] = file_digest(stream,"sha256").hexdigest()
    return digest(canonical(hashes))


@closed
def evidence(root,s):
    """Only show validated comparison cells. Never serialize the evaluator, split or raw predictions."""
    result = dict(baselines=[], receipt={"gate":"EMPTY"})
    if not file(root,sm.BASE).exists():
        require(not s["lock_sha256"],"locked baseline missing")
        return result
    t = sm._topic(root,s)
    if s["lock_sha256"]:
        lock,base = sm._baseline(root,s,t)
    else:
        require(s["current_stage"] == STAGES[1], "baseline outside S1")
        lock,base = sm.inspect_eval(root),load(root,sm.BASE)
    best = gates.check_g1(base,t,lock)
    for r in base["runs"]:
        result["baselines"].append(dict(method=r["method_name"],model=r["model_id"],benchmark=r["benchmark"],
                                        primary=r["metrics"]["primary"],n=r["n_effective"],
                                        cost=gates.cost_of(r,t),best=r == best))
    latest = base["runs"][-1]
    if s["rounds"]:
        pilot,_ = sm._pilot(root,s,t,lock,base)
        latest = pilot["runs"][-1]
    if s["current_stage"] in STAGES[1:4] and file(root,sm.RECEIPT).exists():
        run = load(root,sm.RECEIPT)
        gates.check_sanity(run,t,lock)
        if run["stage"] == STAGES[3]:
            require(s["current_stage"] == STAGES[3],"premature matrix receipt")
            sm.verify_matrix_files(root,s)
            require(any(file(root,p).is_file() and run in load(root,p)["runs"]
                        for p in (sm.FULL,sm.ABLATION,sm.JUDGE)), "unbound matrix receipt")
            # Do not display the Judge interval before the submission is bound.
            if run["split"] == sm.split_id(lock["dev_split"]):
                latest = run
        elif run["stage"] == STAGES[2] and digest(norm(run["run_id"]).encode()) not in s["used_run_ids"]:
            require(s["current_stage"] == STAGES[2] and run["method_sha256"] == ledger.method_digest(root),
                    "unexpected or stale trial method")
            latest = run
        else:
            # A normal CLI transition leaves the last accepted run in place.
            require(run == latest, "already consumed or replaced receipt")
    if s["current_stage"] in STAGES[4:]:
        sm._matrix(root,s,t,lock,sm._winner(root,s,t,lock,base))
        latest = load(root,sm.JUDGE)["runs"][-1]
    result["receipt"] = dict(gate="PASS", **{k:latest[k] for k in (
        "stage","run_id","parse_fails","n_effective","n_total","truncations","convergence_warnings",
        "preflight_passed","dtype","cluster_ci95")})
    return result


def _reviews(root,s):
    data = dict(rounds=s["redteam_rounds"],defects=[],reasons=[])
    try:
        config = load(root,rt.CONFIG)
        rt.check_providers(config)
        data["providers"] = config
        n = rt._protocol(root,s)
        if n:
            last = load(root,rt._paths(n)[1])
            data.update(verdict=last["verdict"],defects=last["hard_defects"],
                        reasons=last["top3_fatal_reject_reasons"])
        if s["current_stage"] == STAGES[5] and n == 1 and last["verdict"] == "BLOCK":
            path = rt._paths(1)[2]
            if file(root,path).exists():
                data["responses"] = rt.response_lines(clean(read(root,path).decode("utf8")),last)
        if s["current_stage"] == STAGES[5] and file(root,"reviews/preview.json").exists() and n < 2:
            preview = load(root,"reviews/preview.json")
            if preview["round"] == n+1:
                packet = rt._packet(root,s,config)[1]
                require(packet == preview, "review preview changed")
                data["preview_sha256"] = digest(canonical(packet))
    except GateFailure as exc:
        data["blocker"] = str(exc)
    return data


@closed
def view(root):
    s = sm._state(root)
    status = sm.status(root)
    stage = s["current_stage"]
    approvals = {}
    for code in HUMAN:
        try:
            sm._approved(root,s,code)
            approvals[code] = "signed"
        except GateFailure:
            approvals[code] = "invalid" if code in s["human_approvals"] else "pending"
    artifact = None
    code = stage.split("_")[0]
    if code in HUMAN and file(root,sm.APPROVAL_FILES[code]).exists():
        name = sm.APPROVAL_FILES[code]
        artifact = dict(name=name,sha256=digest(read(root,name)))
    try:
        panel = evidence(root,s)
    except GateFailure as exc:
        panel = dict(baselines=[],receipt=dict(gate="FAIL",blocker=str(exc)))
    result = dict(**status, **panel, root=str(root), venue=s["venue"], locked=bool(s["lock_sha256"]),
                  approvals=approvals, artifact=artifact, topic=load(root,sm.TOPIC),
                  ledger=ledger.verified(root,s).decode().splitlines(), review=_reviews(root,s),
                  packet=file(root,"CURRENT_TASK.md").is_file())
    if stage == ARCHIVED:
        result["reason"] = load(root,"kill_report.json")["reason"]
    if stage == STAGES[-1]:
        result["bundle"] = "exports/"+root.name+"_submission.zip"
    return clean(result)


@closed
def perform(root,action,d):
    require(action in ACTIONS, "unknown research action")
    fields(d,"rev","request",ACTIONS[action])
    clean(d)
    state = sm._active(root)
    if action == "save-topic":
        require(state["current_stage"] == STAGES[0], "S0 already frozen")
        topic = d["topic"]
        require(topic["track"] == state["track"] and topic["target_venue"] == state["venue"],
                "track or venue drift")
        gates.check_g0(topic)
        write(root,sm.TOPIC,topic)
        write(root,"literature/anchors.json",topic["anchor_papers"])
        return {"saved":True}
    if action == "approve":
        return sm.approve(root,d["stage"],d["note"],typed=text(d["confirmation"],"confirmation"))
    if action == "kill":
        require(d["confirmation"] == "KILL "+root.name[:8], "archive declined")
        return sm.kill(root,d["reason"])
    if action == "unlock-eval":
        return sm.unlock_eval(root,d["reason"])
    if action == "save-response":
        require(state["current_stage"] == STAGES[5] and rt._protocol(root,state) == 1,
                "response only after first S5 review")
        _,answer,path = rt._paths(1)
        response = clean(d["response"])
        rt.response_lines(response,load(root,answer))
        write(root,path,(response.strip()+"\n").encode("utf8"))
        return {"saved":True}
    if action == "redteam":
        dispatch = d.get("dispatch",False)
        require(type(dispatch) is bool,"invalid dispatch")
        if dispatch:
            return rt.redteam(root,True,typed=text(d["confirmation"],"confirmation"))
        return rt.redteam(root)
    fn = {"submit":sm.submit,"transition":sm.transition,"advance":sm.advance,"lock-eval":sm.lock_eval,
          "audit-paper":tex.audit_paper,"init-paper":tex.init_paper,"render-tables":tex.render_tables}[action]
    return fn(root)
