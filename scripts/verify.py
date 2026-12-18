"""Reproducible v0.3 acceptance gates; no governance logic is implemented here.

Formal acceptance requires an externally supplied, independently adopted spec
baseline. --development continues independent checks after failures but can never
report READY_FOR_REVIEW. --propose-baseline emits review material, not approval.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time
import evidence

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "verification/results"
RUN_METADATA = {}
DEFAULT_COMMAND_TIMEOUT_SECONDS = 1200
DEFAULT_MUTATION_TIMEOUT_SECONDS = 7200
EXCLUDED_DIRS = {".git", ".lake", ".venv", ".tools", ".tgrep", "__pycache__", ".mutation-work"}
EXCLUDED_FILES = {"verification/spec-baseline.proposed.json", "docs/delivery-report.md"}
REQUIRED = """mkInitialState_sound applyEvent_sound applyEvent_complete applyEvent_deterministic
step_preserves_invariant canMergeBool_correct checkInvariant_correct reachable_safe
replayEvents_reachable replayEvents_safe replayEvents_trace_exact reachable_attempt_mono
reachable_identity_preserved reachable_audit_prefix runs_audit_length runs_audit_strict_of_nonempty
reachable_findings_preserved reachable_resolutions_prefix reachable_usedIds_mono reachable_ciHighWater_mono
baseline_unchanged_without_merge resubmit_invalidates_evidence accepted_ci_invalidates_approval
revoke_clears_approval merged_absorbing reachable_from_merged_eq active_evidence_provenance
active_approval_provenance merged_evidence_history witness_direct witness_revalidation""".split()
REQUIRED = {"DeliveryGovernance." + name for name in REQUIRED}
MODULE_ROOTS = (
    "DeliveryGovernance.Formal.All", "DeliveryGovernance", "Main",
    "Tools.ToolchainProbe", "Tools.ProofAudit",
)


class GateFailure(RuntimeError):
    pass


class GateNotRun(GateFailure):
    """A gate could not execute because its prerequisite was unavailable."""


def timeout_seconds(value):
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("timeout must be an integer from 1 to 86400 seconds") from None
    if not 1 <= seconds <= 86400:
        raise argparse.ArgumentTypeError("timeout must be an integer from 1 to 86400 seconds")
    return seconds


def require(condition, message):
    if not condition:
        raise GateFailure(message)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_files(root=ROOT):
    root = Path(root).resolve()
    for parent, directories, files in os.walk(root):
        directories[:] = sorted(d for d in directories if d not in EXCLUDED_DIRS)
        for directory in directories:
            path = Path(parent) / directory
            require(not path.is_symlink(), f"source directory symlink is not supported: {path.relative_to(root).as_posix()}")
        for name in sorted(files):
            path = Path(parent) / name
            rel = path.relative_to(root).as_posix()
            if rel.startswith("verification/results/") or rel in EXCLUDED_FILES:
                continue
            require(not path.is_symlink(), f"source symlink is not supported: {rel}")
            yield path


def source_inventory(root=ROOT):
    root = Path(root).resolve()
    files = {p.relative_to(root).as_posix(): sha256(p) for p in source_files(root)}
    digest = hashlib.sha256(json.dumps(files, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"algorithm": "sha256", "digest": digest, "files": files}


def resolve_source(root, relative):
    require(isinstance(relative, str) and relative and not Path(relative).is_absolute(), "baseline paths must be relative")
    path = (root / relative).resolve()
    require(path != root.resolve() and path.is_relative_to(root.resolve()), f"path escapes source root: {relative}")
    return path


def protected_paths(root=ROOT):
    root = Path(root).resolve()
    declaration = read_json(root / "verification/protected-files.json")
    require(declaration.get("schemaVersion") == "delivery-governance/protected-files/0.3", "unknown protected list version")
    paths = declaration.get("files", [])
    require(isinstance(paths, list) and paths and all(isinstance(path, str) for path in paths),
            "protected files list is empty or malformed")
    require(len(paths) == len(set(paths)), "protected files list is duplicated")
    mandatory = {"verification/protected-files.json", "verification/required-theorems.json",
        "DeliveryGovernance/Core/Step.lean", "DeliveryGovernance/Formal/Invariants.lean",
        "DeliveryGovernance/Formal/SpecLock.lean", "DeliveryGovernance/Formal/All.lean",
        "DeliveryGovernance.lean", "Main.lean", "Tools/ProofAudit.lean", "Tools/ToolchainProbe.lean",
        "scripts/verify.py", "scripts/mutation_verify.py", "lean-toolchain", "lakefile.lean", "lake-manifest.json"}
    # Protect the full source artifact, including new transitive dependencies,
    # fixtures, verifier scripts and settings. Generated reports and installed
    # toolchains are excluded by source_files, not by a candidate-chosen list.
    mandatory.update(path.relative_to(root).as_posix() for path in source_files(root))
    missing = mandatory - set(paths)
    require(not missing, "protected list lacks mandatory semantic/verifier files: " + ", ".join(sorted(missing)))
    for relative in paths:
        require(not relative.startswith("verification/results/") and relative not in EXCLUDED_FILES,
                f"generated report cannot be a protected source input: {relative}")
        require(resolve_source(root, relative).is_file(), f"protected file missing: {relative}")
    return paths


def propose_baseline(destination):
    paths = protected_paths()
    proposal = {"schemaVersion": "delivery-governance/spec-baseline/0.3", "status": "PROPOSED",
        "adoptedBy": None, "specVersion": "0.3", "sourceDigest": source_inventory()["digest"],
        "files": {relative: sha256(ROOT / relative) for relative in sorted(paths)},
        "note": "Review and independently adopt outside the candidate. This proposal is not a trusted baseline."}
    destination = Path(destination).resolve()
    require(not destination.exists(), "refusing to overwrite an existing baseline proposal")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(proposal, indent=2) + "\n", encoding="utf-8", newline="\n")
    return {"proposal": str(destination), "status": "PROPOSED", "files": len(paths)}


def compare_protected_files(hashes, root=ROOT):
    require(isinstance(hashes, dict) and hashes, "baseline file hashes missing")
    # Check the baseline's own list first: a candidate cannot shrink its protected list.
    for relative, expected in hashes.items():
        candidate = resolve_source(root, relative)
        require(candidate.is_file(), f"protected file removed: {relative}")
        require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected), f"invalid expected hash: {relative}")
        require(sha256(candidate) == expected, f"protected semantic change: {relative}")
    require(set(protected_paths(root)) == set(hashes), "protected set differs from adopted baseline")
    return {"status": "MATCH", "files": len(hashes)}


def verify_protection(path, root=ROOT):
    if path is None:
        raise GateNotRun("spec baseline pending review: supply --spec-baseline with an externally adopted baseline")
    baseline_path = Path(path).resolve()
    require(not baseline_path.is_relative_to(root.resolve()), "an adopted baseline must be supplied outside the candidate source tree")
    baseline = read_json(baseline_path)
    require(baseline.get("schemaVersion") == "delivery-governance/spec-baseline/0.3", "unknown spec baseline format")
    require(baseline.get("status") == "ADOPTED", "spec baseline is not marked ADOPTED by the independent adopting process")
    require(isinstance(baseline.get("adoptedBy"), str) and baseline["adoptedBy"].strip(), "baseline adoption identity is missing")
    comparison = compare_protected_files(baseline.get("files"), root)
    return {**comparison, "baselineDigest": sha256(baseline_path), "adoptedBy": baseline["adoptedBy"]}


def check_manifest(root=ROOT):
    data = read_json(root / "verification/required-theorems.json")
    entries = data.get("requiredTheorems", [])
    require(isinstance(entries, list) and entries, "manifest empty")
    names = [e.get("name") for e in entries]
    require(all(isinstance(name, str) for name in names), "manifest has malformed name")
    require(len(names) == len(set(names)), "manifest duplicate names")
    require(REQUIRED.issubset(names), "manifest missing required theorem: " + ", ".join(sorted(REQUIRED - set(names))))
    return names


def lean_imports(text):
    """Read the import header, excluding nested Lean comments and later code.

    This project uses ordinary ASCII module names. Unsupported header syntax
    fails closed instead of accidentally treating a commented import as live.
    The subsequent clean build and runtime loaded-module audit are independent
    checks of what Lean actually compiled and imported.
    """
    output = []
    depth = 0
    in_string = False
    index = 0
    while index < len(text):
        if in_string:
            output.append(text[index])
            if text[index] == "\\" and index + 1 < len(text):
                output.append(text[index + 1])
                index += 2
            else:
                if text[index] == '"':
                    in_string = False
                index += 1
        elif depth:
            if text.startswith("/-", index):
                depth += 1
                index += 2
            elif text.startswith("-/", index):
                depth -= 1
                index += 2
            else:
                output.append("\n" if text[index] == "\n" else " ")
                index += 1
        elif text.startswith("/-", index):
            depth = 1
            output.append(" ")
            index += 2
        elif text.startswith("--", index):
            end = text.find("\n", index)
            index = len(text) if end < 0 else end
        else:
            if text[index] == '"':
                in_string = True
            output.append(text[index])
            index += 1
    require(depth == 0, "module source has an unterminated block comment")
    imports = []
    for line in "".join(output).splitlines():
        line = line.strip().lstrip("\ufeff")
        if not line or line in {"prelude", "module"}:
            continue
        match = re.fullmatch(r"(?:(?:public|private|meta)\s+)*import\s+(.+)", line)
        if not match:
            break
        names = match[1].split()
        require(names and all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9']*(?:\.[A-Za-z_][A-Za-z_0-9']*)*", name)
                              for name in names), "unsupported module import syntax: " + line)
        imports.extend(names)
    return imports


def check_module_coverage(root=ROOT):
    root = Path(root).resolve()
    modules = {}
    for path in source_files(root):
        if path.suffix != ".lean" or path.relative_to(root).as_posix() == "lakefile.lean":
            continue
        parts = path.relative_to(root).with_suffix("").parts
        require(all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9']*", part) for part in parts),
                f"noncanonical project module path: {path.relative_to(root).as_posix()}")
        module = ".".join(parts)
        require(module not in modules, f"duplicate local module name: {module}")
        modules[module] = path
    require(modules, "no project Lean modules found")
    unaudited = {module for module in modules if not (
        module == "DeliveryGovernance" or module.startswith("DeliveryGovernance.") or
        module == "Main" or module.startswith("Tools."))}
    require(not unaudited, "project modules outside the audited namespaces: " + ", ".join(sorted(unaudited)))
    imports = {module: lean_imports(path.read_text(encoding="utf-8")) for module, path in modules.items()}

    def closure(roots):
        visited = set()
        pending = list(roots)
        while pending:
            module = pending.pop()
            if module in visited:
                continue
            require(module in modules, f"local imported module missing: {module}")
            visited.add(module)
            for dependency in imports[module]:
                if dependency in modules:
                    pending.append(dependency)
                else:
                    require(dependency.split(".", 1)[0] in {"Lean", "Std", "Init", "Lake"},
                            f"unresolved local or unpinned external module: {dependency}")
        return visited

    visited = closure(MODULE_ROOTS)
    formal = {module for module in modules if module.startswith("DeliveryGovernance.Formal.")}
    formal_visited = closure(["DeliveryGovernance.Formal.All"])
    require(formal.issubset(formal_visited), "formal modules omitted from All: " + ", ".join(sorted(formal - formal_visited)))
    require("DeliveryGovernance.Formal.SpecLock" in formal_visited, "SpecLock is not imported")
    require(set(modules).issubset(visited), "project modules omitted from build/audit roots: " +
            ", ".join(sorted(set(modules) - visited)))
    return {"roots": list(MODULE_ROOTS), "projectModules": sorted(modules),
            "formalModules": sorted(formal), "formalReachableModules": sorted(formal_visited),
            "reachableModules": sorted(visited)}


def executable_path(name, root=ROOT):
    return root / ".lake/build/bin" / (name + (".exe" if os.name == "nt" else ""))


def run(command, log_name, *, cwd=ROOT, timeout=DEFAULT_COMMAND_TIMEOUT_SECONDS):
    RESULTS.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    try:
        proc = subprocess.run([str(x) for x in command], cwd=cwd, encoding="utf-8", errors="replace",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        def text(value):
            return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else (value or "")
        log = RESULTS / (log_name + ".log")
        with log.open("x", encoding="utf-8") as stream:
            stream.write(text(error.stdout) + "\nSTDERR:\n" + text(error.stderr) + f"\nTIMEOUT after {timeout}s\n")
        raise GateFailure(f"command timed out after {timeout}s: {log.relative_to(ROOT)}") from error
    output = proc.stdout + ("\nSTDERR:\n" + proc.stderr if proc.stderr else "")
    log = RESULTS / (log_name + ".log")
    with log.open("x", encoding="utf-8") as stream:
        stream.write(output)
    require(proc.returncode == 0, f"command failed ({proc.returncode}): {log.relative_to(ROOT)}")
    # The project enables warningAsError, but log evidence adds a backstop.
    require(not re.search(r"declaration uses ['`]sorry|contains sorry|unsolved goals", output, re.I),
            f"incomplete proof warning: {log.relative_to(ROOT)}")
    return {"command": [str(x) for x in command], "exit": proc.returncode,
            "timeoutSeconds": timeout,
            "seconds": round(time.monotonic() - started, 3),
            "log": evidence.reference(log, ROOT, RUN_METADATA, "log"), "stdout": proc.stdout}


def proof_audit(lake):
    names = check_manifest()
    output = run([lake, "exe", "proof-audit", "verification/required-theorems.json"], "proof-audit")
    result = json.loads(output.pop("stdout"))
    require(result.get("status") == "PASS", "proof audit reported failure")
    required = result.get("required", [])
    require({item["name"] for item in required} == set(names), "proof audit omitted manifest declarations")
    all_proofs = result.get("allProjectProofDeclarations", [])
    require(all_proofs, "proof audit returned no project proofs")
    allowed = {"propext", "Classical.choice", "Quot.sound"}
    for proof in required + all_proofs:
        require(proof.get("status") == "PASS" and set(proof["axioms"]).issubset(allowed), "invalid proof audit result")
    coverage = check_module_coverage()
    require(set(coverage["projectModules"]) <= set(result["loadedModules"]),
            "runtime proof audit did not load all project modules")
    require(set(result.get("auditedRoots", [])) == set(MODULE_ROOTS),
            "runtime proof audit roots differ from the protected build roots")
    evidence.write_json(RESULTS / "proof-audit.json", result, RUN_METADATA)
    return {**output, "required": len(required), "projectProofDeclarations": len(all_proofs),
            "report": evidence.reference(RESULTS / "proof-audit.json", ROOT, RUN_METADATA)}


def dependencies():
    found = {}
    for line in (ROOT / "requirements-verification.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==")
        actual = importlib.metadata.version(name)
        require(actual == version, f"verification dependency {name}: expected {version}, found {actual}")
        found[name] = actual
    return found


def regression_coverage():
    manifest = read_json(ROOT / "fixtures/manifest.json")
    expected = {f"TC-P{i:03d}" for i in range(1, 16)} | {f"TC-N{i:03d}" for i in range(1, 36)} | set("ABCDEFGH")
    result = read_json(RESULTS / "contracts.json")
    require(all(result.get(key) == value for key, value in RUN_METADATA.items()), "contract report belongs to a different run/source")
    require(result.get("mode") == "schema-and-cli" and result.get("status") == "PASS", "CLI fixture execution is not PASS")
    covered = {item for row in result["results"] if row.get("cli") == "PASS" for item in row.get("covers", [])}
    require(expected <= covered, "regression coverage missing: " + ", ".join(sorted(expected - covered)))
    names = [case["name"] for case in manifest["cases"]]
    require(len(names) == len(set(names)), "duplicate fixture names")
    return {"covered": sorted(covered), "cases": len(names), "coreOnlyObligations": manifest["coreOnlyObligations"],
            "report": evidence.reference(RESULTS / "contracts.json", ROOT, RUN_METADATA)}


def source_git(root=ROOT):
    if not (root / ".git").exists():
        return {"status": "NOT_A_GIT_CHECKOUT"}
    git = shutil.which("git")
    if git is None:
        return {"status": "GIT_UNAVAILABLE"}
    try:
        def query(*args):
            process = subprocess.run([git, "-C", str(root), *args], stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, encoding="utf-8", timeout=15)
            require(process.returncode == 0, "Git metadata query failed")
            return process.stdout
        head = query("rev-parse", "HEAD").strip()
        branch = query("rev-parse", "--abbrev-ref", "HEAD").strip()
        status = query("status", "--porcelain=v1", "--untracked-files=all")
        return {"status": "OBSERVED", "head": head, "branch": branch, "workingTreeDirty": bool(status),
                "porcelainStatusSha256": hashlib.sha256(status.encode("utf-8")).hexdigest()}
    except Exception as error:
        return {"status": "GIT_UNAVAILABLE", "reason": str(error)}


def main():
    global RESULTS, RUN_METADATA
    parser = argparse.ArgumentParser()
    parser.add_argument("--lake", default=os.environ.get("DELIVERY_LAKE") or shutil.which("lake"))
    parser.add_argument("--spec-baseline", type=Path)
    parser.add_argument("--development", action="store_true")
    parser.add_argument("--propose-baseline", type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--mutation-timeout-seconds", type=timeout_seconds,
        default=DEFAULT_MUTATION_TIMEOUT_SECONDS,
        help="Whole mutation-stage deadline (1..86400 seconds; default: 7200). Does not waive any gate.")
    args = parser.parse_args()
    if args.propose_baseline:
        print(json.dumps(propose_baseline(args.propose_baseline)))
        return 0
    require(args.lake, "Lake not found; use --lake with the pinned toolchain")
    lake = Path(args.lake).resolve()
    stages = []
    ready = False
    inventory = source_inventory()
    RUN_METADATA = {"runId": evidence.run_id(args.run_id), "sourceArtifactDigest": inventory["digest"]}
    RESULTS = ROOT / "verification/results/runs" / RUN_METADATA["runId"]
    RESULTS.mkdir(parents=True, exist_ok=False)
    fixed = {"sourceArtifact": inventory, "toolchain": (ROOT / "lean-toolchain").read_text(encoding="utf-8").strip(),
             "sourceGit": source_git(),
             "platform": platform.platform(), "machine": platform.machine(), "python": sys.version,
             "mode": "development" if args.development else "candidate-checks",
             "executionTimeouts": {"mutationSeconds": args.mutation_timeout_seconds,
                                   "defaultCommandSeconds": DEFAULT_COMMAND_TIMEOUT_SECONDS},
             "executionAuthority": "CANDIDATE_SELF_CHECK",
             "specBaseline": str(args.spec_baseline) if args.spec_baseline else None}

    def stage(name, action):
        started = time.monotonic()
        row = {"stage": name, "status": "NOT_RUN"}
        stages.append(row)
        print(f"[{name}] running", file=sys.stderr, flush=True)
        try:
            row["evidence"] = action()
            row["status"] = "PASS"
        except GateNotRun as error:
            row.update(status="NOT_RUN", reason=str(error))
            if not args.development:
                raise
        except Exception as error:
            row.update(status="FAIL", error=str(error))
            if not args.development:
                raise
        finally:
            row["seconds"] = round(time.monotonic() - started, 3)
            stage_path = RESULTS / "stages" / (name + ".json")
            evidence.write_json(stage_path, row, RUN_METADATA)
            row["report"] = evidence.reference(stage_path, ROOT, RUN_METADATA)
            print(f"[{name}] {row['status']}", file=sys.stderr, flush=True)

    def fixed_inputs():
        lean = run([lake, "env", "lean", "--version"], "lean-version")
        expected = fixed["toolchain"].split(":v")[-1]
        observed = re.search(r"\bversion ([^,\s)]+)", lean["stdout"])
        require(observed is not None and observed.group(1) == expected,
                "running Lean version differs from lean-toolchain")
        return {"sourceDigest": inventory["digest"], "dependencies": dependencies(),
                "executionTimeouts": fixed["executionTimeouts"],
                "lean": lean["stdout"].strip(), "lake": run([lake, "--version"], "lake-version")["stdout"].strip()}

    def clean_build():
        clean = run([lake, "clean"], "clean")
        build = run([lake, "build", "DeliveryGovernance", "delivery-governance", "core-tests", "proof-audit", "toolchain-probe", "DeliveryGovernance.Formal.All"], "clean-build")
        return {"clean": clean, "build": build}

    def core_tests():
        probe = run([lake, "exe", "toolchain-probe"], "toolchain-probe")
        core = run([lake, "exe", "core-tests"], "core-tests")
        controls = run(evidence.python_command("scripts/test_trusted_launcher.py", "--run-id", RUN_METADATA["runId"],
            "--source-digest", inventory["digest"], "--report", RESULTS / "trusted-launcher-tests.json", root=ROOT),
            "trusted-launcher-tests", timeout=1200)
        controls["report"] = evidence.reference(RESULTS / "trusted-launcher-tests.json", ROOT, RUN_METADATA)
        timeouts = run(evidence.python_command("scripts/test_verification_timeouts.py", "--run-id", RUN_METADATA["runId"],
            "--source-digest", inventory["digest"], "--report", RESULTS / "timeout-controls.json", root=ROOT),
            "timeout-controls")
        timeouts["report"] = evidence.reference(RESULTS / "timeout-controls.json", ROOT, RUN_METADATA)
        return {"probe": probe, "core": core, "trustedLauncherControls": controls, "timeoutControls": timeouts}

    def cli_tests():
        # In development mode, an unfinished formal entry must not suppress useful CLI checks.
        run([lake, "build", "delivery-governance"], "cli-build")
        result = run(evidence.python_command("scripts/test_contracts.py", "--exe", executable_path("delivery-governance"),
            "--report", RESULTS / "contracts.json", "--run-id", RUN_METADATA["runId"],
            "--source-digest", inventory["digest"], root=ROOT), "contracts-cli")
        return {**result, "report": evidence.reference(RESULTS / "contracts.json", ROOT, RUN_METADATA)}

    def schema_tests():
        result = run(evidence.python_command("scripts/test_contracts.py", "--schema-only",
            "--report", RESULTS / "schemas.json", "--run-id", RUN_METADATA["runId"],
            "--source-digest", inventory["digest"], root=ROOT), "schemas")
        return {**result, "report": evidence.reference(RESULTS / "schemas.json", ROOT, RUN_METADATA)}

    try:
        stage("01-fixed-inputs", fixed_inputs)
        stage("02-spec-protection", lambda: verify_protection(args.spec_baseline))
        stage("03-clean-build", clean_build)
        stage("04-module-coverage", check_module_coverage)
        stage("05-proof-audit", lambda: proof_audit(lake))
        stage("06-core-and-witness", core_tests)
        stage("07-json-contract", schema_tests)
        stage("08-cli-integration", cli_tests)
        stage("09-regression", regression_coverage)
        def mutations():
            if not all(row["status"] == "PASS" for row in stages if row["stage"] not in {"02-spec-protection", "10-mutation"}):
                raise GateNotRun("a normally passing implementation is required before mutation verification")
            previous_contracts_hash = sha256(RESULTS / "contracts.json")
            command = evidence.python_command("scripts/mutation_verify.py", "--lake", lake,
                "--run-id", RUN_METADATA["runId"], "--source-digest", inventory["digest"],
                "--stage08-report", RESULTS / "contracts.json", "--report", RESULTS / "mutation/mutations.json", root=ROOT)
            if args.spec_baseline:
                command.extend(["--spec-baseline", args.spec_baseline])
            try:
                observed = run(command, "mutation", timeout=args.mutation_timeout_seconds)
            finally:
                evidence.assert_unchanged(RESULTS / "contracts.json", previous_contracts_hash)
            return {**observed, "report": evidence.reference(RESULTS / "mutation/mutations.json", ROOT, RUN_METADATA),
                    "stage08ReportPreserved": evidence.reference(RESULTS / "contracts.json", ROOT, RUN_METADATA)}
        stage("10-mutation", mutations)
    except Exception:
        pass  # The report below preserves the first failed gate and all NOT_RUN stages.
    finally:
        for name in ["01-fixed-inputs", "02-spec-protection", "03-clean-build", "04-module-coverage", "05-proof-audit",
                     "06-core-and-witness", "07-json-contract", "08-cli-integration", "09-regression", "10-mutation"]:
            if not any(row["stage"] == name for row in stages):
                row = {"stage": name, "status": "NOT_RUN", "reason": "not reached after an earlier gate did not pass"}
                stage_path = RESULTS / "stages" / (name + ".json")
                evidence.write_json(stage_path, row, RUN_METADATA)
                row["report"] = evidence.reference(stage_path, ROOT, RUN_METADATA)
                stages.append(row)
        final_error = None
        current = None
        try:
            current = source_inventory()
            unchanged = current["digest"] == inventory["digest"]
            changed = sorted(path for path in inventory["files"].keys() | current["files"].keys()
                             if inventory["files"].get(path) != current["files"].get(path))
        except Exception as error:
            unchanged = False
            changed = None
            final_error = str(error)
        final_stage = {"stage": "11-delivery-report", "status": "PASS" if unchanged else "FAIL",
                       "sourceUnchangedDuringVerification": unchanged, "changedSourceFiles": changed}
        if final_error is not None:
            final_stage["error"] = "final source inventory could not be verified: " + final_error
        evidence.write_json(RESULTS / "stages/11-delivery-report.json", final_stage, RUN_METADATA)
        final_stage["report"] = evidence.reference(RESULTS / "stages/11-delivery-report.json", ROOT, RUN_METADATA)
        stages.append(final_stage)
        ready = not args.development and unchanged and all(row["status"] == "PASS" for row in stages)
        # Only a separately pinned external launcher can issue authoritative readiness.
        status = "NOT_READY"
        report = {"schemaVersion": "delivery-governance/verification/0.3", "deliveryStatus": status,
                  "checksPassed": ready,
                  **fixed, "finalSourceDigest": current["digest"] if current is not None else None, "stages": stages,
                  "limitations": ["Candidate self-check output is not a trusted acceptance receipt."] +
                    (["Development mode cannot establish independent baseline adoption."] if args.development else [])}
        evidence.write_json(RESULTS / "verification.json", report, RUN_METADATA)
        report_ref = evidence.reference(RESULTS / "verification.json", ROOT, RUN_METADATA)
        # Mutable navigation pointer only; original per-run evidence is never replaced.
        (ROOT / "verification/results/latest.json").write_text(json.dumps(report_ref, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"deliveryStatus": status, "sourceDigest": inventory["digest"], "sourceUnchanged": unchanged,
                          "checksPassed": ready, "report": report_ref}))
    return 0 if ready else 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except GateFailure as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
