"""Run the public development checks. No policy adoption, mutations or merge."""
import argparse
import json
import os
import shutil
import sys

import evidence
import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", default=os.environ.get("DELIVERY_LAKE") or shutil.which("lake"))
    args = parser.parse_args()
    if not args.lake:
        parser.error("Install the toolchain pinned in lean-toolchain or supply --lake.")
    lake = args.lake
    root = verify.ROOT
    before = verify.source_inventory(root)
    metadata = {"runId": evidence.run_id(), "sourceArtifactDigest": before["digest"]}
    output = root / "verification/results/runs" / metadata["runId"]
    output.mkdir(parents=True, exist_ok=False)
    verify.RUN_METADATA = metadata
    verify.RESULTS = output
    print(f"Development check logs: {output}", flush=True)
    report = {"status": "FAIL", "executionAuthority": "CANDIDATE_SELF_CHECK", "steps": {}}

    def run(label, command):
        print(f"Running {label}", flush=True)
        result = verify.run(command, label)
        report["steps"][label] = result["log"]
        return result["stdout"]

    try:
        report["dependencies"] = verify.dependencies()
        version = (root / "lean-toolchain").read_text(encoding="utf-8").strip().split(":v")[-1]
        observed = run("lean-version", [lake, "env", "lean", "--version"])
        verify.require(f"version {version}," in observed, "Lean version differs from lean-toolchain")
        run("build", [lake, "build", "DeliveryGovernance", "delivery-governance", "core-tests",
                      "toolchain-probe", "proof-audit", "DeliveryGovernance.Formal.All"])
        report["proofAudit"] = verify.proof_audit(lake)
        for target in ("toolchain-probe", "core-tests"):
            run(target, [lake, "exe", target])

        exe = verify.executable_path("delivery-governance")
        run("contracts", [sys.executable, "-B", "scripts/test_contracts.py", "--exe", exe,
                          "--run-id", metadata["runId"], "--source-digest", before["digest"],
                          "--report", output / "contracts.json"])
        report["regression"] = verify.regression_coverage()
        os.environ["DG_TEST_ENGINE"] = str(exe)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        run("skill", [sys.executable, "-B", "-m", "unittest", "discover",
                      "-s", "skills/custom-delivery-governance/tests", "-v"])
        verify.require(verify.source_inventory(root) == before, "Source files changed while checks ran")
        report["status"] = "PASS"
    except (verify.GateFailure, OSError, ValueError) as error:
        report["error"] = str(error)
        print(error, file=sys.stderr)
    finally:
        evidence.write_json(output / "development-checks.json", report, metadata)
    print(json.dumps({"status": report["status"], "report": str(output / "development-checks.json")}))
    return int(report["status"] != "PASS")


if __name__ == "__main__":
    raise SystemExit(main())
