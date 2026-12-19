"""Synthetic experiment: compare mean and median under one outlier."""
import json
import random
import statistics
import sys

job = json.load(sys.stdin)
rng = random.Random(job["seed"])
values = [rng.gauss(0, 1) for _ in range(30)] + [50]
estimate = {"mean": statistics.mean, "median": statistics.median}[job["condition"]]
print(json.dumps({"score": abs(estimate(values))}))
