"""Shared, local-only primitives. Gate failures never carry raw payloads or tracebacks."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile


class GateFailure(ValueError):
    """A rejected contract. Errors must never be interpreted as a successful gate."""


def require(condition, message):
    if not condition:
        raise GateFailure(message)


def closed(fn):
    @wraps(fn)
    def checked(*args, **kwargs):
        try:
            result = fn(*args, **kwargs)
            require(result is not None and result is not False, f"{fn.__name__}: missing verdict")
            return result
        except GateFailure:
            raise
        except Exception as exc:
            raise GateFailure(f"{fn.__name__}: {type(exc).__name__}") from None
    return checked


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def _unique(pairs):
    require(len(dict(pairs)) == len(pairs), "duplicate JSON key")
    return dict(pairs)


def _number(s):
    n = float(s)
    require(math.isfinite(n), "non-finite JSON number")
    return n


def safe(path):
    path = Path(path)
    require(not path.is_symlink() and not path.is_junction(), "links and junctions forbidden")
    if path.is_file():
        require(path.stat().st_nlink == 1, "hard-linked artifact")
    return path


def file(root, rel):
    path = safe(root)
    require(path.is_dir(), "missing project directory")
    for part in Path(rel).parts:
        require(part not in (".", "..") and not Path(part).anchor and ":" not in part,
                "invalid artifact path")
        path = safe(path / part)
    return path


@closed
def read(root, rel):
    p = file(root, rel)
    require(p.is_file(), f"missing {rel}")
    return p.read_bytes()


@closed
def parse_json(raw):
    return json.loads(raw, object_pairs_hook=_unique, parse_constant=_number, parse_float=_number)


@closed
def load(root, rel):
    return parse_json(read(root, rel).decode("utf-8"))


@closed
def write(root, rel, data):
    p = file(root, rel)
    if not isinstance(data, bytes):
        data = (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False)+"\n").encode()
    tmp = tempfile.NamedTemporaryFile(dir=p.parent, delete=False)
    name = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        name.replace(p)
    finally:
        name.unlink(missing_ok=True)
    return p


def save_state(root, state):
    """A separate integrity stamp detects a partially written or hand-edited state."""
    write(root, "STAGE.json", state)
    write(root, ".stage.sha256", digest(read(root, "STAGE.json")).encode("ascii"))


@closed
def load_state(root):
    raw = read(root, "STAGE.json")
    require(read(root, ".stage.sha256") == digest(raw).encode("ascii"), "stage integrity failure")
    state = load(root, "STAGE.json")
    require(raw == read(root, "STAGE.json"), "stage changed while reading")
    return state


_writing = ContextVar("writing", default=None)


@contextmanager
def writer(root):
    """A crashed writer leaves a visible busy marker instead of silently racing a second writer."""
    marker = file(root, ".harness.busy")
    # A single Web request checks rev and runs the same locking CLI functions under this marker.
    if _writing.get() == marker:
        yield
        return
    try:
        with marker.open("xb"):
            pass
    except FileExistsError:
        raise GateFailure("project busy; refresh after the active writer finishes") from None
    token = _writing.set(marker)
    try:
        yield
    finally:
        _writing.reset(token)
        marker.unlink()
