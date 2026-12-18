"""DG-R02 regression: real Stage 08 contracts followed by mutation baseline control."""
import argparse
import json
from pathlib import Path
import subprocess

import evidence
import mutation_verify
import verify

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--source-digest")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    metadata = evidence.context(ROOT, args.run_id, args.source_digest)
    output = args.report or ROOT / "verification/results/runs" / metadata["runId"] / "report-retention.json"
    stage08 = output.parent / "retention/stage08-contracts.json"
    baseline = output.parent / "retention/mutation/baseline-contracts.json"
    mutation_verify.LOGS = output.parent / "retention/mutation/logs"
    try:
        command = evidence.python_command("scripts/test_contracts.py", "--exe", args.exe.resolve(),
            "--report", stage08, "--run-id", metadata["runId"], "--source-digest", metadata["sourceArtifactDigest"], root=ROOT)
        execution = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=180)
        verify.require(execution.returncode == 0, "Stage 08 test execution failed: " + execution.stderr)
        before = stage08.read_bytes()
        control = mutation_verify.baseline_control(args.exe.resolve(), baseline, metadata, stage08)
        verify.require(stage08.read_bytes() == before, "baseline control overwrote Stage 08 bytes")
        verify.require(stage08.resolve() != baseline.resolve(), "reports share a path")
        report = {"status": "PASS", "stage08BytesUnchanged": True,
            "stage08Report": evidence.reference(stage08, ROOT, metadata), "baselineControl": control,
            "stage08Cases": len(verify.read_json(stage08)["results"]),
            "baselineCases": len(verify.read_json(baseline)["results"])}
    except Exception as error:
        report = {"status": "FAIL", "error": str(error)}
    evidence.write_json(output, report, metadata)
    print(json.dumps({"status": report["status"], "report": evidence.reference(output, ROOT, metadata)}))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
