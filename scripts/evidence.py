"""Immutable execution evidence and explicit run/source bindings (DG-R02)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import uuid
import sys


def run_id(value=None):
    value = value or uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}", value):
        raise ValueError("invalid run ID")
    return value


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def context(root, supplied_id=None, supplied_digest=None):
    # Import only in the already-selected candidate runner, never in the trusted launcher.
    import verify
    actual = verify.source_inventory(Path(root))["digest"]
    if supplied_digest is not None and supplied_digest != actual:
        raise ValueError("source artifact differs from the parent run's fixed input")
    return {"runId": run_id(supplied_id), "sourceArtifactDigest": actual}


def reference(path, root, metadata, kind="json"):
    path = Path(path).resolve()
    root = Path(root).resolve()
    return {"path": path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path),
            **metadata, "sha256": digest(path), "kind": kind}


def write_json(path, value, metadata):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never replace a report. Re-running requires a distinct run ID or output path.
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps({**value, **metadata}, indent=2, ensure_ascii=False) + "\n")


def assert_unchanged(path, expected_digest):
    if digest(path) != expected_digest:
        raise RuntimeError(f"previous stage report changed: {path}")


def python_command(script, *arguments, root=None):
    """Propagate an external isolated runtime without treating its context as approval."""
    script = (Path(root or Path.cwd()) / script).resolve()
    context_path = os.environ.get("DELIVERY_PYTHON_CONTEXT")
    if context_path:
        context = json.loads(Path(context_path).read_text(encoding="utf-8"))
        return [sys.executable, "-I", "-S", "-B", "-X", "pycache_prefix=" + context["pycachePrefix"],
                os.environ["DELIVERY_RUNNER_ENTRY"], "--context", context_path,
                "--context-sha256", os.environ["DELIVERY_PYTHON_CONTEXT_SHA256"],
                "--script", str(script), "--", *map(str, arguments)]
    return [sys.executable, "-B", str(script), *map(str, arguments)]
