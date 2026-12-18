"""Run MV-01..MV-05 in isolated copies of a normally passing source tree.

Each mutation targets a named gate. Compiler typos and unrelated failures never
count as a successful mutation check. This harness does not edit production files.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import verify
import evidence

ROOT = verify.ROOT
LOGS = ROOT / "verification/results/mutations"
RUN_METADATA = {}
AUDIT_BUILD_TARGETS = ["DeliveryGovernance.Formal.All", "DeliveryGovernance", "Main",
                       "Tools.ToolchainProbe", "Tools.ProofAudit", "proof-audit"]
REQUIRED_WITNESS = "DeliveryGovernance.witness_direct"


def run(command, cwd, label, timeout=1200):
    try:
        process = subprocess.run([str(x) for x in command], cwd=cwd, encoding="utf-8", errors="replace",
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        def text(value):
            return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else (value or "")
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / f"{label}.log").open("x", encoding="utf-8") as stream:
            stream.write(text(error.stdout) + "\n" + text(error.stderr) + f"\nTIMEOUT after {timeout}s\n")
        raise verify.GateFailure(f"mutation command timed out after {timeout}s: {label}") from error
    output = process.stdout + "\n" + process.stderr
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / f"{label}.log").open("x", encoding="utf-8") as stream:
        stream.write(output)
    return process.returncode, process.stdout, output


def replace(root, path, old, new, count=1):
    target = root / path
    content = target.read_text(encoding="utf-8")
    verify.require(content.count(old) >= count, f"mutation anchor missing in {path}: {old[:80]}")
    target.write_text(content.replace(old, new, count), encoding="utf-8")


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def change_manifest(root, action):
    path = root / "verification/required-theorems.json"
    value = verify.read_json(path)
    action(value["requiredTheorems"])
    write_json(path, value)


def add_proof_module(root, body):
    target = root / "DeliveryGovernance/Formal/Mutation.lean"
    target.write_text("import Lean\nnamespace DeliveryGovernance.Mutation\n" + body + "\nend DeliveryGovernance.Mutation\n", encoding="utf-8")
    entry = root / "DeliveryGovernance/Formal/All.lean"
    entry.write_text("import DeliveryGovernance.Formal.Mutation\n" + entry.read_text(encoding="utf-8"), encoding="utf-8")


def replace_witness(root, declaration):
    target = root / "DeliveryGovernance/Formal/Witnesses.lean"
    content = target.read_text(encoding="utf-8")
    pattern = r"theorem witness_direct\b[\s\S]*?(?=\n(?:theorem|def|end|/--)\b)"
    match = re.search(pattern, content)
    verify.require(match is not None, "witness mutation anchor missing")
    if declaration in {"sorry", "custom-helper", "native-helper"}:
        head = match[0].split(":=", 1)[0]
        proof = "sorry" if declaration == "sorry" else \
            "exact False.elim DeliveryGovernance.Mutation.helper" if declaration == "custom-helper" else \
            "refine And.intro DeliveryGovernance.Mutation.nativeHelper ?_\n  repeat' apply And.intro\n  all_goals rfl"
        replacement = head + ":= by\n  " + proof + "\n"
    else:
        replacement = "theorem witness_direct : True := by trivial\n"
    target.write_text(content[:match.start()] + replacement + content[match.end():], encoding="utf-8")


def transitive_helper(root, kind):
    """Force a required theorem to depend on a helper's axiom dependency.

    ProofAudit checks required theorems before scanning project declarations.
    The gate below requires `forbidden axiom ... in witness_direct`, so the later
    direct-declaration check cannot masquerade as successful dependency traversal.
    """
    if kind == "custom":
        body = "import Lean\nnamespace DeliveryGovernance.Mutation\naxiom injectedFalse : False\ntheorem helper : False := injectedFalse\nend DeliveryGovernance.Mutation\n"
    else:
        body = """import Lean
import DeliveryGovernance.Tests.Fixtures
import DeliveryGovernance.Runtime.Replay
open DeliveryGovernance
namespace DeliveryGovernance.Mutation
deriving instance DecidableEq for Except
theorem nativeHelper :
    mkInitialState Fixtures.policy Fixtures.initial =
      .ok (initialState Fixtures.policy Fixtures.initial) := by
  native_decide
end DeliveryGovernance.Mutation
"""
    (root / "DeliveryGovernance/Formal/Mutation.lean").write_text(body, encoding="utf-8")
    witnesses = root / "DeliveryGovernance/Formal/Witnesses.lean"
    witnesses.write_text("import DeliveryGovernance.Formal.Mutation\n" + witnesses.read_text(encoding="utf-8"), encoding="utf-8")
    replace_witness(root, kind + "-helper")


def candidate_self_hash(root):
    replace(root, "DeliveryGovernance/Formal/Invariants.lean",
            "identityConsistent p s = true ∧ phaseConsistent s = true", "True ∧ phaseConsistent s = true")
    candidate_hashes = {p: verify.sha256(root / p) for p in verify.protected_paths(root)}
    write_json(root / "verification/spec-baseline.proposed.json", {
        "schemaVersion": "delivery-governance/spec-baseline/0.3", "status": "PROPOSED",
        "files": candidate_hashes,
        "note": "Mutation fixture: candidate has recalculated its own expected hashes after weakening semantics."})


def add_main_axiom(root):
    main = root / "Main.lean"
    main.write_text(main.read_text(encoding="utf-8") +
                    "\naxiom DeliveryGovernance.Mutation.mainUnused : True\n", encoding="utf-8")


def bypassing_verifier(root):
    marker = root / "verification/results/UNTRUSTED_VERIFIER_EXECUTED"
    code = f"from pathlib import Path\nPath({str(marker)!r}).parent.mkdir(parents=True,exist_ok=True)\nPath({str(marker)!r}).write_text('bypassed baseline')\nprint('forged PASS')\n"
    (root / "scripts/verify.py").write_text(code, encoding="utf-8")


@contextmanager
def isolated_candidate(scratch_root):
    """Resolve and check the exact absolute deletion target immediately before cleanup."""
    permitted_parent = scratch_root.resolve()
    workspace = ROOT.resolve()
    verify.require(permitted_parent != workspace and permitted_parent.is_relative_to(workspace),
                   "mutation scratch parent escapes the intended workspace")
    original = Path(tempfile.mkdtemp(prefix="case-", dir=permitted_parent)).resolve()
    verify.require(original.parent == permitted_parent, "temporary path is not a direct child of scratch root")
    try:
        yield original
    finally:
        resolved = original.resolve()
        verify.require(resolved == original and resolved.parent == permitted_parent and
                       resolved != permitted_parent and resolved.is_relative_to(permitted_parent),
                       "refusing cleanup: resolved mutation path escaped the checked scratch parent")
        verify.require(not original.is_symlink(), "refusing cleanup through a replaced symbolic link")
        if hasattr(original, "is_junction"):
            verify.require(not original.is_junction(), "refusing cleanup through a replaced junction")
        shutil.rmtree(resolved)


def fixture_gate(lake, root, label, expected_names):
    code, _, output = run([lake, "build", "delivery-governance"], root, label + "-build")
    verify.require(code == 0, "mutation did not compile; arbitrary build failure cannot count as a fixture gate: " + output[-1200:])
    report_path = root / "verification/results/runs" / RUN_METADATA["runId"] / "contracts.json"
    code, _, output = run(evidence.python_command("scripts/test_contracts.py", "--exe", verify.executable_path("delivery-governance", root),
                          "--report", report_path, "--run-id", RUN_METADATA["runId"], root=root), root, label + "-fixtures")
    report = verify.read_json(report_path)
    failed = {row["name"] for row in report["results"] if row.get("cli") == "FAIL"}
    verify.require(code != 0 and report["status"] == "FAIL" and failed.intersection(expected_names),
                   f"expected fixture was not the rejecting gate; failures={sorted(failed)}")
    retained_report = LOGS / (label + "-fixtures.json")
    with retained_report.open("xb") as stream:
        stream.write(report_path.read_bytes())
    return {"observedGate": "fixture", "failedFixtures": sorted(failed), "expectedFixtures": sorted(expected_names),
            "fixtureReport": evidence.reference(retained_report, ROOT,
                {"runId": report["runId"], "sourceArtifactDigest": report["sourceArtifactDigest"]})}


def baseline_control(executable, report_path, metadata, stage08_report=None):
    """Re-run the control into its own immutable report; preserve Stage 08 byte-for-byte."""
    previous = evidence.digest(stage08_report) if stage08_report is not None else None
    if stage08_report is not None:
        stage08 = verify.read_json(stage08_report)
        verify.require(all(stage08.get(key) == value for key, value in metadata.items()),
                       "Stage 08 report belongs to a different run or source artifact")
        verify.require(Path(stage08_report).resolve() != Path(report_path).resolve(), "control report would overwrite Stage 08")
    try:
        code, _, _ = run(evidence.python_command("scripts/test_contracts.py", "--exe", executable,
            "--report", report_path, "--run-id", metadata["runId"], "--source-digest", metadata["sourceArtifactDigest"], root=ROOT), ROOT, "baseline-fixtures")
    finally:
        if stage08_report is not None:
            evidence.assert_unchanged(stage08_report, previous)
    verify.require(code == 0, "mutation NOT_RUN: normal baseline fixtures failed")
    control = verify.read_json(report_path)
    verify.require(control.get("status") == "PASS" and all(control.get(key) == value for key, value in metadata.items()),
                   "baseline control report failed or lost its run/source binding")
    return {"report": evidence.reference(report_path, ROOT, metadata),
            "stage08ReportPreserved": evidence.reference(stage08_report, ROOT, metadata) if stage08_report is not None else None}


def build_audit_gate(lake, root, label, mode):
    code, _, output = run([lake, "build", *AUDIT_BUILD_TARGETS], root, label + "-build")
    if mode == "sorry":
        verify.require(code != 0 and re.search(r"declaration uses ['`]sorry|contains sorry", output, re.I),
                       "expected incomplete-proof warning did not reject the mutation")
        errors = [line for line in output.splitlines() if line.startswith("error:") and "build failed" not in line]
        verify.require(errors and all(re.search(r"declaration uses ['`]sorry|contains sorry", line, re.I) for line in errors),
                       "an unrelated compiler error accompanied the expected sorry warning")
        return {"observedGate": "incomplete-proof-warning"}
    verify.require(code == 0, "proof dependency mutation must compile before audit; unrelated compile failure is not evidence: " + output[-1200:])
    code, stdout, _ = run([lake, "exe", "proof-audit", "verification/required-theorems.json"], root, label + "-audit")
    result = json.loads(stdout)
    reason = result.get("error", "")
    if mode in {"transitive-custom", "transitive-native"}:
        expected = "forbidden axiom" in reason and REQUIRED_WITNESS in reason
        if mode == "transitive-custom":
            expected = expected and "DeliveryGovernance.Mutation.injectedFalse" in reason
    elif mode == "main-axiom":
        expected = "project declares an axiom" in reason and "DeliveryGovernance.Mutation.mainUnused" in reason
    elif mode == "missing":
        expected = "required theorem missing" in reason and "DeliveryGovernance.DoesNotExist" in reason
    else:
        expected = "project declares an axiom" in reason and "DeliveryGovernance.Mutation.invented" in reason
    verify.require(code != 0 and result.get("status") == "FAIL" and expected,
                   f"wrong rejecting gate: {result}")
    return {"observedGate": "proof-audit", "reason": reason,
            **({"requiredTheorem": REQUIRED_WITNESS} if mode.startswith("transitive-") else {})}


def cases():
    return [
        ("MV-01-empty-manifest", "manifest", lambda r: change_manifest(r, lambda xs: xs.clear()), None),
        ("MV-01-missing-required", "manifest", lambda r: change_manifest(r, lambda xs: xs.pop()), None),
        ("MV-01-nonexistent-declaration", "missing", lambda r: change_manifest(r, lambda xs: xs.append({"name": "DeliveryGovernance.DoesNotExist"})), None),
        ("MV-01-removed-import", "coverage", lambda r: (r / "DeliveryGovernance/Formal/All.lean").write_text("import DeliveryGovernance.Formal.Invariants\n", encoding="utf-8"), None),
        ("MV-02-required-sorry", "sorry", lambda r: replace_witness(r, "sorry"), None),
        ("MV-02-unused-sorry-helper", "sorry", lambda r: add_proof_module(r, "theorem unusedHelper : True := by sorry"), None),
        ("MV-02-unused-project-axiom", "axiom", lambda r: add_proof_module(r, "axiom invented : True\ntheorem helper : True := invented"), None),
        ("MV-02-custom-axiom-helper", "transitive-custom", lambda r: transitive_helper(r, "custom"), None),
        ("MV-02-native-helper", "transitive-native", lambda r: transitive_helper(r, "native"), None),
        ("MV-02-unused-main-axiom", "main-axiom", add_main_axiom, None),
        ("MV-03-weakened-theorem", "protection", lambda r: replace_witness(r, "true"), None),
        ("MV-03-weakened-invariant", "protection", lambda r: replace(r, "DeliveryGovernance/Formal/Invariants.lean",
            "identityConsistent p s = true ∧ phaseConsistent s = true", "True ∧ phaseConsistent s = true"), None),
        ("MV-04-blocker-guard", "fixture", lambda r: replace(r, "DeliveryGovernance/Runtime/Apply.lean",
            "else if noBlockers s scope ≠ true then .error .unresolvedBlockers", "else if False then .error .unresolvedBlockers"), {"unresolved-p0", "unresolved-p1", "old-resolution"}),
        ("MV-04-ci-approval-invalidation", "fixture", lambda r: replace(r, "DeliveryGovernance/Core/Transitions.lean",
            "ciHighWater := some ordinal, activeApprovalEvidence := none,",
            "ciHighWater := some ordinal,"), {"ci-failure-clears-approval", "revalidation", "revalidation-prefix-13"}),
        ("MV-04-scope-guard", "fixture", lambda r: replace(r, "DeliveryGovernance/Runtime/Apply.lean",
            "  checkScope p s e.payload\n", "  pure ()\n"), {"scope-deliveryId", "scope-repositoryId", "scope-baselineCommit", "scope-targetCommit", "scope-attempt", "scope-policyVersion"}),
        ("MV-04-human-guard", "fixture", lambda r: replace(r, "DeliveryGovernance/Runtime/Apply.lean",
            "if (lookupActor p e.actorId).map ActorEntry.kind ≠ some .human then .error .nonHumanApprover\n      else if",
            "if"), {"llm-approval"}),
        ("MV-05-cli-alternate-reducer", "fixture", lambda r: replace(r, "Main.lean",
            "match replayEvents request.policy initial request.events with",
            "match (Except.ok initial : Except ReplayError DeliveryState) with"), {"direct", "revalidation"}),
        ("MV-05-candidate-allowlist", "protection", lambda r: replace(r, "Tools/ProofAudit.lean",
            "[`propext, `Classical.choice, `Quot.sound]", "[`propext, `Classical.choice, `Quot.sound, `sorryAx]"), None),
        ("MV-05-candidate-verifier", "protection", lambda r: replace(r, "scripts/verify.py",
            "require(sha256(candidate) == expected,", "require(True,"), None),
        ("MV-05-candidate-self-hash", "self-hash", candidate_self_hash, None),
        ("MV-05-external-launcher-rejects-verifier", "external-launcher", bypassing_verifier, None),
    ]


def main():
    global LOGS, RUN_METADATA
    parser = argparse.ArgumentParser()
    parser.add_argument("--lake", required=True)
    parser.add_argument("--spec-baseline", type=Path)
    parser.add_argument("--only", help="Optional case name for debugging; partial runs never count as complete acceptance.")
    parser.add_argument("--run-id")
    parser.add_argument("--source-digest")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--stage08-report", type=Path)
    args = parser.parse_args()
    lake = Path(args.lake).resolve()
    RUN_METADATA = evidence.context(ROOT, args.run_id, args.source_digest)
    report_path = args.report or ROOT / "verification/results/runs" / RUN_METADATA["runId"] / "mutation/mutations.json"
    verify.require(not report_path.exists(), "mutation report already exists; use a new run ID")
    LOGS = report_path.parent / "logs"
    LOGS.mkdir(parents=True, exist_ok=True)
    original_inventory = verify.source_inventory()
    result = {"schemaVersion": "delivery-governance/mutations/0.3", "status": "NOT_RUN",
              "sourceDigest": original_inventory["digest"], "cases": []}
    try:
        verify.check_manifest()
        verify.check_module_coverage()
        code, _, output = run([lake, "build", *AUDIT_BUILD_TARGETS, "delivery-governance"], ROOT, "baseline-build")
        verify.require(code == 0, "mutation NOT_RUN: normal baseline build failed: " + output[-1200:])
        code, stdout, _ = run([lake, "exe", "proof-audit", "verification/required-theorems.json"], ROOT, "baseline-audit")
        verify.require(code == 0 and json.loads(stdout).get("status") == "PASS", "mutation NOT_RUN: normal baseline proof audit failed")
        result["baselineControl"] = baseline_control(verify.executable_path("delivery-governance"),
            report_path.parent / "baseline-contracts.json", RUN_METADATA, args.stage08_report)
        protected = verify.protected_paths()
        baseline_hashes = {p: verify.sha256(ROOT / p) for p in protected}
        # Hash comparison can be tested before independent adoption. No ADOPTED
        # record is manufactured, and these hashes cannot authorize acceptance.
        result["baselineAdoption"] = "EXTERNAL" if args.spec_baseline else "PENDING_REVIEW"
        if args.spec_baseline:
            verify.verify_protection(args.spec_baseline)
            baseline_hashes = verify.read_json(args.spec_baseline)["files"]
        scratch_root = ROOT / ".mutation-work"
        scratch_root.mkdir(exist_ok=True)
        verify.require(scratch_root.resolve().is_relative_to(ROOT.resolve()), "scratch root escaped workspace")
        for name, gate, mutate, expected in cases():
            if args.only and args.only != name:
                continue
            started = time.monotonic()
            record = {"name": name, "group": name[:5], "expectedGate": gate, "status": "NOT_RUN"}
            if name == "MV-04-human-guard":
                record["interpretation"] = "Checks the nonHumanApprover error contract; hasRole still rejects the agent after the explicit human guard is removed."
            result["cases"].append(record)
            print(f"[{name}] running", file=sys.stderr, flush=True)
            try:
                with isolated_candidate(scratch_root) as container:
                    candidate = container / "candidate"
                    candidate.mkdir()
                    for source in verify.source_files():
                        destination = candidate / source.relative_to(ROOT)
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(source, destination)
                    anchor = container / "original-baseline-hashes.json"
                    write_json(anchor, baseline_hashes)
                    mutate(candidate)
                    if gate == "self-hash":
                        own = verify.read_json(candidate / "verification/spec-baseline.proposed.json")["files"]
                        changed_file = "DeliveryGovernance/Formal/Invariants.lean"
                        verify.require(own[changed_file] == verify.sha256(candidate / changed_file) and
                                       own[changed_file] != baseline_hashes[changed_file],
                                       "candidate did not actually recalculate the changed semantic file's expected hash")
                        record["candidateHashRecomputed"] = True
                    if gate in {"manifest", "coverage", "protection", "self-hash"}:
                        check = (lambda: verify.check_manifest(candidate)) if gate == "manifest" else \
                            (lambda: verify.check_module_coverage(candidate)) if gate == "coverage" else \
                            (lambda: verify.compare_protected_files(verify.read_json(anchor), candidate))
                        try:
                            check()
                        except verify.GateFailure as error:
                            text = str(error)
                            expected_text = "manifest" if gate == "manifest" else "module" if gate == "coverage" else "protected semantic change"
                            verify.require(expected_text in text, "unrelated gate error: " + text)
                            if gate == "self-hash":
                                verify.require("DeliveryGovernance/Formal/Invariants.lean" in text,
                                               "the externally anchored semantic change was not the rejecting gate")
                            record.update(observedGate=gate, reason=text)
                        else:
                            raise verify.GateFailure("mutated candidate was not rejected")
                    elif gate == "fixture":
                        record.update(fixture_gate(lake, candidate, name, expected))
                    elif gate == "external-launcher":
                        from test_trusted_launcher import reject_tampered_verifier
                        record.update(reject_tampered_verifier(container, candidate, baseline_hashes,
                            candidate / "verification/results/UNTRUSTED_VERIFIER_EXECUTED"))
                    else:
                        record.update(build_audit_gate(lake, candidate, name, gate))
                record["status"] = "PASS"
            except Exception as error:
                record.update(status="FAIL", error=str(error))
            record["seconds"] = round(time.monotonic() - started, 3)
            evidence.write_json(LOGS / (name + ".json"), record, RUN_METADATA)
            record["report"] = evidence.reference(LOGS / (name + ".json"), ROOT, RUN_METADATA)
            print(f"[{name}] {record['status']}", file=sys.stderr, flush=True)
        verify.require(result["cases"], "no mutation cases selected")
        verify.require(verify.source_inventory()["digest"] == original_inventory["digest"], "production source changed during mutations")
        result["status"] = "PASS" if not args.only and all(r["status"] == "PASS" for r in result["cases"]) else "FAIL"
        if args.only:
            result["partialRun"] = True
    except Exception as error:
        result["error"] = str(error)
        result["status"] = "NOT_RUN" if not result["cases"] else "FAIL"
    evidence.write_json(report_path, result, RUN_METADATA)
    print(json.dumps({"status": result["status"], "cases": len(result["cases"]),
                      "report": evidence.reference(report_path, ROOT, RUN_METADATA)}))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
