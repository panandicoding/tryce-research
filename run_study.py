"""Run a trusted local Python trial for each condition. No web-supplied commands."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

from analysis_tools import number


def run(plan, script, timeout=300):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["condition", "score"])
    for condition in plan["conditions"]:
        for seed in range(plan["repeats"]):
            args = json.dumps(dict(condition=condition, seed=seed)).encode()
            with tempfile.TemporaryFile() as out:
                subprocess.run([sys.executable, str(script)], input=args, stdout=out,
                               timeout=timeout, check=True)
                out.seek(0)
                result = json.loads(out.read(65537))
                if not isinstance(result, dict) or type(result.get("score")) not in (float,int):
                    raise ValueError('Each trial must print a JSON object with a numeric "score".')
                score = number(str(result["score"]))
            writer.writerow([condition, score])
            print(f"{condition} · seed {seed} · {score:g}", flush=True)
    return buf.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project")
    parser.add_argument("protocol")
    parser.add_argument("script", type=Path, help="Trusted Python script, executed with your local permissions")
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--timeout", type=int, default=300, help="Seconds per trial")
    parser.add_argument("--write", action="store_true", help="Append bilingual results")
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[0-9a-f]{32}",args.project) or args.timeout < 1:
        parser.error("Invalid project ID or timeout")
    base = f"http://127.0.0.1:{args.port}/api/projects/{args.project}"
    class LocalOnly(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k):
            return None
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), LocalOnly())
    with client.open(base,timeout=10) as resp:
        project = json.load(resp)
    plan = next((a for a in project["protocols"] if a["id"]==args.protocol and a["mode"]=="script"), None)
    if not plan:
        parser.error("Select a Python protocol from 实验设计")
    script = args.script.resolve(strict=True)
    digest = hashlib.sha256(script.read_bytes()).hexdigest()
    result = run(plan, script, args.timeout)
    if hashlib.sha256(script.read_bytes()).hexdigest() != digest:
        raise SystemExit("The trial file changed during execution. Nothing was submitted.")
    note = f"{script.name} · SHA-256 {digest} · seeds 0–{plan['repeats']-1} · Python {sys.version.split()[0]}"
    body = dict(mode="script", name=plan["name"], protocol=plan["id"], csv=result,
                rev=project["rev"], note=note, plot=True, write=args.write,
                synthetic=args.synthetic or script.name=="trial_example.py")
    request = urllib.request.Request(base+"/measure", data=json.dumps(body).encode(),
                                    headers={"Content-Type":"application/json"})
    try:
        with client.open(request,timeout=30) as resp:
            print(json.load(resp)["events"][-1]["event"])
    except OSError as exc:
        if isinstance(exc,urllib.error.HTTPError):
            print(json.load(exc).get("error"), file=sys.stderr)
        print("Upload failed. Check the project before retrying. Results:\n"+result,file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
