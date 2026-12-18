"""Trust/runner tests and opt-in real Lean integrations.

Use Python -B. Set DG_TEST_ENGINE to a locally trusted Lean CLI to enable the
integration cases. To exercise an existing engine acceptance receipt, also set
DG_TEST_RECEIPT, DG_TEST_RECEIPT_SHA256 and DG_TEST_SOURCE_DIGEST from independent
records. All generated configurations are temporary and testOnly=true. Synthetic
approvals exercise the model only and are never live human authorizations.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SKILL = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))
from _common import ToolError, file_ref, json_bytes, json_loads, read_document, sha256_file, write_new_json
import _trust
import invoke_engine
import prepare_request
import verify_evidence


# Synthetic provenance labels for isolated tests. No upstream release is trusted here.
TEST_SOURCE_DIGEST = "d" * 64
TEST_PROGRAM_COMMIT = "e" * 40


def example(name="normal-delivery"):
    return read_document(SKILL / "examples" / (name + ".json"))[0]


def rejection():
    return {"schemaVersion": "delivery-governance/0.3", "mode": "model", "command": "replay",
            "decision": "REJECT", "errorCode": "invalidJson", "acceptedEventCount": 0,
            "failedEventIndex": None, "eventId": None, "summary": None, "state": None,
            "invariant": {"status": "NOT_CHECKED", "checkedIds": []}}


class Workspace:
    """Temporary external operator files and a separate fake governed directory."""

    def __init__(self, root, engine=None, receipt=None):
        self.root = Path(root)
        self.operator = self.root / "TEST_ONLY_operator"
        self.repository = self.root / "TEST_ONLY_governed_repository"
        self.operator.mkdir()
        self.repository.mkdir()
        self.counter = itertools.count()
        self.request = example()
        self.policy_ref = write_new_json(self.operator / "policy.json", self.request["policy"])
        if engine is None:
            engine = self.operator / "not-an-executable.test-only"
            engine.write_bytes(b"TEST FIXTURE ONLY - MUST NEVER BE EXECUTED")
        self.engine = Path(engine).resolve()
        self.config = {
            "schemaVersion": "custom-delivery-governance/trust/1", "status": "ADOPTED",
            "adoptedBy": "TEST_FIXTURE_ONLY", "testOnly": True,
            "repository": {"id": self.request["initial"]["repositoryId"], "root": str(self.repository)},
            "policy": {"path": self.policy_ref["path"], "sha256": self.policy_ref["sha256"]},
            "engine": {"path": str(self.engine), "sha256": sha256_file(self.engine),
                       "programCommit": TEST_PROGRAM_COMMIT, "sourceArtifactDigest": TEST_SOURCE_DIGEST},
            "limits": {"timeoutSeconds": 30},
        }
        if receipt:
            if not os.environ.get("DG_TEST_RECEIPT_SHA256") or not os.environ.get("DG_TEST_SOURCE_DIGEST"):
                raise ValueError("DG_TEST_RECEIPT requires DG_TEST_RECEIPT_SHA256 and DG_TEST_SOURCE_DIGEST")
            _, _, ref = read_document(receipt, os.environ["DG_TEST_RECEIPT_SHA256"])
            self.config["engine"]["sourceArtifactDigest"] = os.environ["DG_TEST_SOURCE_DIGEST"]
            self.config["engine"]["acceptanceReceipt"] = {"path": ref["path"], "sha256": ref["sha256"]}

    def arguments(self, request=None, config=None, config_parent=None, command="replay"):
        number = next(self.counter)
        config_ref = write_new_json((config_parent or self.operator) / f"trust-{number}.json",
                                    self.config if config is None else config)
        request_ref = write_new_json(self.root / f"request-{number}.json",
                                     self.request if request is None else request)
        return argparse.Namespace(trust_config=config_ref["path"], trust_config_sha256=config_ref["sha256"],
                                  request=request_ref["path"], request_sha256=request_ref["sha256"],
                                  output_dir=str(self.root / f"run-{number}"), command=command)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dg_TEST_ONLY_")
        self.addCleanup(temporary.cleanup)
        self.workspace = Workspace(temporary.name)

    def assert_not_spawned(self, args, code):
        with patch.object(invoke_engine.subprocess, "Popen") as spawn:
            result, exit_code = invoke_engine.invoke(args)
        spawn.assert_not_called()
        self.assertEqual(exit_code, 64)
        self.assertEqual(result["status"], "TOOL_ERROR")
        self.assertEqual(result["helperError"]["code"], code)
        self.assertIsNone(result["engineDecision"])
        record = read_document(Path(args.output_dir) / "invocation.json")[0]
        self.assertFalse(record["engineExecuted"])
        self.assertEqual(Path(record["preservedRequest"]["path"]).read_bytes(), Path(args.request).read_bytes())
        return record

    def control_process(self, stdout, *, stderr=b"test-only stderr\n", exit_code=1, timeout=False, drift=False):
        observed = {}

        class Process:
            returncode = None
            killed = False
            calls = 0

            def communicate(process, input=None, timeout=None):
                process.calls += 1
                if process.calls == 1:
                    observed["input"] = input
                    if observed["timeout"]:
                        raise subprocess.TimeoutExpired(observed["command"], timeout)
                process.returncode = exit_code

            def kill(process):
                process.killed = True

        process = Process()

        def factory(command, **kwargs):
            observed.update(command=command, timeout=timeout, kwargs=kwargs, process=process)
            kwargs["stdout"].write(stdout)
            kwargs["stderr"].write(stderr)
            if drift:
                Path(self.workspace.policy_ref["path"]).write_bytes(b'{"TEST_ONLY_TAMPERED":true}\n')
            return process

        return patch.object(invoke_engine.subprocess, "Popen", side_effect=factory), observed

    def test_unadopted_blank_adopter_wrong_flag_and_command_injection_fail(self):
        configurations = []
        for field, value in (("status", "DRAFT"), ("adoptedBy", "   ")):
            candidate = copy.deepcopy(self.workspace.config)
            candidate[field] = value
            configurations.append((candidate, "TRUST_NOT_ADOPTED"))
        candidate = copy.deepcopy(self.workspace.config)
        candidate["testOnly"] = 1
        configurations.append((candidate, "TRUST_FORMAT"))
        candidate = copy.deepcopy(self.workspace.config)
        candidate["engine"]["commandPrefix"] = ["cmd", "/c"]
        configurations.append((candidate, "TRUST_FORMAT"))
        candidate = copy.deepcopy(self.workspace.config)
        candidate["repository"]["root"] = "relative-root"
        configurations.append((candidate, "TRUST_PATH"))
        for configuration, code in configurations:
            with self.subTest(code=code, configuration=configuration):
                self.assert_not_spawned(self.workspace.arguments(config=configuration), code)

    def test_config_policy_and_engine_must_be_external_to_governed_repository(self):
        args = self.workspace.arguments(config_parent=self.workspace.repository)
        self.assert_not_spawned(args, "TRUST_LOCATION")
        configuration = copy.deepcopy(self.workspace.config)
        ref = write_new_json(self.workspace.repository / "local-policy.json", self.workspace.request["policy"])
        configuration["policy"] = {"path": ref["path"], "sha256": ref["sha256"]}
        self.assert_not_spawned(self.workspace.arguments(config=configuration), "TRUST_LOCATION")
        configuration = copy.deepcopy(self.workspace.config)
        configuration["engine"]["path"] = str(self.workspace.repository / "local-engine.exe")
        self.assert_not_spawned(self.workspace.arguments(config=configuration), "TRUST_LOCATION")

    def test_skill_files_are_not_adopted_operator_configuration(self):
        args = self.workspace.arguments()
        with patch.object(_trust, "SKILL_ROOT", self.workspace.operator):
            self.assert_not_spawned(args, "TRUST_LOCATION")

    def test_input_and_policy_pins_are_checked_before_process_creation(self):
        args = self.workspace.arguments()
        args.trust_config_sha256 = "0" * 64
        self.assert_not_spawned(args, "HASH_MISMATCH")
        configuration = copy.deepcopy(self.workspace.config)
        configuration["policy"]["sha256"] = "0" * 64
        self.assert_not_spawned(self.workspace.arguments(config=configuration), "HASH_MISMATCH")

    def test_invalid_host_paths_are_reported_as_trust_path_errors(self):
        invalid_path = str(self.workspace.root / "invalid") + "\x00host-path"
        for section, field in (("repository", "root"), ("policy", "path"), ("engine", "path")):
            with self.subTest(section=section):
                configuration = copy.deepcopy(self.workspace.config)
                configuration[section][field] = invalid_path
                self.assert_not_spawned(self.workspace.arguments(config=configuration), "TRUST_PATH")

    def test_mismatched_and_malformed_raw_requests_are_preserved_before_rejection(self):
        for scenario in ("pin-mismatch", "malformed-json", "invalid-utf8"):
            with self.subTest(scenario=scenario):
                args = self.workspace.arguments()
                source = Path(args.request)
                if scenario == "pin-mismatch":
                    raw = source.read_bytes() + b" \n"
                    error = "HASH_MISMATCH"
                elif scenario == "malformed-json":
                    raw, error = b'{"events":[', "JSON_INVALID"
                else:
                    raw, error = b'"\xff"', "JSON_INVALID"
                source.write_bytes(raw)
                if scenario != "pin-mismatch":
                    args.request_sha256 = file_ref(source)["sha256"]
                record = self.assert_not_spawned(args, error)
                self.assertEqual((Path(args.output_dir) / "request.json").read_bytes(), raw)
                self.assertEqual(source.read_bytes(), raw)
                self.assertEqual(record["requestRef"], file_ref(source))
                self.assertEqual(record["expectedRequestSha256"], args.request_sha256)
                if scenario == "pin-mismatch":
                    self.assertNotEqual(record["requestRef"]["sha256"], record["expectedRequestSha256"])

    def test_executable_hash_is_checked_before_process_creation(self):
        configuration = copy.deepcopy(self.workspace.config)
        configuration["engine"]["sha256"] = "0" * 64
        self.assert_not_spawned(self.workspace.arguments(config=configuration), "ENGINE_PIN_MISMATCH")

    def test_fixed_policy_and_repository_cannot_be_changed_by_request(self):
        altered = copy.deepcopy(self.workspace.request)
        altered["policy"]["requireDistinctReviewerAndApprover"] = True
        self.assert_not_spawned(self.workspace.arguments(request=altered), "POLICY_MISMATCH")
        altered = copy.deepcopy(self.workspace.request)
        altered["initial"]["repositoryId"] = "different-test-repository"
        self.assert_not_spawned(self.workspace.arguments(request=altered), "REPOSITORY_BINDING")

    def test_bad_receipt_binding_fails_even_for_test_only_runs(self):
        receipt = {"status": "PASS", "deliveryStatus": "READY_FOR_REVIEW", "testOnly": False,
                   "sourceArtifactDigest": "0" * 64}
        ref = write_new_json(self.workspace.operator / "TEST_ONLY_bad-receipt.json", receipt)
        configuration = copy.deepcopy(self.workspace.config)
        configuration["engine"]["acceptanceReceipt"] = {"path": ref["path"], "sha256": ref["sha256"]}
        self.assert_not_spawned(self.workspace.arguments(config=configuration), "ENGINE_PROVENANCE")

    def test_protocol_exit_mismatch_retains_raw_stdout_stderr_and_exit(self):
        raw = json_bytes(rejection())
        args = self.workspace.arguments()
        controller, observed = self.control_process(raw, exit_code=0)
        with controller:
            result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 64)
        self.assertEqual(result["helperError"]["code"], "ENGINE_PROTOCOL")
        self.assertEqual(result["runnerExitCode"], 0)
        self.assertEqual((Path(args.output_dir) / "engine.stdout.txt").read_bytes(), raw)
        self.assertEqual((Path(args.output_dir) / "engine.stderr.txt").read_bytes(), b"test-only stderr\n")
        self.assertEqual(observed["input"], Path(args.request).read_bytes())
        self.assertFalse(observed["kwargs"]["shell"])
        self.assertEqual(observed["command"], [str(self.workspace.engine), "replay", "--input", "-"])

    def test_missing_protocol_field_is_tool_error_not_uncaught_key_error(self):
        response = rejection()
        del response["invariant"]
        args = self.workspace.arguments()
        controller, _ = self.control_process(json_bytes(response))
        with controller:
            result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 64)
        self.assertEqual(result["helperError"]["code"], "ENGINE_PROTOCOL")
        self.assertIsNone(result["engineDecision"])

    def test_exit_three_preserves_both_supported_internal_failure_forms(self):
        forms = (("internalError", {"status": "NOT_CHECKED", "checkedIds": []}),
                 ("internalInvariantFailure", {"status": "FAIL", "checkedIds": [f"INV-{i:03d}" for i in range(1, 9)]}))
        for error, invariant in forms:
            with self.subTest(error=error):
                response = rejection()
                response.update(errorCode=error, invariant=invariant)
                raw = json_bytes(response)
                args = self.workspace.arguments()
                controller, _ = self.control_process(raw, exit_code=3)
                with controller:
                    result, code = invoke_engine.invoke(args)
                self.assertEqual(code, 3)
                self.assertEqual(result["status"], "ENGINE_RESULT")
                self.assertEqual(result["engineDecision"], "REJECT")
                self.assertEqual(result["engineErrorCode"], error)
                self.assertEqual(result["runnerExitCode"], 3)
                record = read_document(Path(args.output_dir) / "invocation.json")[0]
                self.assertEqual(record["invariant"], invariant)
                self.assertEqual((Path(args.output_dir) / "engine.stdout.txt").read_bytes(), raw)

    def test_exit_three_rejects_malformed_invariant_reports_as_tool_errors(self):
        forms = (("internalInvariantFailure", {"status": "FAIL", "checkedIds": []}),
                 ("internalError", {"status": "NOT_CHECKED", "checkedIds": ["INV-001"]}),
                 ("internalError", {"status": "PASS", "checkedIds": []}))
        for error, invariant in forms:
            with self.subTest(error=error, invariant=invariant):
                response = rejection()
                response.update(errorCode=error, invariant=invariant)
                raw = json_bytes(response)
                args = self.workspace.arguments()
                controller, _ = self.control_process(raw, exit_code=3)
                with controller:
                    result, code = invoke_engine.invoke(args)
                self.assertEqual(code, 64)
                self.assertEqual(result["status"], "TOOL_ERROR")
                self.assertIsNone(result["engineDecision"])
                self.assertEqual(result["runnerExitCode"], 3)
                self.assertEqual(result["helperError"]["code"], "ENGINE_PROTOCOL")
                self.assertEqual((Path(args.output_dir) / "engine.stdout.txt").read_bytes(), raw)

    def test_malformed_stdout_is_not_a_governance_rejection(self):
        args = self.workspace.arguments()
        raw = b"partial non-JSON result"
        controller, _ = self.control_process(raw, exit_code=2)
        with controller:
            result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 64)
        self.assertEqual(result["helperError"]["code"], "JSON_INVALID")
        self.assertEqual(result["runnerExitCode"], 2)
        self.assertIsNone(result["engineDecision"])
        self.assertEqual((Path(args.output_dir) / "engine.stdout.txt").read_bytes(), raw)

    def test_timeout_preserves_partial_streams_and_numeric_exit(self):
        args = self.workspace.arguments()
        raw, error = b'{"partial":', b"partial diagnostic\n"
        controller, observed = self.control_process(raw, stderr=error, exit_code=-9, timeout=True)
        with controller:
            result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 124)
        self.assertEqual(result["status"], "TIMEOUT")
        self.assertEqual(result["runnerExitCode"], -9)
        self.assertIs(type(result["runnerExitCode"]), int)
        self.assertTrue(observed["process"].killed)
        self.assertEqual(observed["process"].calls, 2)
        record = read_document(Path(args.output_dir) / "invocation.json")[0]
        self.assertEqual(Path(record["stdoutRef"]["path"]).read_bytes(), raw)
        self.assertEqual(Path(record["stderrRef"]["path"]).read_bytes(), error)
        self.assertEqual(record["helperError"]["code"], "ENGINE_TIMEOUT")
        self.assertIsNone(record["engineDecision"])

    def test_trust_drift_after_spawn_keeps_raw_observations_but_invalidates_result(self):
        args = self.workspace.arguments()
        controller, _ = self.control_process(json_bytes(rejection()), exit_code=1, drift=True)
        with controller:
            result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 64)
        self.assertEqual(result["helperError"]["code"], "TRUST_CHANGED")
        self.assertEqual(result["runnerExitCode"], 1)
        self.assertIsNone(result["engineDecision"])

    def test_existing_output_directory_is_never_overwritten(self):
        args = self.workspace.arguments()
        output = Path(args.output_dir)
        output.mkdir()
        sentinel = output / "existing-result.txt"
        sentinel.write_bytes(b"KEEP THIS RESULT")
        with patch.object(invoke_engine.subprocess, "Popen") as spawn, self.assertRaises(ToolError) as failure:
            invoke_engine.invoke(args)
        self.assertEqual(failure.exception.code, "OUTPUT_EXISTS")
        spawn.assert_not_called()
        self.assertEqual(sentinel.read_bytes(), b"KEEP THIS RESULT")
        self.assertEqual(list(output.iterdir()), [sentinel])

    def test_cli_usage_returns_json_and_exit_64(self):
        completed = subprocess.run([sys.executable, "-B", str(SCRIPTS / "invoke_engine.py")],
                                   capture_output=True, check=False)
        self.assertEqual(completed.returncode, 64, completed.stderr)
        result = json_loads(completed.stdout)
        self.assertEqual(result["helperError"]["code"], "USAGE")
        self.assertIsNone(result["engineDecision"])

    def test_child_environment_omits_runtime_injection_variables(self):
        with patch.dict(os.environ, {"PYTHONPATH": "untrusted", "LD_PRELOAD": "untrusted",
                                     "DYLD_INSERT_LIBRARIES": "untrusted", "LEAN_PATH": "untrusted",
                                     "LAKE_HOME": "untrusted", "ELAN_HOME": "untrusted", "PATH": "untrusted"}):
            result = invoke_engine.environment(self.workspace.engine)
        for name in ("PYTHONPATH", "LD_PRELOAD", "DYLD_INSERT_LIBRARIES", "LEAN_PATH", "LAKE_HOME", "ELAN_HOME"):
            self.assertNotIn(name, result)
        self.assertEqual(result["PATH"].split(os.pathsep)[0], str(self.workspace.engine.parent))
        self.assertNotIn("untrusted", result["PATH"])


@unittest.skipUnless(os.environ.get("DG_TEST_ENGINE"), "Set DG_TEST_ENGINE for opt-in fixed Lean CLI integrations")
class RealEngineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="dg_REAL_ENGINE_TEST_ONLY_")
        self.addCleanup(temporary.cleanup)
        self.workspace = Workspace(temporary.name, os.environ["DG_TEST_ENGINE"], os.environ.get("DG_TEST_RECEIPT"))

    def run_request(self, request, *, command="replay", expected_exit=0):
        args = self.workspace.arguments(request=request, command=command)
        result, code = invoke_engine.invoke(args)
        self.assertEqual(code, expected_exit, result)
        self.assertEqual(result["status"], "ENGINE_RESULT", result)
        self.assertTrue(result["testOnly"])
        self.assertEqual(result["mergeAuthorization"], "NOT_GRANTED_BY_THIS_TOOL")
        record = read_document(Path(args.output_dir) / "invocation.json")[0]
        self.assertEqual(record["engineRef"]["sha256"], sha256_file(self.workspace.engine))
        self.assertEqual(Path(record["preservedRequest"]["path"]).read_bytes(), Path(args.request).read_bytes())
        response = read_document(Path(args.output_dir) / "engine.stdout.txt")[0]
        return result, response, record

    def test_normal_delivery_has_five_events_and_can_merge(self):
        result, response, _ = self.run_request(example())
        self.assertEqual(result["engineDecision"], "ACCEPT")
        self.assertEqual(response["acceptedEventCount"], 5)
        self.assertTrue(response["summary"]["canMerge"])

    def test_legacy_onboarding_has_no_events_and_cannot_merge(self):
        _, response, _ = self.run_request(example("legacy-onboarding"))
        self.assertEqual(response["acceptedEventCount"], 0)
        self.assertFalse(response["summary"]["canMerge"])

    def test_revalidation_is_merged_after_fifteen_events(self):
        _, response, _ = self.run_request(example("revalidation"))
        self.assertEqual(response["acceptedEventCount"], 15)
        self.assertEqual(response["summary"]["phase"], "MERGED")
        self.assertFalse(response["summary"]["canMerge"])

    def test_validate_returns_null_state(self):
        _, response, _ = self.run_request(example(), command="validate")
        self.assertIsNone(response["state"])
        self.assertTrue(response["summary"]["canMerge"])

    def test_illegal_event_is_engine_reject_exit_one(self):
        request = example()
        request["events"][0]["actorId"] = "TEST_ONLY_UNKNOWN_ACTOR"
        result, response, _ = self.run_request(request, expected_exit=1)
        self.assertEqual(result["engineDecision"], "REJECT")
        self.assertEqual(response["errorCode"], "unknownActor")
        self.assertEqual(response["acceptedEventCount"], 0)

    def test_malformed_payload_is_engine_reject_exit_two(self):
        request = example()
        del request["events"][0]["payload"]["newTarget"]
        result, response, _ = self.run_request(request, expected_exit=2)
        self.assertEqual(result["engineDecision"], "REJECT")
        self.assertEqual(response["errorCode"], "schemaMismatch")
        self.assertIsNone(response["state"])

    def test_prepare_invoke_and_evidence_preserve_source_history(self):
        request = example()
        args = self.workspace.arguments(request=request)
        initial = write_new_json(self.workspace.root / "initial.json", request["initial"])
        history = write_new_json(self.workspace.root / "history.json", request["events"][:4])
        proposed = write_new_json(self.workspace.root / "proposed-TEST_ONLY.json", request["events"][4:])
        original_history = Path(history["path"]).read_bytes()
        prepared_path = self.workspace.root / "prepared.json"
        preparation = argparse.Namespace(trust_config=args.trust_config, trust_config_sha256=args.trust_config_sha256,
                                         initial=initial["path"], initial_sha256=initial["sha256"],
                                         history=history["path"], history_sha256=history["sha256"],
                                         append=proposed["path"], append_sha256=proposed["sha256"], output=str(prepared_path))
        prepared = prepare_request.prepare(preparation)
        self.assertEqual(prepared["status"], "PREPARED_NOT_VALIDATED")
        args.request, args.request_sha256 = str(prepared_path), prepared["requestRef"]["sha256"]
        result, code = invoke_engine.invoke(args)
        self.assertEqual(code, 0, result)
        self.assertTrue(result["summary"]["canMerge"])
        self.assertEqual(Path(history["path"]).read_bytes(), original_history)
        self.assertEqual(read_document(prepared_path)[0], request)

        # Bind local raw engine output as evidence; this does not declare a CI outcome.
        subject = result["summary"]["currentScope"]
        scope_ref = write_new_json(self.workspace.root / "scope.json", subject)
        raw_ref = file_ref(Path(args.output_dir) / "engine.stdout.txt")
        manifest = {"schemaVersion": "custom-delivery-governance/evidence/1", "subject": subject,
                    "artifacts": [{"id": "TEST_ONLY_engine_output", "path": "engine.stdout.txt",
                                   "sha256": raw_ref["sha256"], "bytes": raw_ref["bytes"], "subject": subject,
                                   "kind": "raw-model-decision", "producer": "TEST_FIXTURE_ONLY"}]}
        manifest_ref = write_new_json(self.workspace.root / "evidence.json", manifest)
        evidence_args = argparse.Namespace(manifest=manifest_ref["path"], manifest_sha256=manifest_ref["sha256"],
                                           root=args.output_dir, expected_scope=scope_ref["path"],
                                           expected_scope_sha256=scope_ref["sha256"])
        report = verify_evidence.verify(evidence_args)
        self.assertEqual(report["status"], "INTEGRITY_MATCH")
        self.assertEqual(report["authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(report["ciOutcome"], "NOT_EVALUATED")
        write_new_json(self.workspace.root / "evidence-report.json", report)
        self.assertEqual(Path(history["path"]).read_bytes(), original_history)


if __name__ == "__main__":
    unittest.main()
