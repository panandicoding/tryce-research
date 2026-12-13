"""Bounded offline policy search. No model, network or user code is executed."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
import random
import secrets
import unicodedata
import uuid

VERSION = "inspect-knn-v1"
TRAIN = 128
AXES = {"ticket": [True, False], "scaled": [False, True],
        "k": [1, 3, 5, 9, 15], "metric": ["L1", "L2"]}
CONFIGS = [dict(zip(AXES, values)) for values in product(*AXES.values())]
BASE = CONFIGS[0]
DEFAULTS = {"seed": 42, "budget": 8, "size": 96}
# This order, not caller order or display names, breaks above-baseline ties.
INTERVENTIONS = {"ticket": False, "scaled": True, "k": 3, "metric": "L2"}


def digest(data):
    return sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def options(data):
    if not isinstance(data, dict) or data.keys() - DEFAULTS.keys():
        raise ValueError("仅允许 seed、budget、size 三个参数。")
    values = DEFAULTS | data
    for name, low, high in (("seed", 0, 2**31 - 1), ("budget", 1, 12), ("size", 32, 256)):
        if type(values[name]) is not int or not low <= values[name] <= high:
            raise ValueError(f"{name} 必须是 {low} 到 {high} 之间的整数。")
    if values["size"] % 2:
        raise ValueError("每组样本数须为偶数。")
    return values


def inspect(gap, radius, cost):
    """Compare expected payoff (doubled for integer arithmetic). Ties stop."""
    return max(0, gap-radius) + max(0, gap+radius) - 2*cost > 2*max(0, gap)


def sample(split, seed, size):
    """Fixed global split by decision geometry, not by irrelevant ticket or gap sign."""
    bucket = {"train": 0, "dev": 1, "holdout": 2}[split]
    rng = random.Random(f"{VERSION}:{split}:{seed}")
    rows, seen, counts = [], set(), [0, 0]
    for _ in range(100 * size):
        gap, radius, cost = rng.randint(-60, 60), rng.randint(8, 80), rng.randint(1, 22)
        key = (abs(gap), radius, cost)
        if key in seen or int(digest(key), 16) % 3 != bucket:
            continue
        label = inspect(gap, radius, cost)
        if counts[label] >= size // 2:
            continue
        seen.add(key)
        counts[label] += 1
        rows.append(((gap, radius, cost, rng.randint(0, 9999)), label))
        if len(rows) == size:
            return rows
    raise ValueError("分层抽样未完成，请更换种子。")


def predict(training, features, cfg):
    """Query labels and oracle are deliberately absent. Resolve distance ties by row."""
    g, r, c, t = features
    ranked = []
    for index, ((gap, radius, cost, ticket), value) in enumerate(training):
        a, b, d = abs(g-gap), abs(r-radius), abs(c-cost)
        e = abs(t-ticket) if cfg["ticket"] else 0
        if cfg["scaled"]:
            # Integer multiples of 120, 80, 20 and 10000 avoid float tie jitter.
            a, b, d, e = 250*a, 375*b, 1500*d, 3*e
        distance = a+b+d+e if cfg["metric"] == "L1" else a*a+b*b+d*d+e*e
        ranked.append((distance, index, value))
    return 2 * sum(row[2] for row in sorted(ranked)[:cfg["k"]]) > cfg["k"]


def evaluate(training, rows, cfg, *, hits=None):
    false_inspect = missed = 0
    for features, answer in rows:
        guess = predict(training, features, cfg)
        if hits is not None:
            hits.append(guess == answer)
        false_inspect += guess and not answer
        missed += answer and not guess
    return {"correct": len(rows) - false_inspect - missed,
            "false_inspect": false_inspect, "missed": missed}


def propose(trials, best):
    # Prefer one change from the incumbent. When exhausted, widen the distance.
    unseen = [cfg for cfg in CONFIGS if all(t["config"] != cfg for t in trials)]
    def key(cfg):
        changes = [i for i, name in enumerate(AXES) if cfg[name] != best[name]]
        return len(changes), changes
    return min(unseen, key=key)


def _sequential(params, training, dev):
    trials = []
    best = 0
    for step in range(params["budget"] + 1):
        cfg = propose(trials, trials[best]["config"]) if step else BASE
        result = evaluate(training, dev, cfg)
        diff = result["correct"] - trials[best]["correct"] if step else 0
        decision = ("keep" if diff > 0 else "discard") if step else "baseline"
        trials.append({"step": step, "parent": best if step else None, "config": cfg.copy(),
                       "decision": decision, "delta": diff, **result})
        if diff > 0:
            best = step
    return {"selection": "strict_improvement_on_dev", "trials": trials, "winner": best}


def _branch_specs(value):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("分支模式需要两条假设。")
    specs, seen_names, seen_axes = [], set(), set()
    for item in value:
        if not isinstance(item, dict) or item.keys() != {"name", "axis"}:
            raise ValueError("每条假设只接受 name 和 axis。")
        name, axis = item["name"], item["axis"]
        if not isinstance(name, str) or not name.isprintable():
            raise ValueError("假设名称必须是可显示的文本。")
        name = " ".join(unicodedata.normalize("NFC", name).split())
        if not 1 <= len(name) <= 40:
            raise ValueError("假设名称应为 1–40 个字符。")
        key = unicodedata.normalize("NFKC", name).casefold()
        if key in seen_names:
            raise ValueError("请为两条假设使用不同名称。")
        if not isinstance(axis, str) or axis not in INTERVENTIONS or axis in seen_axes:
            raise ValueError("请选择两个不同的改动项：ticket、scaled、k 或 metric。")
        specs.append({"name": name, "axis": axis})
        seen_names.add(key)
        seen_axes.add(axis)
    return specs


def _paired(left, right):
    """Counts are paired by the exact sequence of development rows, never reruns."""
    if left is None or right is None:
        return {"status": "incomplete", "left_only": None, "right_only": None,
                "both_correct": None, "both_wrong": None, "delta": None}
    both = sum(a and b for a, b in zip(left, right, strict=True))
    left_only, right_only = sum(left) - both, sum(right) - both
    return {"status": "complete", "left_only": left_only, "right_only": right_only,
            "both_correct": both, "both_wrong": len(left) - both - left_only - right_only,
            "delta": left_only - right_only}


def _branches(specs, training, dev):
    """Two siblings from a single measured baseline. No search inside either arm."""
    try:
        baseline = evaluate(training, dev, BASE.copy())
    except Exception as exc:
        raise ValueError("公共基线评估失败，未创建比较记录。") from exc
    trials = [{"step": 0, "parent": None, "config": BASE.copy(), "decision": "baseline",
               "delta": 0, **baseline}]
    branches, masks = [], []
    for step, spec in enumerate(specs, 1):
        axis = spec["axis"]
        cfg = BASE | {axis: INTERVENTIONS[axis]}
        info = {**spec, "step": step, "parent": 0, "before": BASE[axis], "after": cfg[axis],
                "allocated": 1, "spent": 1}
        trial = {"step": step, "parent": 0, "config": cfg}
        hits = []
        try:
            scores = evaluate(training, dev, cfg.copy(), hits=hits)
            if len(hits) != len(dev) or sum(hits) != scores["correct"]:
                raise ValueError("不完整的分支评估")
            delta = scores["correct"] - baseline["correct"]
        except Exception:
            # A failed attempt consumes its slot; don't retry, leak an exception
            # message or use a partial mask for paired counts.
            masks.append(None)
            info.update(outcome="failed", stop_reason="evaluation_failed")
            trial.update(correct=None, false_inspect=None, missed=None, delta=None, decision="failed")
        else:
            masks.append(hits)
            info.update(outcome="improved" if delta > 0 else "tie" if delta == 0 else "worse",
                        stop_reason="budget_exhausted")
            trial.update(scores, delta=delta, decision="discard")
        trials.append(trial)
        branches.append(info)

    valid = [b for b in branches if b["outcome"] != "failed"]
    above = [b for b in valid if b["outcome"] == "improved"]
    winner = 0
    reason = "baseline" if valid else "no_valid_branch"
    if above:
        high = max(trials[b["step"]]["correct"] for b in above)
        tied = [b for b in above if trials[b["step"]]["correct"] == high]
        chosen = min(tied, key=lambda b: tuple(INTERVENTIONS).index(b["axis"]))
        winner = chosen["step"]
        chosen["outcome"] = "selected"
        trials[winner]["decision"] = "keep"
        reason = "axis_priority" if len(tied) > 1 else "better"
    return {"mode": "branches", "selection": "strict_improvement_over_shared_base",
            "axis_priority": list(INTERVENTIONS), "selection_reason": reason,
            "winner": winner, "trials": trials, "branches": branches,
            "comparison": _paired(*masks)}


def search(data):
    if not isinstance(data, dict):
        raise ValueError("实验参数必须是 JSON 对象。")
    values = data.copy()
    mode = values.pop("mode", "search")
    if mode == "branches":
        specs = _branch_specs(values.pop("branches", None))
        params = options({"budget": 2} | values)
        if params["budget"] != 2:
            raise ValueError("分支总预算固定为 2，每条假设各 1 次。")
    elif mode == "search":
        params = options(values)
    else:
        raise ValueError("未知实验模式。")
    training = tuple(sample("train", params["seed"], TRAIN))
    dev = tuple(sample("dev", params["seed"], params["size"]))
    plan = _branches(specs, training, dev) if mode == "branches" else _sequential(params, training, dev)
    return {"version": VERSION, **params, "train_size": TRAIN, "metric": "correct",
            "train_sha256": digest(training), "dev_sha256": digest(dev), **plan}


def evaluate_holdout(record, salt):
    if record.get("selection_reason") == "no_valid_branch":
        raise ValueError("两条分支都未完成，不能评估留出集。")
    if record["version"] != VERSION or digest(salt) != record["commitment"]:
        raise ValueError("实验版本或留出集承诺不匹配；拒绝评估。")
    training = sample("train", record["seed"], TRAIN)
    if digest(training) != record["train_sha256"]:
        raise ValueError("训练集已变化；拒绝评估。")
    test = sample("holdout", salt, record["size"])
    before = evaluate(training, test, record["trials"][0]["config"])
    chosen = record["winner"]
    after = evaluate(training, test, record["trials"][chosen]["config"]) if chosen else before
    return {"salt": salt, "sha256": digest(test), "baseline": before, "selected": after,
            "delta": after["correct"] - before["correct"]}


class Lab:
    """An experiment is frozen on creation; only a once-only reveal can be appended."""
    def __init__(self, db, lock):
        self.db, self.lock = db, lock
        with lock, db:
            db.execute("""CREATE TABLE IF NOT EXISTS experiments (
                id TEXT PRIMARY KEY, data TEXT NOT NULL, salt TEXT NOT NULL, reveal TEXT)""")

    def create(self, body):
        salt = secrets.token_hex(16)
        record = {**search(body), "id": uuid.uuid4().hex, "created": now(),
                  "commitment": digest(salt)}
        with self.lock, self.db:
            self.db.execute("INSERT INTO experiments VALUES (?, ?, ?, NULL)",
                            (record["id"], json.dumps(record), salt))
        return record | {"holdout": None}

    def history(self):
        with self.lock:
            rows = self.db.execute(
                "SELECT data, reveal IS NOT NULL FROM experiments ORDER BY rowid DESC LIMIT 100"
            ).fetchall()
        return [{key: run[key] for key in ("id", "created", "seed", "budget", "size", "winner")}
                | {"revealed": bool(flag), "mode": run.get("mode", "search"),
                   "branch_names": [b["name"] for b in run.get("branches", [])]}
                for run, flag in ((json.loads(v), f) for v, f in rows)]

    def get(self, identifier):
        with self.lock:
            row = self.db.execute("SELECT data, reveal FROM experiments WHERE id=?",
                                  (identifier,)).fetchone()
        if row is None:
            raise KeyError(identifier)
        return json.loads(row[0]) | {"holdout": json.loads(row[1]) if row[1] else None}

    def reveal(self, identifier, body):
        if body.keys() != {"confirm"} or body["confirm"] is not True:
            raise ValueError("需要明确确认后才会评估留出集。")
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            record = self.get(identifier)
            if record["holdout"] is None:
                salt = self.db.execute("SELECT salt FROM experiments WHERE id=?",
                                       (identifier,)).fetchone()[0]
                record["holdout"] = evaluate_holdout(record, salt) | {"opened": now()}
                self.db.execute("UPDATE experiments SET reveal=? WHERE id=?",
                                (json.dumps(record["holdout"]), identifier))
            return record
