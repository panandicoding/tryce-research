"""Reproducible local measurements. CSV is data, never a command or a model input."""
import csv
import hashlib
import io
import math
import statistics
from collections import defaultdict


def table(raw, max_columns=13):
    if not isinstance(raw, str) or len(raw.encode()) > 1_500_000:
        raise ValueError("请提供不超过 1.5 MB 的 UTF-8 CSV。")
    try:
        rows = csv.reader(io.StringIO(raw.lstrip("\ufeff"), newline=""), strict=True)
        header = [x.strip() for x in next(rows)]
        if not 2 <= len(header) <= max_columns or len(set(header)) != len(header) or not all(header):
            raise ValueError(f"请提供 2–{max_columns} 个非空、不重名的列。")
        values = []
        for i, row in enumerate(rows, 2):
            if not row:
                continue
            if len(row) != len(header) or any(not s.strip() for s in row):
                raise ValueError(f"第 {i} 行有缺失值或列数不符。")
            if len(values) >= 20000:
                raise ValueError("一次最多分析 20,000 行。")
            values.append([s.strip() for s in row])
    except (StopIteration, csv.Error):
        raise ValueError("无法解析 CSV，请检查表头和引号。") from None
    if not values:
        raise ValueError("至少需要一行观测数据。")
    return header, values


def number(text):
    try:
        v = float(text)
    except ValueError:
        raise ValueError("数值列应为数字，请去掉百分号或单位。") from None
    if not math.isfinite(v) or abs(v) > 1e15:
        raise ValueError("数据必须是有限数值，绝对值不超过 10¹⁵。")
    return v


def aggregate(raw):
    """Preserve the order of conditions. Only aggregate identical (x, series) cells."""
    header, rows = table(raw)
    names, groups = [], {}
    long = [s.lower() for s in header] == ["x", "series", "value"]
    for row in rows:
        x = row[0]
        pairs = [row[1:]] if long else zip(header[1:], row[1:])
        group = groups.setdefault(x, defaultdict(list))
        if len(groups) > 80 or len(x) > 60:
            raise ValueError("图表最多支持 80 个横轴值，每个不超过 60 字。")
        for name, value in pairs:
            if name not in names:
                names.append(name)
            if len(names) > 12 or len(name) > 60:
                raise ValueError("图表最多支持 12 个系列，系列名不超过 60 字。")
            group[name].append(number(value))
    if any(len(g) != len(names) for g in groups.values()):
        raise ValueError("每个横轴值都需要所有系列的数据，缺失值不会按零计算。")
    def stats(values):
        return {"n": len(values), "mean": statistics.fmean(values),
                "sd": statistics.stdev(values) if len(values) > 1 else None}
    return {"axis": header[0], "series": names, "rows": len(rows),
            "points": [{"x": x, "cells": [stats(g[k]) for k in names]} for x, g in groups.items()]}


def sweep(raw, budget):
    """Baseline first. Select by strict improvement on dev, then evaluate once on test."""
    header, rows = table(raw)
    if [s.lower() for s in header] != ["id", "split", "score", "label"]:
        raise ValueError("阈值搜索需要 id,split,score,label 四列。")
    if type(budget) is not int or budget not in (5, 9, 19, 39):
        raise ValueError("请从可用的搜索预算中选择。")
    data, ids = {"dev": [], "test": []}, set()
    for ident, split, score, label in rows:
        if ident in ids:
            raise ValueError("样本 ID 重复，请排查重复记录和集合间泄漏。")
        ids.add(ident)
        score = number(score)
        if split not in data or not 0 <= score <= 1 or label not in ("0", "1"):
            raise ValueError("split 只能是 dev 或 test，score 在 0–1 之间，label 为 0 或 1。")
        data[split].append((score, int(label)))
    if not all(data.values()):
        raise ValueError("必须分别提供开发集 dev 和留出集 test。")

    def accuracy(split, t):
        return sum((s >= t) == y for s, y in data[split]) * 100 / len(data[split])

    best = .5
    trace = []
    grid = [i / (budget + 1) for i in range(1, budget + 1)]
    for t in [.5] + [t for t in grid if t != .5]:
        score = accuracy("dev", t)
        improved = not trace or score > accuracy("dev", best)
        if improved:
            best = t
        trace.append({"threshold": t, "accuracy": score,
                      "decision": "基线" if not trace else ("保留" if improved else "舍弃")})
    values = "阈值,开发集\n" + "".join(f"{t},{accuracy('dev', t)}\n" for t in grid)
    test = {"threshold": best, "baseline": accuracy("test", .5), "selected": accuracy("test", best),
            "dev_n": len(data["dev"]), "test_n": len(data["test"])}
    return aggregate(values) | {"rows": len(rows), "trace": trace, "test": test, "budget": budget}


def paired(raw, tasks):
    """Score two predictions against the same labels. Rows need not be independent."""
    header, rows = table(raw, 100)
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 20:
        raise ValueError("请至少配置一组真值、基线和对照列，最多 20 组。")
    scored = []
    points = []
    for item in tasks:
        if not isinstance(item, list) or len(item) != 4 or not all(isinstance(x,str) and x.strip() for x in item):
            raise ValueError("每行依次填写任务名、真值、基线预测、对照预测四项。")
        name, *cols = (v.strip() for v in item)
        if len(name)>60 or any(t["x"]==name for t in points):
            raise ValueError("任务名须唯一且不超过 60 字。")
        if len(set(cols))!=3 or not all(col in header for col in cols):
            raise ValueError(f"{name} 的三个列名须与 CSV 表头一致，且彼此不同。")
        y, b, a = map(header.index, cols)
        both = lost = gained = neither = 0
        for row in rows:
            pre, post = row[b] == row[y], row[a] == row[y]
            both += pre and post
            lost += pre and not post
            gained += not pre and post
            neither += not pre and not post
        scored.append(dict(name=name, columns=cols, both=both, lost=lost, gained=gained, neither=neither))
        points.append(dict(x=name, cells=[dict(n=len(rows), mean=100*n/len(rows), sd=None)
                                         for n in (both+lost,both+gained)]))
    return dict(axis="任务",series=["基线","对照"],rows=len(rows),points=points,pairs=scored)


def measure(raw, mode, budget=None, tasks=None):
    if mode not in ("csv", "sweep", "paired", "train"):
        raise ValueError("不支持的分析方式。")
    if mode == "train":
        from training import train
        result = train(raw, budget)
    elif mode == "paired":
        result = paired(raw, tasks)
    else:
        result = sweep(raw, budget) if mode == "sweep" else aggregate(raw)
    return result | {"mode": mode, "sha256": hashlib.sha256(raw.encode()).hexdigest(), "csv": raw}
