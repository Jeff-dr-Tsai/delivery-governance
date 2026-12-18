"""Candidate-external acceptance entry (DG-R03), using only the trusted stdlib.

Bootstrap trust is supplied by an independently fixed command/digest BEFORE this
file executes. Its own computed hash is merely a consistency check, not adoption.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

EXCLUDED_DIRS = {".git", ".lake", ".venv", ".tools", ".tgrep", "__pycache__", ".mutation-work"}
EXCLUDED_FILES = {"verification/spec-baseline.proposed.json", "docs/delivery-report.md"}


class Rejected(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(value, code, message):
    if not value:
        raise Rejected(code, message)


def nonblank_string(value):
    return isinstance(value, str) and bool(value.strip())


def configured_timeouts(config):
    values = config.get("timeouts")
    require(isinstance(values, dict) and set(values) == {"mutationSeconds", "verificationSeconds"},
            "invalidTimeouts", "trust config must specify both mutationSeconds and verificationSeconds")
    require(all(type(value) is int and 1 <= value <= 86400 for value in values.values()),
            "invalidTimeouts", "timeouts must be integer seconds from 1 to 86400; booleans are not accepted")
    require(values["verificationSeconds"] > values["mutationSeconds"], "invalidTimeouts",
            "verificationSeconds must exceed mutationSeconds")
    return values


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        require(key not in value, "invalidTrustJson", "duplicate JSON property")
        value[key] = item
    return value


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def safe_regular(path):
    require(not path.is_symlink(), "symbolicPath", f"symbolic link is not allowed: {path}")
    if hasattr(path, "is_junction"):
        require(not path.is_junction(), "symbolicPath", f"junction is not allowed: {path}")


def inventory(root, source=False, runtime_kind=None):
    root = Path(root).resolve()
    files = {}
    for directory, children, names in os.walk(root):
        excluded = EXCLUDED_DIRS if source else {"__pycache__"}
        if runtime_kind == "pythonBase":
            excluded = excluded | {"site-packages", "dist-packages"}
        children[:] = sorted(name for name in children if name not in excluded)
        for name in children:
            safe_regular(Path(directory) / name)
        for name in sorted(names):
            path = Path(directory) / name
            relative = path.relative_to(root).as_posix()
            if source and (relative.startswith("verification/results/") or relative in EXCLUDED_FILES):
                continue
            safe_regular(path)
            files[relative] = sha(path)
    require(files, "emptyInventory", f"empty inventory: {root}")
    return files


def inventory_digest(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def external(path, candidate, label):
    path = Path(path).resolve()
    require(not path.is_relative_to(candidate), "candidateTrustRoot", f"{label} must be outside the candidate")
    safe_regular(path)
    return path


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def clean_environment(python, lake=None):
    overrides = {"LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "LD_DEBUG", "LIBRARY_PATH",
        "C_INCLUDE_PATH", "CPLUS_INCLUDE_PATH", "CPATH", "COMPILER_PATH", "GCC_EXEC_PREFIX",
        "CC", "CXX", "CPP", "CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS", "AR", "AS", "LD",
        "NM", "RANLIB", "STRIP", "CL", "_CL_", "INCLUDE", "LIB", "LIBPATH", "BASH_ENV", "ENV", "MAKEFLAGS"}
    prefixes = ("PYTHON", "DELIVERY_", "LEAN_", "LAKE_", "ELAN_", "DYLD_")
    environment = {key: value for key, value in os.environ.items()
                   if key.upper() not in overrides and not key.upper().lstrip("_").startswith(prefixes)}
    system_path = str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32") if os.name == "nt" else "/usr/bin:/bin"
    environment["PATH"] = os.pathsep.join(([str(lake.parent)] if lake is not None else []) + [str(python.parent), system_path])
    return environment


def verify_inputs(candidate, config_path, expected_config_hash):
    require(sys.flags.isolated and sys.flags.no_site, "unsafeBootstrap", "bootstrap must use trusted Python -I -S")
    launcher = external(Path(__file__), candidate, "launcher")
    external(sys.executable, candidate, "bootstrap Python")
    external(sys.base_prefix, candidate, "bootstrap Python base")
    config_path = external(config_path, candidate, "trust config")
    require(re.fullmatch(r"[0-9a-f]{64}", expected_config_hash) and sha(config_path) == expected_config_hash,
            "trustConfigDigestMismatch", "config differs from the independently pinned digest")
    config = read_json(config_path)
    require(config.get("schemaVersion") == "delivery-governance/trusted-runner/0.3", "invalidTrustConfig", "unknown trusted runner config")
    require(config.get("status") == "ADOPTED" and nonblank_string(config.get("adoptedBy")),
            "trustNotAdopted", "runner config is pending independent adoption")
    configured_timeouts(config)
    require(config.get("launcherSha256") == sha(launcher), "launcherDigestMismatch", "launcher differs from adopted config")
    baseline_path = external(config["baseline"]["path"], candidate, "spec baseline")
    require(sha(baseline_path) == config["baseline"]["sha256"], "baselineDigestMismatch", "external spec baseline changed")
    baseline = read_json(baseline_path)
    require(baseline.get("status") == "ADOPTED" and nonblank_string(baseline.get("adoptedBy")),
            "baselineNotAdopted", "spec baseline is pending independent adoption")
    files = inventory(candidate, source=True)
    expected = baseline.get("files")
    require(isinstance(expected, dict) and expected, "invalidBaseline", "baseline file manifest is empty")
    require(set(files) == set(expected), "candidateInventoryMismatch", "candidate file set differs from the externally pinned baseline")
    for relative, digest in expected.items():
        require(files[relative] == digest, "candidateDigestMismatch", f"candidate changed: {relative}")
    require("scripts/verify.py" in files and "scripts/evidence.py" in files, "missingVerifier", "baseline omits required verifier dependencies")
    runtime = config["runtime"]
    require(set(runtime["roots"]) == {"pythonBase", "pythonEnvironment", "leanToolchain"}, "invalidRuntime", "runtime roots are incomplete")
    roots = {}
    for label, pin in runtime["roots"].items():
        root = external(pin["path"], candidate, label)
        require(root.is_dir(), "invalidRuntime", f"runtime root missing: {label}")
        require(not candidate.is_relative_to(root), "candidateTrustRoot", "runtime root must not contain the candidate")
        require(inventory(root, runtime_kind=label) == pin["files"], "runtimeDigestMismatch", f"runtime dependency inventory changed: {label}")
        roots[label] = root
    python = external(runtime["pythonExecutable"], candidate, "verification Python")
    lake = external(runtime["lakeExecutable"], candidate, "Lean/Lake toolchain")
    require(python.is_file() and python.is_relative_to(roots["pythonEnvironment"]), "invalidRuntime", "Python is outside pinned environment")
    require(lake.is_file() and lake.is_relative_to(roots["leanToolchain"]), "invalidRuntime", "Lake is outside pinned toolchain")
    venv_config = roots["pythonEnvironment"] / "pyvenv.cfg"
    require(roots["pythonEnvironment"] != roots["pythonBase"], "invalidRuntime", "use a separate pinned external virtual environment")
    if roots["pythonEnvironment"] != roots["pythonBase"]:
        require(venv_config.is_file(), "pythonBaseMismatch", "external virtual environment has no pinned pyvenv.cfg")
        settings = {}
        for line in venv_config.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip().lower()] = value.strip()
        home = Path(settings.get("home", "")).resolve()
        require(home == roots["pythonBase"] or home.is_relative_to(roots["pythonBase"]),
                "pythonBaseMismatch", "pyvenv.cfg refers to an unpinned Python base")
    for site in runtime["sitePaths"]:
        site = external(site, candidate, "dependency site path")
        require(site.is_relative_to(roots["pythonEnvironment"]), "invalidRuntime", "only the pinned virtual environment may supply third-party dependencies")
    entry = external(config["runnerEntry"]["path"], candidate, "runner entry")
    require(sha(entry) == config["runnerEntry"]["sha256"], "runnerEntryDigestMismatch", "external runner entry changed")
    return config, baseline_path, files, python, lake, entry


def runtime_binding(python, runtime, pycache):
    command = [str(python), "-I", "-S", "-B", "-X", f"pycache_prefix={pycache}", "-c",
               "import json,sys; print(json.dumps({'basePrefix':sys.base_prefix,'executable':sys.executable,'version':sys.version}))"]
    result = subprocess.run(command, env=clean_environment(python), stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
    require(result.returncode == 0, "pythonProbeFailed", "pinned external Python did not start in isolated mode")
    observed = json.loads(result.stdout)
    require(Path(observed["basePrefix"]).resolve() == Path(runtime["roots"]["pythonBase"]["path"]).resolve(),
            "pythonBaseMismatch", "actual Python base differs from the pinned dependency root")
    require(Path(observed["executable"]).resolve() == python, "pythonExecutableMismatch", "actual interpreter differs from the pinned executable")
    expected = runtime.get("binding")
    require(expected is not None and observed == expected, "pythonBindingMismatch", "actual Python binding/version differs from adopted configuration")
    return observed


def make_snapshot(candidate, files, run_directory):
    snapshot = run_directory / "source"
    snapshot.mkdir(parents=True, exist_ok=False)
    for relative, expected in files.items():
        destination = (snapshot / relative).resolve()
        require(destination.is_relative_to(snapshot.resolve()), "invalidBaseline", "baseline path escapes snapshot")
        raw = (candidate / relative).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == expected, "candidateChangedDuringCopy", f"candidate changed while snapshotting: {relative}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("xb") as stream:
            stream.write(raw)
        require(sha(destination) == expected, "snapshotDigestMismatch", f"snapshot copy differs: {relative}")
    require(inventory(snapshot, source=True) == files, "snapshotDigestMismatch", "snapshot inventory differs")
    return snapshot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--trust-config", required=True, type=Path)
    parser.add_argument("--trust-config-sha256", required=True)
    parser.add_argument("--check-only", action="store_true", help="Validate trust inputs only; cannot issue readiness.")
    args = parser.parse_args()
    run_id = uuid.uuid4().hex
    receipt = {"schemaVersion": "delivery-governance/trusted-receipt/0.3", "runId": run_id,
               "status": "REJECTED", "deliveryStatus": "NOT_READY", "bootstrapTrust": "EXTERNALLY_PINNED_COMMAND_AND_DIGESTS"}
    run_directory = None
    try:
        candidate = args.candidate.resolve()
        config, baseline, files, python, lake, entry = verify_inputs(candidate, args.trust_config, args.trust_config_sha256)
        receipt.update(originalCandidate=str(candidate), sourceArtifactDigest=inventory_digest(files),
                       trustConfigSha256=args.trust_config_sha256, baselineSha256=sha(baseline),
                       launcherSha256=sha(Path(__file__)), testOnly=config.get("testOnly", False))
        timeouts = configured_timeouts(config)
        receipt["executionTimeouts"] = timeouts
        run_root = external(config["runDirectory"], candidate, "trusted run directory")
        require(not candidate.is_relative_to(run_root), "candidateTrustRoot", "run directory must not contain candidate")
        for pin in config["runtime"]["roots"].values():
            require(not run_root.is_relative_to(Path(pin["path"]).resolve()), "invalidRunDirectory", "run outputs would change pinned runtime files")
        run_directory = run_root / run_id
        run_directory.mkdir(parents=True, exist_ok=False)
        pycache = run_directory / "empty-pycache"
        pycache.mkdir()
        receipt["runtimeBinding"] = runtime_binding(python, config["runtime"], pycache)
        if args.check_only:
            receipt["status"] = "TRUST_INPUTS_VERIFIED"
        else:
            snapshot = make_snapshot(candidate, files, run_directory)
            receipt["executionWorkspace"] = str(snapshot)
            context = {"executionWorkspace": str(snapshot), "pycachePrefix": str(pycache),
                       "testFixtureRoot": str(run_directory / "controls"),
                       "sourceArtifactDigest": receipt["sourceArtifactDigest"],
                       "pythonBinding": receipt["runtimeBinding"],
                       "sitePaths": config["runtime"]["sitePaths"],
                       "scriptNames": [Path(path).name for path in files if path.startswith("scripts/") and path.endswith(".py")],
                       "scriptHashes": {Path(path).name: digest for path, digest in files.items()
                                        if path.startswith("scripts/") and path.endswith(".py")}}
            context_path = run_directory / "execution-context.json"
            write_json(context_path, context)
            command = [str(python), "-I", "-S", "-B", "-X", f"pycache_prefix={pycache}", str(entry),
                       "--context", str(context_path), "--context-sha256", sha(context_path),
                       "--script", str(snapshot / "scripts/verify.py"), "--", "--lake", str(lake),
                       "--spec-baseline", str(baseline), "--run-id", run_id,
                       "--mutation-timeout-seconds", str(timeouts["mutationSeconds"])]
            environment = clean_environment(python, lake)
            environment["PYTHONPYCACHEPREFIX"] = str(pycache)
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            try:
                process = subprocess.run(command, cwd=snapshot, env=environment, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, encoding="utf-8", timeout=timeouts["verificationSeconds"])
            except subprocess.TimeoutExpired as error:
                def text(value):
                    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else (value or "")
                (run_directory / "runner.stdout.log").write_text(text(error.stdout), encoding="utf-8")
                (run_directory / "runner.stderr.log").write_text(text(error.stderr) +
                    f"\nTIMEOUT after {timeouts['verificationSeconds']}s\n", encoding="utf-8")
                raise Rejected("runnerTimeout", "verified runner timed out; partial logs retained") from error
            (run_directory / "runner.stdout.log").write_text(process.stdout, encoding="utf-8")
            (run_directory / "runner.stderr.log").write_text(process.stderr, encoding="utf-8")
            report_path = snapshot / "verification/results/runs" / run_id / "verification.json"
            require(report_path.is_file(), "missingRunReport", "verified runner did not produce its bound report")
            report = read_json(report_path)
            receipt["verificationReport"] = {"path": str(report_path), "runId": run_id,
                "sourceArtifactDigest": receipt["sourceArtifactDigest"], "sha256": sha(report_path)}
            require(report.get("runId") == run_id and report.get("sourceArtifactDigest") == receipt["sourceArtifactDigest"],
                    "reportBindingMismatch", "runner report belongs to a different source or run")
            require(report.get("executionTimeouts", {}).get("mutationSeconds") == timeouts["mutationSeconds"],
                    "timeoutBindingMismatch", "runner did not report the pinned mutation timeout")
            require(inventory(snapshot, source=True) == files, "snapshotChanged", "execution source changed during verification")
            require(process.returncode == 0 and report.get("checksPassed") is True and
                    len(report.get("stages", [])) == 11 and all(row.get("status") == "PASS" for row in report["stages"]),
                    "acceptanceFailed", "one or more acceptance gates did not pass")
            receipt["status"] = "PASS"
            if not config.get("testOnly", False):
                receipt["deliveryStatus"] = "READY_FOR_REVIEW"
        write_json(run_directory / "receipt.json", receipt)
        print(json.dumps({**receipt, "receiptPath": str(run_directory / "receipt.json"), "receiptSha256": sha(run_directory / "receipt.json")}))
        return 0
    except Rejected as error:
        receipt.update(errorCode=error.code, error=str(error))
    except Exception as error:
        receipt.update(errorCode="launcherFailure", error=str(error))
    if run_directory is not None:
        write_json(run_directory / "receipt.json", receipt)
        receipt.update(receiptPath=str(run_directory / "receipt.json"), receiptSha256=sha(run_directory / "receipt.json"))
    print(json.dumps(receipt))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
