"""Invoke the fixed Lean CLI and preserve observations; never authorize an external merge.

--trust-config PATH --trust-config-sha256 HASH --request PATH
--request-sha256 HASH --output-dir NEW_DIRECTORY [--command replay|validate]
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time

from _common import HelperArgumentParser, ToolError, check, json_loads, json_bytes
from _common import file_ref, sha256_bytes, write_new_bytes, write_new_json, MAX_JSON_BYTES
from _trust import load_trust, unchanged, SKILL_ROOT


def environment(engine):
    blocked = {"LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "LD_DEBUG", "LIBRARY_PATH"}
    values = {k: v for k, v in os.environ.items()
              if k.upper() not in blocked and not k.upper().startswith(("DYLD_", "LEAN_", "LAKE_", "ELAN_", "PYTHON"))}
    system = str(Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32") if os.name == "nt" else "/usr/bin:/bin"
    values["PATH"] = os.pathsep.join([str(engine.parent), system])
    return values


def validate_response(response, exit_code, command, event_count):
    """Check the engine's wire protocol, never compute its governance predicates."""
    required = {"schemaVersion", "mode", "command", "decision", "errorCode", "failedEventIndex", "eventId",
                "acceptedEventCount", "invariant", "summary", "state"}
    check(isinstance(response, dict) and set(response) == required
          and response.get("schemaVersion") == "delivery-governance/0.3"
          and response.get("mode") == "model" and response.get("command") == command,
          "ENGINE_PROTOCOL", "Unexpected engine response format or command")
    count = response.get("acceptedEventCount")
    check(type(count) is int and 0 <= count <= event_count, "ENGINE_PROTOCOL", "Invalid acceptedEventCount")
    if exit_code == 0:
        summary = response.get("summary")
        invariant = response.get("invariant")
        check(response.get("decision") == "ACCEPT" and response.get("errorCode") is None
              and response.get("failedEventIndex") is None and response.get("eventId") is None
              and count == event_count and isinstance(summary, dict)
              and type(summary.get("revision")) is int and summary["revision"] == event_count
              and type(summary.get("canMerge")) is bool
              and isinstance(invariant, dict) and invariant.get("status") == "PASS"
              and invariant.get("checkedIds") == [f"INV-{i:03d}" for i in range(1, 9)],
              "ENGINE_PROTOCOL", "Exit 0 is not a complete ACCEPT/invariant result")
        check((command == "validate" and response.get("state") is None)
              or (command == "replay" and isinstance(response.get("state"), dict)),
              "ENGINE_PROTOCOL", "Response state does not match the selected CLI command")
    else:
        check(exit_code in (1, 2, 3) and response.get("decision") == "REJECT"
              and isinstance(response.get("errorCode"), str) and bool(response["errorCode"])
              and response.get("summary") is None and response.get("state") is None,
              "ENGINE_PROTOCOL", "Nonzero exit is not a supported engine REJECT result")
        expected_invariant = ({"status": "FAIL", "checkedIds": [f"INV-{i:03d}" for i in range(1, 9)]}
                              if response["errorCode"] == "internalInvariantFailure"
                              else {"status": "NOT_CHECKED", "checkedIds": []})
        check(response["invariant"] == expected_invariant, "ENGINE_PROTOCOL", "Invalid REJECT invariant report")


def invoke(args):
    output = Path(args.output_dir).absolute()
    check(not output.exists() and not output.is_symlink(), "OUTPUT_EXISTS", "Use a new output directory for every invocation")
    check(not output.resolve().is_relative_to(SKILL_ROOT), "OUTPUT_LOCATION", "Write delivery artifacts outside the Skill")
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise ToolError("OUTPUT_CREATE", str(exc)) from exc
    output = output.resolve()
    record = {"schemaVersion": "custom-delivery-governance/invocation/1",
              "executionAuthority": "ASSISTANT_HELPER_OBSERVATION", "status": "TOOL_ERROR",
              "engineExecuted": False, "engineDecision": None, "engineErrorCode": None,
              "runnerExitCode": None, "mergeAuthorization": "NOT_GRANTED_BY_THIS_TOOL"}
    stdout_path, stderr_path = output / "engine.stdout.txt", output / "engine.stderr.txt"
    started = time.monotonic()
    return_code = 64
    try:
        request_path = Path(args.request).resolve(strict=True)
        with request_path.open("rb") as source:
            raw = source.read(MAX_JSON_BYTES + 1)
        check(len(raw) <= MAX_JSON_BYTES, "JSON_SIZE", "Request exceeds 16 MiB; original input is untouched")
        record["requestRef"] = {"path": str(request_path), "sha256": sha256_bytes(raw), "bytes": len(raw)}
        record["expectedRequestSha256"] = args.request_sha256
        record["preservedRequest"] = write_new_bytes(output / "request.json", raw)
        check(record["requestRef"]["sha256"] == args.request_sha256, "HASH_MISMATCH", "Request differs from the supplied pin")
        request = json_loads(raw)
        trust = load_trust(args.trust_config, args.trust_config_sha256, check_engine=True)
        record.update(testOnly=trust["testOnly"], trustConfigRef=trust["configRef"], policyRef=trust["policyRef"],
                      engineRef=trust["engineRef"], engineAcceptanceReceiptRef=trust.get("engineAcceptanceReceiptRef"),
                      operatorDeclaredEngineCommit=trust["config"]["engine"]["programCommit"],
                      operatorDeclaredEngineSourceDigest=trust["config"]["engine"]["sourceArtifactDigest"])
        check(isinstance(request, dict) and request.get("policy") == trust["policy"],
              "POLICY_MISMATCH", "Request policy differs from the adopted external policy")
        check(isinstance(request.get("initial"), dict)
              and request["initial"].get("repositoryId") == trust["config"]["repository"]["id"],
              "REPOSITORY_BINDING", "Request belongs to a different governed repository")
        check(isinstance(request.get("events"), list), "REQUEST_FORMAT", "Request events must be an array")
        command = [str(trust["enginePath"]), args.command, "--input", "-"]
        timeout = trust["config"]["limits"]["timeoutSeconds"]
        record.update(command=command, timeoutSeconds=timeout)
        with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
            process = subprocess.Popen(command, cwd=output, env=environment(trust["enginePath"]),
                                       stdin=subprocess.PIPE, stdout=out, stderr=err, shell=False)
            record["engineExecuted"] = True
            try:
                process.communicate(input=raw, timeout=timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.communicate()
                record.update(status="TIMEOUT", runnerExitCode=process.returncode,
                              helperError={"code": "ENGINE_TIMEOUT", "message": "Pinned engine exceeded the configured deadline"})
                return_code = 124
            else:
                record["runnerExitCode"] = process.returncode
        unchanged(trust)
        if record["status"] != "TIMEOUT":
            check(stdout_path.stat().st_size <= MAX_JSON_BYTES, "ENGINE_OUTPUT_SIZE", "Engine output exceeds 16 MiB; raw output retained")
            response = json_loads(stdout_path.read_bytes())
            validate_response(response, process.returncode, args.command, len(request["events"]))
            record.update(status="ENGINE_RESULT", engineDecision=response["decision"],
                          engineErrorCode=response["errorCode"], acceptedEventCount=response["acceptedEventCount"],
                          summary=response["summary"], invariant=response["invariant"])
            return_code = process.returncode
    except ToolError as exc:
        record.update(status="TOOL_ERROR", engineDecision=None, helperError={"code": exc.code, "message": str(exc)})
        return_code = 64
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        record.update(status="TOOL_ERROR", engineDecision=None, helperError={"code": "ENGINE_IO", "message": str(exc)})
        return_code = 64
    finally:
        record["elapsedMilliseconds"] = int((time.monotonic() - started) * 1000)
        for name, path in (("stdoutRef", stdout_path), ("stderrRef", stderr_path)):
            if path.is_file():
                record[name] = file_ref(path)
        record_ref = write_new_json(output / "invocation.json", record)
    result = {"status": record["status"], "engineDecision": record["engineDecision"],
              "engineErrorCode": record["engineErrorCode"], "runnerExitCode": record["runnerExitCode"],
              "summary": record.get("summary"), "testOnly": record.get("testOnly"),
              "mergeAuthorization": record["mergeAuthorization"], "invocationRef": record_ref}
    if "helperError" in record:
        result["helperError"] = record["helperError"]
    return result, return_code


def main(argv=None):
    parser = HelperArgumentParser(description=__doc__)
    for name in ("trust-config", "trust-config-sha256", "request", "request-sha256", "output-dir"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--command", choices=["replay", "validate"], default="replay")
    try:
        args = parser.parse_args(argv)
        result, code = invoke(args)
    except ToolError as exc:
        result, code = {"status": "TOOL_ERROR", "engineDecision": None,
                        "helperError": {"code": exc.code, "message": str(exc)}}, 64
    sys.stdout.buffer.write(json_bytes(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
