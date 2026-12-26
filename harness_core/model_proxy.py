"""Kaggle Benchmarks batched, isolated chats. No local model key or generated local Python."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import tempfile
import time
from uuid import uuid4

import agent_compute as compute
from . import canonical, closed, digest, file, load, parse_json, read, require, write
from .schemas import fields, number, text

CLI = ["kaggle", "benchmarks"]
NANO = 10**9


def nanos(value):
    number(value, "USD", lo=0)
    scaled = Decimal(str(value))*NANO
    require(scaled == int(scaled), "sub-nanodollar budget")
    return int(scaled)


@closed
def quota(event):
    status, out = compute.command(CLI+["quota", "--format", "json"], event, 45)
    require(not status, "Model Proxy quota unavailable")
    balances = {}
    limits = {"daily": 10*NANO, "monthly": 100*NANO}
    for row in parse_json(out.removeprefix("\ufeff")):
        key = row["period"].lower()
        require(key in limits and key not in balances, "unknown or duplicate quota period")
        def amount(name):
            value = str(row[name]).removeprefix("$")
            require(re.fullmatch(r"\d+(?:\.\d{1,9})?", value), "invalid quota value")
            return int(Decimal(value)*NANO)
        used, total = amount("used"), amount("total")
        balances[key] = min(amount("remaining"), min(limits[key], total)-used)
    require(balances.keys() == limits.keys() and min(balances.values()) >= 0, "incomplete proxy quota")
    return balances



def _source(slug, questions, identity):
    return f"""# %%
import kaggle_benchmarks as kbench
import json
from pathlib import Path

@kbench.task(name="{slug}", description="Independent blinded predictions")
def prediction(llm) -> bool:
    questions = {json.dumps(questions, ensure_ascii=True)}
    responses = []
    for i, (turns, image) in enumerate(questions):
        with kbench.chats.new("item-"+str(i)) as chat:
            if image:
                kbench.user.send(kbench.content_types.images.from_base64(image))
            answers = [llm.prompt(prompt) for prompt in turns]
            u = chat.usage
            responses.append(dict(identity="{identity}", index=i, answer=answers[-1], history=answers,
                                  tokens=u.input_tokens+u.output_tokens, nanodollars=u.total_cost_nanodollars,
                                  latency_ms=u.total_backend_latency_ms))
    Path("tryce-answer.json").write_text(json.dumps(responses, allow_nan=False), encoding="utf8")
    return True

# %%
prediction.run(llm=kbench.llm)
"""


def _turns(sample):
    val = sample["input"]
    return val if type(val) is list else [val]


def _request(job, batch, template, cache, event, timeout):
    key = digest(canonical([job["fingerprint"], [s["id"] for s in batch]]))
    state = file(cache, key+".json")
    args = CLI+["tasks"]
    with tempfile.TemporaryDirectory(prefix="tryce-proxy-") as tmp:
        if state.exists():
            record = load(cache, state.name)
            slug = record["slug"]
            require(record["identity"] == key and re.fullmatch(r"tryce-[0-9a-f]{20}", slug),
                    "proxy checkpoint mismatch")
        else:
            slug = "tryce-"+uuid4().hex[:20]
            questions = [([template.replace("{input}", t) for t in _turns(s)], s.get("image_base64", ""))
                         for s in batch]
            py = Path(tmp)/"prediction.py"
            py.write_text(_source(slug, questions, key), encoding="ascii")
            code, out = compute.command(args+["push", slug, "-f", str(py), "--wait"], event, timeout)
            if code and out == "HTTP 403 reservation":
                return None
            require(not code, "proxy task creation failed")
            # After this fence, a lost response can only lead to download, never to another paid run.
            write(cache, state.name, {"slug": slug, "identity": key})
            code, out = compute.command(args+["run", slug, "-m", job["model_id"], "--wait"], event, timeout)
            if code and out == "HTTP 403 reservation":
                state.unlink()
                return None
            require(not code, "proxy submission uncertain; resume downloads only")
        code, _ = compute.command(args+["download", slug, "-m", job["model_id"], "-o", tmp], event, timeout)
        require(not code, "proxy results unavailable")
        files = list(Path(tmp).rglob("tryce-answer.json"))
        require(len(files) == 1 and files[0].stat().st_size <= 32*1024**2, "missing or ambiguous proxy result")
        answer = load(tmp, files[0].relative_to(tmp))
    # Older one-item runs returned a single mapping.
    answers = [answer] if isinstance(answer, dict) else answer
    require(type(answers) is list and len(answers) == len(batch), "incomplete proxy batch")
    rows = []
    for i, (answer, sample) in enumerate(zip(answers, batch)):
        fields(answer, "identity answer tokens nanodollars latency_ms", "proxy answer", "history index")
        require(answer["identity"] == key and type(answer["answer"]) is str and
                answer.get("index", 0 if len(batch) == 1 else None) == i, "unexpected proxy identity or order")
        number(answer["nanodollars"], "inference charge", integer=True, lo=0)
        number(answer["tokens"], "token count", integer=True, lo=1)
        number(answer["latency_ms"], "latency", lo=0)
        history = answer.get("history", [answer["answer"]])
        require(type(history) is list and len(history) == len(_turns(sample))
                and all(isinstance(x, str) for x in history) and history[-1] == answer["answer"], "bad history")
        rows.append(dict(id=sample["id"], answer=answer["answer"], history=history, tokens=answer["tokens"],
                         nanodollars=answer["nanodollars"], latency_ms=answer["latency_ms"]))
    return rows


def validate(job, samples, template):
    require(template.count("{input}") == 1, "method/prompt.txt must contain one {input}")
    require(job["mode"] in ("choice", "open_ended") and job["scorer"] in ("default", "runner"),
            "unknown proxy mode or scorer")
    for row in samples:
        turns = _turns(row)
        require(turns and all(isinstance(t, str) and t.strip() for t in turns), "missing input")
        if "image_base64" in row:
            import base64
            data = base64.b64decode(row["image_base64"], validate=True)
            require(data.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")), "expected JPEG or PNG")
        if job["scorer"] == "runner":
            continue
        text(row["target"], "target")
        if job["mode"] == "choice":
            require(type(row["choices"]) is list and len(set(row["choices"])) == len(row["choices"]) >= 2
                    and all(text(choice, "choice") for choice in row["choices"]) and row["target"] in row["choices"],
                    "invalid classification labels")
    cap, reserve = nanos(job["max_usd"]), nanos(job["max_request_usd"])
    require(0 < nanos(job["estimated_usd"]) <= cap <= 10*NANO and reserve > 0
            and len(samples)*reserve <= cap, "proxy task budget insufficient")
    number(job.get("concurrency", 1), "proxy concurrency", integer=True, lo=1, hi=4)


def _history(cache, job, samples):
    rows = {}
    path = file(cache, "calls.jsonl")
    if not path.exists():
        return rows
    ids = {s["id"] for s in samples}
    for line in read(cache, path.name).splitlines():
        item = parse_json(line)
        r = item["row"]
        require(item["checksum"] == digest(canonical([job["fingerprint"], r])) and
                r["id"] in ids and r["id"] not in rows, "invalid proxy journal")
        rows[r["id"]] = r
    return rows


def _score(job, samples, rows, scorer, event):
    import collections
    if scorer is not None:
        pairs = [[s, rows[s["id"]]["answer"], rows[s["id"]]["history"]] for s in samples]
        context = {k:job[k] for k in ("method_name", "model_id", "benchmark", "split", "metric")}
        source = scorer + "\nimport json\n"
        source += "pairs, ctx = json.loads(" + repr(json.dumps([pairs, context])) + ")\n"
        source += 'print(json.dumps([score(s,a,dict(ctx, history=h)) for s,a,h in pairs], allow_nan=False))'
        scored = parse_json(compute.score_in_wasi(source, event))
        require(type(scored) is list and len(scored) == len(samples), "sandbox score count")
    data = []
    for i, s in enumerate(samples):
        row = rows[s["id"]]
        answer = row["answer"].strip()
        if scorer is not None:
            result = scored[i]
            fields(result, "prediction score truncated", "sandbox result", "")
        else:
            valid = bool(answer) and (job["mode"] != "choice" or answer in s["choices"])
            target = s["target"]
            if job["metric"] == "f1":
                def tokens(value):
                    return collections.Counter(re.findall(r"[\u4e00-\u9fff]|[^\W_\u4e00-\u9fff]+", value.casefold()))
                actual, expected = tokens(answer), tokens(target)
                require(expected, "empty F1 target")
                score = 2*sum((actual & expected).values())/(sum(actual.values())+sum(expected.values()))
            else:
                score = int(answer == target)
            result = dict(prediction=answer if valid else None, score=score if valid else None, truncated=not valid)
        data.append({**row, **result})
    return data


@closed
def run(job, samples, template, cache, event, preflight, *, scorer=None):
    validate(job, samples, template)
    require((scorer is not None) == (job["scorer"] == "runner"), "missing custom scorer")
    rows = _history(cache, job, samples)
    reserve, cap = nanos(job["max_request_usd"]), nanos(job["max_usd"])
    workers, size = job.get("concurrency", 1), job["batch_size"]
    deadline = time.monotonic()+job["timeout_seconds"]
    first = job["preflight_n"]
    ranges = [(0, first), (first, len(samples))] if first else [(0, len(samples))]
    for left, right in ranges:
        if left == right:
            continue
        retries = 0
        # Stable boundaries also fence interrupted, partially journaled batches against a fresh submission.
        batches = [samples[i:min(i+size,right)] for i in range(left, right, size)]
        while True:
            pending = [b for b in batches if any(s["id"] not in rows for s in b)]
            spent = sum(r["nanodollars"] for r in rows.values())
            require(spent <= cap and all(r["nanodollars"] <= reserve for r in rows.values()),
                    "provider charge exceeded declared ceiling")
            if not pending:
                break
            remaining = (len(samples)-len(rows))*reserve
            require(spent+remaining <= cap and min(quota(event).values()) >= remaining+5_000_000,
                    "daily, monthly or per-task quota insufficient")
            timeout = int(deadline-time.monotonic())//3
            require(timeout > 0, "proxy timeout")
            limited = False
            begin, wave = time.perf_counter_ns(), uuid4().hex
            with ThreadPoolExecutor(max_workers=workers) as pool:
                calls = [pool.submit(_request, job, b, template, cache, event, timeout) for b in pending[:workers]]
                for call in as_completed(calls):
                    batch = call.result()
                    if batch is None:
                        limited = True
                        continue
                    elapsed = (time.perf_counter_ns()-begin)/1_000_000_000
                    for item in batch:
                        if item["id"] in rows:
                            require(all(rows[item["id"]][k] == v for k,v in item.items()), "changed batch replay")
                            continue
                        item.update(wave=wave, elapsed=elapsed)
                        record = {"row": item, "checksum": digest(canonical([job["fingerprint"], item]))}
                        with file(cache, "calls.jsonl").open("ab") as stream:
                            stream.write(canonical(record)+b"\n")
                            stream.flush()
                            os.fsync(stream.fileno())
                        rows[item["id"]] = item
            if limited:
                retries += 1
                workers = max(1, workers//2)
                require(retries <= 4 and not event.wait(2**retries), "proxy reservation retry limit")
        waves = {}
        for r in rows.values():
            waves[r["wave"]] = max(waves.get(r["wave"], 0), r["elapsed"])
        data = _score(job, samples[:right], rows, scorer, event)
        result = dict(rows=data, dtype="api", device_names=["Model Proxy"], peak_vram_gb=0, convergence_warnings=0,
                      wall_seconds=sum(waves.values()), complete=True, fingerprint=job["fingerprint"])
        if left == 0 and first:
            preflight(result)
    return result
