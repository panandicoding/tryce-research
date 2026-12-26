"""python -m harness_core.cli <command> <project_dir>"""
import argparse
import json
from pathlib import Path
import sys

from . import GateFailure
from . import state_machine as sm, literature, latex_pipeline as latex, redteam
from .compute_adapters import BACKENDS, run_trial
from .eval_lock import inspect_eval
from .schemas import TRACKS, HUMAN


def inspect(root):
    return {"sha256": inspect_eval(root)["sha256"]}


def unavailable(root, **kwargs):
    raise GateFailure("use run-trial with a declared backend and explicit consent")


def parser():
    p = argparse.ArgumentParser(prog="python -m harness_core.cli", allow_abbrev=False)
    commands = p.add_subparsers(required=True)

    def register(name, fn):
        sub = commands.add_parser(name, allow_abbrev=False)
        sub.set_defaults(handler=fn)
        sub.add_argument("root", type=Path)
        return sub

    init = register("init", sm.init_project)
    init.add_argument("--track", choices=TRACKS, default=TRACKS[0])
    init.add_argument("--venue", dest="venue_name", required=True)
    for name, fn in (("status", sm.status), ("advance", sm.advance), ("submit", sm.submit),
                     ("inspect-eval", inspect), ("lock-eval", sm.lock_eval), ("transition", sm.transition)):
        register(name, fn)
    for name, fn in (("kill", sm.kill), ("unlock-eval", sm.unlock_eval)):
        register(name, fn).add_argument("--reason", required=True)
    approval = register("approve", sm.approve)
    approval.add_argument("--stage", choices=HUMAN, required=True)
    approval.add_argument("--note", required=True)
    trial = register("run-trial", run_trial)
    trial.add_argument("--backend", choices=BACKENDS, required=True)
    trial.add_argument("--preflight-n", type=int, default=8)
    trial.add_argument("--note", required=True)
    lookup = register("literature", literature.collect)
    lookup.add_argument("--query", required=True, action="append")
    lookup.add_argument("--append", action="store_true")
    lookup.add_argument("--limit", type=int, default=50)
    lookup.add_argument("--source", dest="sources", action="append", choices=literature.SOURCES,
                        default=argparse.SUPPRESS)
    register("init-paper", latex.init_paper)
    register("render-tables", latex.render_tables)
    register("audit-paper", latex.audit_paper)
    register("redteam", redteam.redteam).add_argument("--dispatch",action="store_true")
    register("run", unavailable)
    return p


def main(argv=None):
    args = vars(parser().parse_args(argv))
    handler = args.pop("handler")
    try:
        result = handler(**args)
    except GateFailure as exc:
        print(json.dumps({"gate": "FAIL", "blocker": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return int(result.get("gate") in ("FAIL","BLOCK")
               or result.get("current_stage") == sm.ARCHIVED)


if __name__ == "__main__":
    sys.exit(main())
