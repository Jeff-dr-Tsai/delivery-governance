"""DG-R03 integration tests. ADOPTED records here are explicitly TEST-ONLY fixtures.

The fixture verifier emits synthetic stage results only to exercise the trusted
transport. It cannot confer readiness: its external configuration has testOnly=true.
"""
from __future__ import annotations

import argparse
import ast
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import evidence
import trusted_launcher as launcher

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_TIMEOUTS = {"mutationSeconds": 300, "verificationSeconds": 600}


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def make_fixture_bundle(container, candidate, hashes=None):
    """Test-only adoption, outside the isolated candidate, never a real bundle adoption."""
    trust = container / "trust"
    trust.mkdir()
    for name in ["trusted_launcher.py", "runner_entry.py"]:
        shutil.copyfile(ROOT / "scripts" / name, trust / name)
    python = Path(sys.executable).resolve()
    environment = python.parent.parent if (python.parent.parent / "pyvenv.cfg").is_file() else Path(sys.base_prefix).resolve()
    base = Path(sys.base_prefix).resolve()
    cache = trust / "empty-probe-cache"
    cache.mkdir()
    probe = subprocess.run([str(python), "-I", "-S", "-B", "-X", f"pycache_prefix={cache}", "-c",
        "import json,sys; print(json.dumps({'basePrefix':sys.base_prefix,'executable':sys.executable,'version':sys.version}))"],
        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
    lean = trust / "test-only-unused-lean"
    lean.mkdir()
    lake = lean / "lake-test-only"
    lake.write_text("TEST FIXTURE: never executed by these launcher transport tests.\n", encoding="utf-8")
    baseline = {"schemaVersion": "delivery-governance/spec-baseline/0.3", "status": "ADOPTED",
        "adoptedBy": "TEST_FIXTURE_ONLY_NO_REAL_APPROVAL", "testOnly": True,
        "files": hashes or launcher.inventory(candidate, source=True)}
    baseline_path = trust / "TEST_ONLY-baseline.json"
    launcher.write_json(baseline_path, baseline)
    runtime = {"roots": {label: {"path": str(path), "files": launcher.inventory(path, runtime_kind=label)}
        for label, path in [("pythonBase", base), ("pythonEnvironment", environment), ("leanToolchain", lean)]},
        "pythonExecutable": str(python), "lakeExecutable": str(lake),
        "sitePaths": sorted({str(path.resolve()) for path in environment.rglob("site-packages") if path.is_dir()}),
        "binding": json.loads(probe.stdout)}
    config = {"schemaVersion": "delivery-governance/trusted-runner/0.3", "status": "ADOPTED",
        "adoptedBy": "TEST_FIXTURE_ONLY_NO_REAL_APPROVAL", "testOnly": True,
        "launcherSha256": launcher.sha(trust / "trusted_launcher.py"),
        "runnerEntry": {"path": str(trust / "runner_entry.py"), "sha256": launcher.sha(trust / "runner_entry.py")},
        "baseline": {"path": str(baseline_path), "sha256": launcher.sha(baseline_path)},
        "runtime": runtime, "runDirectory": str(trust / "runs"),
        # Non-default values demonstrate that the launcher forwards adopted
        # settings instead of silently relying on verify.py's default 7200.
        "timeouts": copy.deepcopy(FIXTURE_TIMEOUTS)}
    config_path = trust / "TEST_ONLY-trust-config.json"
    launcher.write_json(config_path, config)
    return trust, config_path


def invoke(trust, config, candidate, check_only=False, inherited_overrides=None, expected_config_hash=None):
    args = [sys.executable, "-I", "-S", str(trust / "trusted_launcher.py"), "--candidate", str(candidate),
            "--trust-config", str(config), "--trust-config-sha256", expected_config_hash or launcher.sha(config)]
    if check_only:
        args.append("--check-only")
    environment = {**os.environ, **(inherited_overrides or {})}
    process = subprocess.run(args, env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=180)
    result = json.loads(process.stdout)
    return process, result


def reject_tampered_verifier(container, candidate, baseline_hashes, marker):
    ast.parse((candidate / "scripts/verify.py").read_text(encoding="utf-8"))
    trust, config = make_fixture_bundle(container, candidate, baseline_hashes)
    before = (launcher.sha(trust / "trusted_launcher.py"), launcher.sha(config))
    process, result = invoke(trust, config, candidate)
    check(process.returncode != 0 and result.get("errorCode") == "candidateDigestMismatch" and
          "scripts/verify.py" in result.get("error", ""), f"wrong external rejection gate: {result}")
    check(not marker.exists(), "tampered candidate verifier executed before trust validation")
    check(before == (launcher.sha(trust / "trusted_launcher.py"), launcher.sha(config)), "external entry/config changed during attack")
    return {"observedGate": "external-trusted-launcher", "errorCode": result["errorCode"],
            "launcherSha256": before[0], "trustConfigSha256": before[1], "maliciousMarkerExecuted": False,
            "adoption": "TEST_FIXTURE_ONLY_NO_REAL_APPROVAL"}


PROBE = '''import importlib.metadata, json, os, sys
print(json.dumps({"isolated":sys.flags.isolated,"noSite":sys.flags.no_site,
"noBytecode":sys.dont_write_bytecode,"pycachePrefix":sys.pycache_prefix,
"jsonschema":importlib.metadata.version("jsonschema"),
"leanPath":os.environ.get("LEAN_PATH"),"compiler":os.environ.get("CC")}))
'''

FIXTURE_VERIFIER = '''# TEST ONLY: synthetic stages test transport, not Lean acceptance.
import argparse, importlib.metadata, json, os, shutil, subprocess, sys
from pathlib import Path
import evidence
parser=argparse.ArgumentParser()
parser.add_argument("--run-id",required=True)
parser.add_argument("--lake")
parser.add_argument("--spec-baseline")
parser.add_argument("--mutation-timeout-seconds", required=True, type=int)
args=parser.parse_args()
root=Path.cwd()
context=json.loads(Path(os.environ["DELIVERY_PYTHON_CONTEXT"]).read_text())
child=root/".mutation-work/t/c"
(child/"scripts").mkdir(parents=True)
for name in ["child_probe.py","evidence.py"]:
 shutil.copyfile(root/"scripts"/name,child/"scripts"/name)
observed=subprocess.run(evidence.python_command("scripts/child_probe.py",root=child),
 cwd=child,capture_output=True,text=True,check=True)
metadata={"runId":args.run_id,"sourceArtifactDigest":context["sourceArtifactDigest"]}
report=root/"verification/results/runs"/args.run_id/"verification.json"
evidence.write_json(report,{"checksPassed":True,"fixtureOnly":True,
 "executionTimeouts":{"mutationSeconds":args.mutation_timeout_seconds,"defaultCommandSeconds":1200},
 "stages":[{"stage":str(i),"status":"PASS"} for i in range(1,12)],
 "entry":{"isolated":sys.flags.isolated,"noSite":sys.flags.no_site,"noBytecode":sys.dont_write_bytecode,
 "pycachePrefix":sys.pycache_prefix,"jsonschema":importlib.metadata.version("jsonschema")},
 "child":json.loads(observed.stdout)},metadata)
'''


def negative_controls(container, candidate, trust, config_path):
    """Reach each named guard with valid earlier pins; never mutate real runtimes."""
    original_config = launcher.read_json(config_path)
    original_baseline = launcher.read_json(original_config["baseline"]["path"])
    cases = []

    def save_config(name, config):
        path = trust / ("TEST_ONLY-" + name + ".json")
        launcher.write_json(path, config)
        return path

    def expected_rejection(name, expected, config, source=candidate, *, pinned_hash=None, before_runner=True):
        row = {"name": name, "expectedErrorCode": expected, "status": "NOT_RUN", "testOnly": True}
        before = {path.name for path in (trust / "runs").glob("*")}
        try:
            process, result = invoke(trust, config, source, expected_config_hash=pinned_hash)
            row["receipt"] = result
            check(process.returncode != 0 and result.get("status") == "REJECTED" and
                  result.get("deliveryStatus") == "NOT_READY" and result.get("errorCode") == expected,
                  f"{name}: wrong rejection gate: {result}")
            if before_runner:
                check("executionWorkspace" not in result and
                      {path.name for path in (trust / "runs").glob("*")} == before,
                      f"{name}: invalid trust input reached snapshot/runner creation")
            else:
                check("executionWorkspace" in result, f"{name}: did not reach the intended post-execution guard")
            row.update(status="PASS", rejectedBeforeRunner=before_runner)
        except Exception as error:
            row.update(status="FAIL", error=str(error))
        cases.append(row)
        return row

    # Recompute only the test fixture's baseline/config pins so a bad adopter is
    # rejected by baselineNotAdopted, rather than an unrelated digest guard.
    invalid_adopters = [
        ("missing", None), ("null", None), ("boolean", True), ("number", 1),
        ("list", ["TEST_ONLY"]), ("object", {"name": "TEST_ONLY"}),
        ("empty", ""), ("whitespace", " \t\r\n"), ("unicode-whitespace", "\u3000\u2003"),
    ]
    for suffix, value in invalid_adopters:
        name = "baseline-adopter-" + suffix
        baseline = copy.deepcopy(original_baseline)
        if suffix == "missing":
            baseline.pop("adoptedBy")
        else:
            baseline["adoptedBy"] = value
        path = trust / ("TEST_ONLY-" + name + "-baseline.json")
        launcher.write_json(path, baseline)
        config = copy.deepcopy(original_config)
        config["baseline"] = {"path": str(path), "sha256": launcher.sha(path)}
        expected_rejection(name, "baselineNotAdopted", save_config(name, config))

    for suffix, value in [("whitespace", " \t"), ("boolean", True)]:
        config = copy.deepcopy(original_config)
        config["adoptedBy"] = value
        name = "config-adopter-" + suffix
        expected_rejection(name, "trustNotAdopted", save_config(name, config))

    changed_config = copy.deepcopy(original_config)
    changed_config["testCase"] = "unapproved bytes after digest was pinned"
    expected_rejection("config-digest-changed", "trustConfigDigestMismatch",
        save_config("config-digest-changed", changed_config), pinned_hash=launcher.sha(config_path))

    invalid_timeouts = [
        ("missing", None), ("boolean", {"mutationSeconds": True, "verificationSeconds": 10800}),
        ("nonpositive", {"mutationSeconds": 0, "verificationSeconds": 10800}),
        ("fraction", {"mutationSeconds": 7200, "verificationSeconds": 10800.5}),
        ("ordering", {"mutationSeconds": 7200, "verificationSeconds": 7200}),
        ("out-of-range", {"mutationSeconds": 7200, "verificationSeconds": 86401}),
    ]
    for suffix, value in invalid_timeouts:
        name = "timeouts-" + suffix
        config = copy.deepcopy(original_config)
        if value is None:
            config.pop("timeouts")
        else:
            config["timeouts"] = value
        expected_rejection(name, "invalidTimeouts", save_config(name, config))

    # This is a dummy Lean file created by make_fixture_bundle, not a host toolchain.
    dummy_lake = Path(original_config["runtime"]["lakeExecutable"])
    original_bytes = dummy_lake.read_bytes()
    try:
        dummy_lake.write_bytes(original_bytes + b"TEST_ONLY_TAMPER\n")
        expected_rejection("runtime-artifact-changed", "runtimeDigestMismatch", config_path)
    finally:
        dummy_lake.write_bytes(original_bytes)

    def report_case(name, expected, verifier_text, timeouts=None):
        # Separate source and independently pinned TEST-ONLY records deliberately
        # let execution reach the report guard. They are not real adoptions.
        source = container / "n" / str(len(cases))
        (source / "scripts").mkdir(parents=True)
        for original in (candidate / "scripts").glob("*.py"):
            shutil.copyfile(original, source / "scripts" / original.name)
        (source / "scripts/verify.py").write_text(verifier_text, encoding="utf-8")
        ast.parse(verifier_text)
        baseline = copy.deepcopy(original_baseline)
        baseline["files"] = launcher.inventory(source, source=True)
        baseline_path = trust / ("TEST_ONLY-" + name + "-baseline.json")
        launcher.write_json(baseline_path, baseline)
        config = copy.deepcopy(original_config)
        config["baseline"] = {"path": str(baseline_path), "sha256": launcher.sha(baseline_path)}
        if timeouts is not None:
            config["timeouts"] = timeouts
        return expected_rejection(name, expected, save_config(name, config), source, before_runner=False)

    report_case("report-run-id-mismatch", "reportBindingMismatch",
        FIXTURE_VERIFIER.replace('"runId":args.run_id', '"runId":"WRONG_TEST_RUN"'))
    report_case("report-source-digest-mismatch", "reportBindingMismatch",
        FIXTURE_VERIFIER.replace('"sourceArtifactDigest":context["sourceArtifactDigest"]',
                                 '"sourceArtifactDigest":"' + "0" * 64 + '"'))
    report_case("report-timeout-binding-mismatch", "timeoutBindingMismatch",
        FIXTURE_VERIFIER.replace('"mutationSeconds":args.mutation_timeout_seconds', '"mutationSeconds":1'))
    timeout = report_case("configured-runner-timeout", "runnerTimeout",
        'import time\nprint("TEST_ONLY_TIMEOUT_FIXTURE_STARTED", flush=True)\ntime.sleep(7)\n',
        {"mutationSeconds": 1, "verificationSeconds": 5})
    if timeout["status"] == "PASS":
        try:
            directory = Path(timeout["receipt"]["receiptPath"]).parent
            check("TEST_ONLY_TIMEOUT_FIXTURE_STARTED" in (directory / "runner.stdout.log").read_text(encoding="utf-8"),
                  "timeout fixture never reached its intended sleep")
            check("TIMEOUT after 5s" in (directory / "runner.stderr.log").read_text(encoding="utf-8"),
                  "timeout log did not preserve the configured deadline")
            check(timeout["receipt"]["executionTimeouts"] == {"mutationSeconds": 1, "verificationSeconds": 5},
                  "timeout receipt did not preserve the pinned budgets")
        except Exception as error:
            timeout.update(status="FAIL", error=str(error))
    return cases


def integration(container):
    candidate = container / "candidate"
    (candidate / "scripts").mkdir(parents=True)
    (candidate / "scripts/verify.py").write_text(FIXTURE_VERIFIER, encoding="utf-8")
    (candidate / "scripts/child_probe.py").write_text(PROBE, encoding="utf-8")
    shutil.copyfile(ROOT / "scripts/evidence.py", candidate / "scripts/evidence.py")
    for directory in [".lake", ".venv", "scripts/__pycache__"]:
        (candidate / directory).mkdir(parents=True)
        (candidate / directory / "POISON").write_text("must not enter snapshot", encoding="utf-8")
    original = launcher.inventory(candidate, source=True)
    trust, config = make_fixture_bundle(container, candidate, original)
    process, result = invoke(trust, config, candidate, inherited_overrides={"LEAN_PATH":"UNTRUSTED_TEST_PATH","CC":"UNTRUSTED_TEST_COMPILER"})
    check(process.returncode == 0 and result.get("status") == "PASS" and result.get("deliveryStatus") == "NOT_READY",
          f"test-only snapshot execution failed: {result}; stderr={process.stderr}")
    workspace = Path(result["executionWorkspace"])
    check(workspace != candidate and not workspace.is_relative_to(candidate), "execution reused candidate")
    check(not any((workspace / path).exists() for path in [".lake", ".venv", "scripts/__pycache__"]), "candidate cache entered trusted snapshot")
    report = launcher.read_json(result["verificationReport"]["path"])
    for point in [report["entry"], report["child"]]:
        check(point["isolated"] == 1 and point["noSite"] == 1 and point["noBytecode"] is True,
              "Python child lost isolation/site/bytecode controls")
        check(point["jsonschema"] == "4.25.1", "verified dependency site paths were not available")
    check(report["entry"]["pycachePrefix"] == report["child"]["pycachePrefix"], "child did not retain fresh cache isolation")
    check(report["child"]["leanPath"] is None and report["child"]["compiler"] is None, "untrusted Lean/compiler override reached a child")
    check(result["executionTimeouts"] == FIXTURE_TIMEOUTS and
          report["executionTimeouts"]["mutationSeconds"] == FIXTURE_TIMEOUTS["mutationSeconds"],
          "non-default pinned timeout did not reach runner/report")
    controls = negative_controls(container, candidate, trust, config)
    # A sibling package must not shadow a previously pinned helper .py file.
    child = workspace / ".mutation-work/t/c"
    helper_marker = container / "MALICIOUS_HELPER_EXECUTED"
    (child / "scripts/evidence").mkdir()
    (child / "scripts/evidence/__init__.py").write_text(
        f"from pathlib import Path\nPath({str(helper_marker)!r}).write_text('unverified helper')\n", encoding="utf-8")
    context_path = workspace.parent / "execution-context.json"
    context = launcher.read_json(context_path)
    helper_test = subprocess.run([sys.executable, "-I", "-S", "-B", "-X", "pycache_prefix=" + context["pycachePrefix"],
        str(trust / "runner_entry.py"), "--context", str(context_path), "--context-sha256", launcher.sha(context_path),
        "--script", str(child / "scripts/child_probe.py")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
    check(helper_test.returncode != 0 and "unverified Python package directory" in helper_test.stderr and not helper_marker.exists(),
          "a sibling Python package was not rejected before import")
    marker = container / "MALICIOUS_VERIFIER_EXECUTED"
    attack = f"from pathlib import Path\nPath({str(marker)!r}).write_text('bypassed baseline')\nprint('forged PASS')\n"
    ast.parse(attack)
    (candidate / "scripts/verify.py").write_text(attack, encoding="utf-8")
    pinned = (launcher.sha(trust / "trusted_launcher.py"), launcher.sha(config))
    rejected, rejection = invoke(trust, config, candidate)
    check(rejected.returncode != 0 and rejection.get("errorCode") == "candidateDigestMismatch", "tampered verifier did not fail the hash gate")
    check(not marker.exists(), "malicious candidate verifier ran")
    check(pinned == (launcher.sha(trust / "trusted_launcher.py"), launcher.sha(config)), "external trust inputs changed")
    return {"status": "PASS" if all(row["status"] == "PASS" for row in controls) else "FAIL",
            "testOnly": True, "positiveReceipt": result, "negativeControls": controls,
            "isolatedPythonEvidence": report,
            "tamperedVerifier": rejection, "maliciousMarkerExecuted": False,
            "helperPackageRejected": True, "helperRejectionStderr": helper_test.stderr,
            "snapshotAndIsolatedChild": "PASS", "realLeanAcceptance": "NOT_RUN"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id")
    parser.add_argument("--source-digest")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    metadata = evidence.context(ROOT, args.run_id, args.source_digest)
    path = args.report or ROOT / "verification/results/runs" / metadata["runId"] / "trusted-launcher-tests.json"
    # The default temporary directory path can itself be very long. Use a short workspace
    # child, or the external launcher's designated sibling control directory.
    context_path = os.environ.get("DELIVERY_PYTHON_CONTEXT")
    fixture_root = Path(launcher.read_json(context_path)["testFixtureRoot"]) if context_path else ROOT.parent / ".work/lt"
    container = fixture_root / metadata["runId"][:12]
    container.mkdir(parents=True, exist_ok=False)
    try:
        result = integration(container)
    except Exception as error:
        result = {"status": "FAIL", "testOnly": True, "error": str(error)}
    retained = []
    # Preserve raw execution evidence alongside the run report even if the short
    # control workspace is later removed. Original bytes are copied unchanged.
    for run_directory in sorted((container / "trust/runs").glob("*")):
        if not run_directory.is_dir():
            continue
        raw_paths = [run_directory / name for name in ["receipt.json", "runner.stdout.log", "runner.stderr.log"]]
        raw_paths.extend((run_directory / "source/verification/results/runs").glob("*/verification.json"))
        for raw in raw_paths:
            if raw.is_file():
                target = path.parent / "trusted-launcher-evidence" / (run_directory.name + "-" + raw.name)
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(raw.read_bytes())
                retained.append({"originalPath": str(raw), "retainedArtifact": evidence.reference(target, ROOT, metadata),
                                 "fixtureRunId": run_directory.name})
    result["retainedRawArtifacts"] = retained
    evidence.write_json(path, result, metadata)
    print(json.dumps({"status": result["status"], "report": evidence.reference(path, ROOT, metadata)}))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
