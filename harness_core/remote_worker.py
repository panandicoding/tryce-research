"""GPU worker embedded in a private Kaggle script or uploaded to a named Colab session.

This file is sent as text. The local harness never imports project code.
"""
import base64
import json
import os
from pathlib import Path
import sys
import time
import threading
import warnings
import zlib


def _flush(path, result):
    tmp = path.with_suffix(".partial")
    tmp.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def run(payload):
    done = threading.Event()

    def heartbeat():
        while not done.wait(15):
            print("Tryce worker active", flush=True)

    beat = threading.Thread(target=heartbeat, daemon=True)
    beat.start()
    try:
        return _run(payload)
    finally:
        done.set()
        beat.join()


def _run(payload):
    start = time.monotonic()
    spec = json.loads(zlib.decompress(base64.b64decode(payload)))
    import torch
    gpu = torch.cuda
    count = gpu.device_count()
    expected = spec["gpu"]
    if count != spec["count"] or any(expected not in gpu.get_device_name(i).upper() for i in range(count)):
        raise RuntimeError("Incorrect accelerator allocation")
    if expected == "T4" and spec["context"]["dtype"] not in ("float16", "float32"):
        raise RuntimeError("Incompatible precision")
    if spec["context"]["dtype"] == "bfloat16" and not gpu.is_bf16_supported():
        raise RuntimeError("Unsupported precision")
    for i in range(count):
        gpu.reset_peak_memory_stats(i)
    ctx = spec["context"]
    ctx["snapshots"] = {}
    for source in spec["hf_sources"]:
        from huggingface_hub import snapshot_download
        ctx["snapshots"][source["repo_id"]] = snapshot_download(
            repo_id=source["repo_id"], repo_type=source["repo_type"], revision=source["revision"], token=False)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    base = Path("/kaggle/working") if spec["backend"] == "kaggle_t4x2" else Path("/content")
    work = base/"tryce-job"
    work.mkdir(exist_ok=True)
    for name, data in spec["files"].items():
        target = work/name
        if not target.resolve().is_relative_to(work.resolve()):
            raise RuntimeError("Invalid source path")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(data))
    (work/"eval_harness/__init__.py").touch()
    sys.path.insert(0, str(work))
    output = base/"tryce-result.json"
    result = {"fingerprint": spec["fingerprint"], "device_names": [gpu.get_device_name(i) for i in range(count)],
              "dtype": ctx["dtype"],
              "rows": [], "complete": False}
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        from eval_harness.runner import evaluate
        for row in spec["samples"]:
            then = time.monotonic()
            value = evaluate(row, ctx)
            for i in range(count):
                gpu.synchronize(i)
            if value["dtype"] != result["dtype"]:
                raise RuntimeError("Precision drift")
            result["rows"].append(dict(id=row["id"], prediction=value["prediction"], score=value["score"],
                                       tokens=value["tokens"], truncated=value["truncated"],
                                       latency_ms=(time.monotonic()-then)*1000))
            result["convergence_warnings"] = sum(w.category.__name__ == "ConvergenceWarning" for w in captured)
            result["wall_seconds"] = time.monotonic()-start
            result["peak_vram_gb"] = max(gpu.max_memory_allocated(i) for i in range(count))/1024**3
            result["complete"] = len(result["rows"]) == len(spec["samples"])
            _flush(output, result)
