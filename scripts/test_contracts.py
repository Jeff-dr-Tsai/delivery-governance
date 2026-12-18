"""Validate schemas, then exercise the real Lean CLI against contract fixtures.

No Python governance reducer is present. Expected assertions are explicit fixture
data. Full rejected-state atomicity belongs to the Lean core test suite.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
import time
import evidence

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key: {key!r}")
        result[key] = value
    return result


def parse(text):
    return json.loads(text, object_pairs_hook=unique_object,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(x)))


def at(value, path):
    for part in path.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def validators():
    schemas = [parse(p.read_text(encoding="utf-8")) for p in sorted((ROOT / "contracts").glob("*.schema.json"))]
    check(len(schemas) == 4, "expected exactly four schemas")
    for schema in schemas:
        Draft202012Validator.check_schema(schema)
    registry = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas)
    return {s["$id"].rsplit("/", 1)[-1]: Draft202012Validator(s, registry=registry) for s in schemas}


def run_cli(exe, args, text=None):
    proc = subprocess.run([str(exe), *args], input=text, cwd=ROOT, encoding="utf-8",
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    value = parse(proc.stdout)
    check(isinstance(value, dict), "stdout must contain exactly one JSON object")
    return proc, value


def assert_response(case, proc, response, response_validator):
    response_validator.validate(response)
    expected = case["expected"]
    check(proc.returncode == expected["exit"], f"exit {proc.returncode}, expected {expected['exit']}; {response}")
    for field, wanted in expected.items():
        if field != "exit":
            check(response[field] == wanted, f"{field}: {response[field]!r} != {wanted!r}")
    for path, wanted in case.get("checks", {}).items():
        check(at(response, path) == wanted, f"{path}: {at(response, path)!r} != {wanted!r}")
    if proc.returncode:
        check(response["summary"] is None and response["state"] is None, "rejection exposed a partial success state")
        check(response["invariant"]["status"] == "NOT_CHECKED", "rejection must not claim invariant PASS")
    else:
        check(response["invariant"]["status"] == "PASS", "successful replay lacks invariant PASS")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--schema-only", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--run-id")
    parser.add_argument("--source-digest")
    args = parser.parse_args()
    if not args.schema_only and args.exe is None:
        parser.error("--exe is required unless --schema-only is explicit")
    exe = args.exe.resolve() if args.exe else None
    metadata = evidence.context(ROOT, args.run_id, args.source_digest)
    report_path = args.report or ROOT / "verification/results/runs" / metadata["runId"] / "contracts.json"
    check(not report_path.exists(), "report already exists; choose a new run ID or report path")
    started = time.time()
    results = []
    vs = validators()
    request_validator, response_validator = vs["delivery.schema.json"], vs["decision.schema.json"]
    manifest = parse((ROOT / "fixtures/manifest.json").read_text(encoding="utf-8"))
    for case in manifest["cases"]:
        result = {"name": case["name"], "covers": case["covers"], "schema": "NOT_RUN", "cli": "NOT_RUN"}
        try:
            raw = (ROOT / case["input"]).read_text(encoding="utf-8")
            try:
                request_data = parse(raw)
                valid = request_validator.is_valid(request_data)
            except (ValueError, json.JSONDecodeError):
                valid = False
            check(valid == case["schemaValid"], f"schema validity {valid}, expected {case['schemaValid']}")
            result["schema"] = "PASS"
            if exe is not None:
                proc, response = run_cli(exe, ["replay", "--input", "-"], raw)
                assert_response(case, proc, response, response_validator)
                result.update(cli="PASS", exit=proc.returncode)
        except Exception as error:
            result["error"] = str(error)
            result["cli" if result["schema"] == "PASS" and exe else "schema"] = "FAIL"
        results.append(result)
    if exe is not None:
        for name in ["direct", "revalidation"]:
            result = {"name": f"cli-modes-{name}", "covers": ["TC-P015"], "schema": "PASS", "cli": "NOT_RUN"}
            try:
                raw = (ROOT / f"examples/{name}.json").read_text(encoding="utf-8")
                _, first = run_cli(exe, ["replay", "--input", "-"], raw)
                for mode in ["file", "repeat", "roundtrip", "lean-encoded-roundtrip", "demo", "validate"]:
                    command = ["replay", "--input", f"examples/{name}.json"] if mode == "file" else \
                        ["demo", name] if mode == "demo" else ["validate", "--input", "-"] if mode == "validate" else ["replay", "--input", "-"]
                    inp = json.dumps(parse(raw), ensure_ascii=False) if mode == "roundtrip" else raw
                    if mode == "lean-encoded-roundtrip":
                        restored = parse(raw)
                        restored["events"] = [entry["event"] for entry in first["state"]["auditTrail"]]
                        inp = json.dumps(restored, ensure_ascii=False)
                    proc, result_value = run_cli(exe, command, inp if command[-1] == "-" else None)
                    response_validator.validate(result_value)
                    check(proc.returncode == 0, f"{mode} failed: {result_value}")
                    check(result_value["summary"] == first["summary"], f"{mode} changed summary")
                    check(result_value["state"] == (None if mode == "validate" else first["state"]), f"{mode} changed state")
                result["cli"] = "PASS"
            except Exception as error:
                result.update(cli="FAIL", error=str(error))
            results.append(result)
        for name, command, code in [("unknown-command", ["unknown"], "invalidCliArguments"),
                ("missing-file", ["replay", "--input", "fixtures/does-not-exist.json"], "inputReadError"),
                ("state-option-forbidden", ["replay", "--state", "{}"], "invalidCliArguments")]:
            result = {"name": name, "covers": ["TC-P015"], "schema": "PASS", "cli": "NOT_RUN"}
            try:
                proc, response = run_cli(exe, command)
                assert_response({"expected": {"exit": 2, "decision": "REJECT", "errorCode": code}}, proc, response, response_validator)
                result["cli"] = "PASS"
            except Exception as error:
                result.update(cli="FAIL", error=str(error))
            results.append(result)
    failures = [r for r in results if "FAIL" in (r["schema"], r["cli"])]
    report = {"status": "FAIL" if failures else "PASS", "mode": "schema-only" if args.schema_only else "schema-and-cli",
        "python": sys.version, "jsonschema": importlib.metadata.version("jsonschema"),
        "seconds": round(time.time() - started, 3), "results": results,
        "coreOnlyObligations": manifest["coreOnlyObligations"]}
    evidence.write_json(report_path, report, metadata)
    print(json.dumps({"status": report["status"], "cases": len(results), "failed": len(failures),
                      "cli": "NOT_RUN" if args.schema_only else "RUN",
                      "report": evidence.reference(report_path, ROOT, metadata)}))
    for failure in failures:
        print(f"{failure['name']}: {failure['error']}", file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
