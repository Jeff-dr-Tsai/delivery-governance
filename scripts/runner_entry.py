"""Pinned external Python entry; no site hooks or candidate bytecode caches.

This file is copied into the reviewed runner bundle. It is not a trust root by
itself: the external launcher verifies its bytes and supplies the fixed context.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--context", required=True, type=Path)
    parser.add_argument("--context-sha256", required=True)
    parser.add_argument("--script", required=True, type=Path)
    parser.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not sys.flags.isolated or not sys.flags.no_site or not sys.dont_write_bytecode:
        raise RuntimeError("runner requires Python -I -S -B")
    raw = args.context.read_bytes()
    if hashlib.sha256(raw).hexdigest() != args.context_sha256:
        raise RuntimeError("external execution context changed")
    context = json.loads(raw)
    if (str(Path(sys.base_prefix).resolve()) != str(Path(context["pythonBinding"]["basePrefix"]).resolve()) or
            str(Path(sys.executable).resolve()) != str(Path(context["pythonBinding"]["executable"]).resolve()) or
            sys.version != context["pythonBinding"]["version"]):
        raise RuntimeError("child Python does not match the pinned external runtime binding")
    script = args.script.resolve()
    workspace = Path(context["executionWorkspace"]).resolve()
    if not script.is_relative_to(workspace):
        raise RuntimeError("script is outside the verified execution workspace")
    if script.name not in context["scriptNames"]:
        raise RuntimeError("script is not part of the pinned verification toolset")
    expected = context["scriptHashes"].get(script.name)
    if expected is None or hashlib.sha256(script.read_bytes()).hexdigest() != expected:
        raise RuntimeError("verification script changed before child execution")
    for sibling in script.parent.iterdir():
        if sibling.is_symlink() or (hasattr(sibling, "is_junction") and sibling.is_junction()):
            raise RuntimeError("symbolic helper path is not permitted: " + sibling.name)
        if sibling.is_dir() and sibling.name != "__pycache__":
            raise RuntimeError("unverified Python package directory: " + sibling.name)
        if sibling.is_file() and sibling.suffix.lower() in {".py", ".pyc", ".pyd", ".so", ".dll"}:
            helper_hash = context["scriptHashes"].get(sibling.name)
            if sibling.suffix != ".py" or helper_hash is None or hashlib.sha256(sibling.read_bytes()).hexdigest() != helper_hash:
                raise RuntimeError("unverified Python helper or native import artifact: " + sibling.name)
    for path in context["sitePaths"]:
        resolved = Path(path).resolve()
        if resolved.is_relative_to(workspace):
            raise RuntimeError("runtime dependency path is inside the candidate snapshot")
        sys.path.append(str(resolved))
    # No site.addsitedir(): .pth, sitecustomize, and usercustomize never execute.
    sys.path.insert(0, str(script.parent))
    os.environ["DELIVERY_PYTHON_CONTEXT"] = str(args.context.resolve())
    os.environ["DELIVERY_PYTHON_CONTEXT_SHA256"] = args.context_sha256
    os.environ["DELIVERY_RUNNER_ENTRY"] = str(Path(__file__).resolve())
    os.environ["PYTHONPYCACHEPREFIX"] = context["pycachePrefix"]
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    arguments = args.arguments[1:] if args.arguments[:1] == ["--"] else args.arguments
    sys.argv = [str(script), *arguments]
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
