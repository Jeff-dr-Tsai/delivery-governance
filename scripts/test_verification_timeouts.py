"""Exercise real timeout/log behavior and reject invalid budgets before a run starts."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import evidence
import verify

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id")
    parser.add_argument("--source-digest")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    metadata = evidence.context(ROOT, args.run_id, args.source_digest)
    output = args.report or ROOT / "verification/results/runs" / metadata["runId"] / "timeout-controls.json"
    verify.RESULTS = output.parent / "timeout-control-logs"
    verify.RUN_METADATA = metadata
    results = []
    try:
        command = [sys.executable, "-I", "-S", "-B", "-c",
                   "import time; print('timeout-control-started', flush=True); time.sleep(10)"]
        try:
            verify.run(command, "deadline", timeout=1)
        except verify.GateFailure as error:
            verify.require("timed out after 1s" in str(error), "wrong rejecting gate: " + str(error))
        else:
            raise verify.GateFailure("sleeping child exceeded its deadline without rejection")
        log = verify.RESULTS / "deadline.log"
        text = log.read_text(encoding="utf-8")
        verify.require("timeout-control-started" in text and "TIMEOUT after 1s" in text,
                       "timeout log lost the child's output or actual deadline")
        results.append({"name": "real-child-timeout-retains-output", "status": "PASS",
                        "log": evidence.reference(log, ROOT, metadata, "log")})

        successful = verify.run([sys.executable, "-I", "-S", "-B", "-c", "print('completed')"],
                                "completed", timeout=30)
        verify.require(successful["timeoutSeconds"] == 30 and successful["stdout"].strip() == "completed",
                       "successful command did not preserve its actual timeout setting")
        results.append({"name": "completed-child-records-budget", "status": "PASS", "execution": successful})

        for index, value in enumerate(["0", "-1", "86401", "1.5", "NaN", "True"]):
            run_id = "invalid-timeout-" + metadata["runId"] + "-" + str(index)
            run_dir = ROOT / "verification/results/runs" / run_id
            verify.require(not run_dir.exists(), "invalid-budget test output already exists")
            execution = subprocess.run(evidence.python_command("scripts/verify.py", "--development",
                "--run-id", run_id, "--mutation-timeout-seconds", value, root=ROOT), cwd=ROOT,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
            verify.require(execution.returncode == 2 and "timeout must be an integer" in execution.stderr
                           and not run_dir.exists(), "invalid timeout started a verification run: " + value)
            log = verify.RESULTS / ("invalid-" + str(index) + ".log")
            with log.open("x", encoding="utf-8") as stream:
                stream.write(execution.stdout + "\nSTDERR:\n" + execution.stderr)
            results.append({"name": "reject-budget-" + value, "status": "PASS",
                            "log": evidence.reference(log, ROOT, metadata, "log")})
        bundle = ROOT.parent / ("invalid-timeout-bundle-" + metadata["runId"])
        verify.require(not bundle.exists(), "invalid-budget bundle output already exists")
        execution = subprocess.run(evidence.python_command("scripts/build_trusted_bundle.py", "--output", bundle,
            "--mutation-timeout-seconds", "7200", "--verification-timeout-seconds", "7200", root=ROOT),
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
        verify.require(execution.returncode == 2 and "verification timeout must be greater" in execution.stderr
                       and not bundle.exists(), "builder created a bundle with no outer timeout margin")
        log = verify.RESULTS / "invalid-bundle-budget.log"
        with log.open("x", encoding="utf-8") as stream:
            stream.write(execution.stdout + "\nSTDERR:\n" + execution.stderr)
        results.append({"name": "builder-rejects-no-outer-margin", "status": "PASS",
                        "log": evidence.reference(log, ROOT, metadata, "log")})
        result = {"status": "PASS", "results": results}
    except Exception as error:
        result = {"status": "FAIL", "results": results, "error": str(error)}
    evidence.write_json(output, result, metadata)
    print(json.dumps({"status": result["status"], "report": evidence.reference(output, ROOT, metadata)}))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
