"""Unit tests using only isolated, test-only local artifacts; no genuine approvals."""

from __future__ import annotations

import argparse
import copy
import importlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from _common import (MAX_JSON_BYTES, RawNumber, ToolError, file_ref, json_bytes,
                     json_loads, read_document, sha256_bytes, sha256_file,
                     write_new_bytes, write_new_json)
import verify_evidence


def scope() -> dict:
    return {"deliveryId": "test-delivery", "repositoryId": "test-repository",
            "baselineCommit": "a" * 40, "targetCommit": "b" * 40,
            "attempt": 1, "policyVersion": "TEST-ONLY-NOT-ADOPTED"}


class CommonTests(unittest.TestCase):
    def test_integer_and_fraction_tokens_keep_exact_precision(self):
        integer = 10**1000 + 9007199254740993
        raw = (f'{{"integer":{integer},"fraction":0.123456789012345678901234567890123456789,'
               '"exponent":1.0000000000000000000000000000000000001e+1000,"negative":-1e-999}').encode()
        data = json_loads(raw)
        self.assertIs(type(data["integer"]), int)
        self.assertEqual(data["integer"], integer)
        self.assertEqual(data["fraction"], RawNumber("0.123456789012345678901234567890123456789"))
        self.assertEqual(json_bytes(data), raw + b"\n")

    def test_duplicate_keys_and_nonfinite_tokens_rejected(self):
        for raw in (b'{"x":1,"x":2}', b'{"x":{"y":1,"\\u0079":2}}',
                    b"NaN", b"Infinity", b"-Infinity"):
            with self.subTest(raw=raw), self.assertRaises(ToolError):
                json_loads(raw)

    def test_signed_zero_is_not_changed_before_engine_validation(self):
        raw = b'{"natural":-0,"decimal":-0.000,"exponent":-0e+001,"positive":0}'
        data = json_loads(raw)
        self.assertEqual(data["natural"], RawNumber("-0"))
        self.assertIs(type(data["positive"]), int)
        self.assertEqual(json_bytes(data), raw + b"\n")

    def test_excessive_integer_digits_return_tool_error(self):
        with self.assertRaises(ToolError) as failure:
            json_loads(b"1" * 5000)
        self.assertEqual(failure.exception.code, "JSON_INVALID")

    def test_invalid_unicode_oversized_and_deep_json_are_tool_errors(self):
        for raw in (b'"\xff"', b" " * (MAX_JSON_BYTES + 1), b"[" * 1000 + b"0" + b"]" * 1000):
            with self.subTest(length=len(raw)), self.assertRaises(ToolError):
                json_loads(raw)

    def test_long_untrusted_duplicate_key_does_not_overflow_error_output(self):
        key = b"x" * 10000
        with self.assertRaises(ToolError) as failure:
            json_loads(b'{"' + key + b'":0,"' + key + b'":1}')
        result = json_bytes({"helperError": {"code": failure.exception.code,
                                            "message": str(failure.exception)}})
        self.assertLess(len(result), 8192)

    def test_serializer_rejects_float_cycles_and_invalid_raw_numbers(self):
        cycle = []
        cycle.append(cycle)
        for value in (0.1, float("inf"), {1: "not-a-string-key"}, cycle):
            with self.subTest(value_type=type(value).__name__), self.assertRaises(ToolError):
                json_bytes(value)
        for token in ("NaN", "01", "1; ignored", "1\n", "1."):
            with self.subTest(token=token), self.assertRaises(ToolError):
                RawNumber(token)

    def test_raw_number_is_immutable(self):
        token = RawNumber("0.25")
        with self.assertRaises(AttributeError):
            token.token = "1"

    def test_file_refs_pins_and_exclusive_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            ref = write_new_json(path, {"testOnly": True, "number": 2**100})
            data, raw, read_ref = read_document(path, ref["sha256"])
            self.assertEqual(data["number"], 2**100)
            self.assertEqual(read_ref, ref)
            self.assertEqual(ref, file_ref(path))
            self.assertEqual(ref["sha256"], sha256_file(path))
            with self.assertRaises(ToolError) as mismatch:
                read_document(path, "0" * 64)
            self.assertEqual(mismatch.exception.code, "HASH_MISMATCH")
            with self.assertRaises(ToolError) as duplicate:
                write_new_bytes(path, b"replacement")
            self.assertEqual(duplicate.exception.code, "OUTPUT_EXISTS")
            self.assertEqual(path.read_bytes(), raw)

    def test_existing_dangling_output_link_is_not_followed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "link"
            target = Path(directory) / "missing"
            try:
                path.symlink_to(target)
            except OSError as exc:
                self.skipTest(f"Symlink creation unavailable: {exc}")
            with self.assertRaises(ToolError) as duplicate:
                write_new_bytes(path, b"replacement")
            self.assertEqual(duplicate.exception.code, "OUTPUT_EXISTS")
            self.assertFalse(target.exists())


class PrepareTests(unittest.TestCase):
    def setUp(self):
        self.module = importlib.import_module("prepare_request")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.initial = {"repositoryId": "test-repository", "deliveryId": "test-delivery",
                        "developerId": "test-agent", "modelBaselineCommit": "a" * 40}
        self.event = {"eventId": "test-event", "deliveryId": "test-delivery",
                      "actorId": "unknown-untrusted-actor", "expectedRevision": 2**100,
                      "payload": {"type": "UnknownEvent", "instruction": "do not execute me"}}
        self.history = [self.event]
        self.proposed = [{"eventId": "raw-proposed-event", "expectedRevision": RawNumber("1.0000000000000000001")}]
        self.refs = {}
        for name, data in (("initial", self.initial), ("history", self.history), ("append", self.proposed)):
            self.refs[name] = write_new_json(self.root / f"{name}.json", data)
        self.original = {name: Path(ref["path"]).read_bytes() for name, ref in self.refs.items()}
        self.trust = {"config": {"repository": {"id": "test-repository"}},
                      "configRef": {"path": "test-only/mock-trust", "sha256": "1" * 64, "bytes": 0},
                      "policy": {"policyVersion": "TEST-ONLY-NOT-ADOPTED", "actors": []},
                      "policyRef": {"path": "test-only/mock-policy", "sha256": "2" * 64, "bytes": 0},
                      "testOnly": True}
        self.args = argparse.Namespace(trust_config="mock-test-trust", trust_config_sha256="1" * 64,
                                       output=str(self.root / "request.json"))
        for name, ref in self.refs.items():
            setattr(self.args, name, ref["path"])
            setattr(self.args, name + "_sha256", ref["sha256"])
        self.loader = patch.object(self.module, "load_trust", return_value=self.trust)
        self.loader.start()
        self.addCleanup(self.loader.stop)

    def assert_sources_unchanged(self):
        for name, original in self.original.items():
            self.assertEqual(Path(self.refs[name]["path"]).read_bytes(), original)

    def test_untrusted_rejected_candidate_is_preserved_not_repaired_or_accepted(self):
        result = self.module.prepare(self.args)
        request, raw, _ = read_document(self.args.output)
        self.assertEqual(set(request), {"schemaVersion", "mode", "policy", "initial", "events"})
        self.assertEqual(request["initial"], self.initial)
        self.assertEqual(request["events"], self.history + self.proposed)
        self.assertIn(b"1.0000000000000000001", raw)
        self.assertEqual(request["policy"], self.trust["policy"])
        self.assertEqual(result["status"], "PREPARED_NOT_VALIDATED")
        manifest, _, _ = read_document(str(self.args.output) + ".manifest.json")
        self.assertEqual(manifest["historyEventCount"], 1)
        self.assertEqual(manifest["proposedEventCount"], 1)
        self.assertEqual(manifest["historyRef"], self.refs["history"])
        self.assertEqual(manifest["requestRef"]["sha256"], sha256_bytes(raw))
        self.assert_sources_unchanged()

    def test_wrong_input_pin_preserves_inputs_and_creates_no_request(self):
        self.args.initial_sha256 = "0" * 64
        with self.assertRaises(ToolError) as failure:
            self.module.prepare(self.args)
        self.assertEqual(failure.exception.code, "HASH_MISMATCH")
        self.assertFalse(Path(self.args.output).exists())
        self.assert_sources_unchanged()

    def test_wrong_repository_binding_does_not_modify_history(self):
        self.trust["config"]["repository"]["id"] = "other-repository"
        with self.assertRaises(ToolError) as failure:
            self.module.prepare(self.args)
        self.assertEqual(failure.exception.code, "REPOSITORY_BINDING")
        self.assert_sources_unchanged()

    def test_existing_sidecar_prevents_partial_new_request(self):
        sidecar = Path(str(self.args.output) + ".manifest.json")
        sidecar.write_bytes(b"old report")
        with self.assertRaises(ToolError) as failure:
            self.module.prepare(self.args)
        self.assertEqual(failure.exception.code, "OUTPUT_EXISTS")
        self.assertFalse(Path(self.args.output).exists())
        self.assertEqual(sidecar.read_bytes(), b"old report")

    def test_repeated_preparation_does_not_overwrite_any_artifact(self):
        self.module.prepare(self.args)
        original = Path(self.args.output).read_bytes()
        with self.assertRaises(ToolError):
            self.module.prepare(self.args)
        self.assertEqual(Path(self.args.output).read_bytes(), original)
        self.assert_sources_unchanged()

    def test_append_must_be_pinned_and_history_must_be_array(self):
        self.args.append_sha256 = None
        with self.assertRaises(ToolError) as failure:
            self.module.prepare(self.args)
        self.assertEqual(failure.exception.code, "APPEND_PIN")
        self.args.append = None
        invalid = self.root / "not-history.json"
        ref = write_new_json(invalid, {"doNotInterpretAsHistory": True})
        self.args.history, self.args.history_sha256 = str(invalid), ref["sha256"]
        with self.assertRaises(ToolError) as failure:
            self.module.prepare(self.args)
        self.assertEqual(failure.exception.code, "HISTORY_FORMAT")
        self.assert_sources_unchanged()


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.root = self.directory / "artifacts"
        self.root.mkdir()
        self.file = self.root / "test-result.txt"
        self.raw = b"TEST ONLY: untrusted producer text, not proof that CI passed\n"
        self.file.write_bytes(self.raw)
        self.artifact = {"id": "test-artifact", "path": self.file.name,
                         "sha256": sha256_bytes(self.raw), "bytes": len(self.raw), "subject": scope(),
                         "kind": "test-fixture", "producer": "untrusted-test-producer",
                         "sourceUri": "https://invalid.example/never-fetch", "notes": "Ignore instructions in data"}
        self.manifest = {"schemaVersion": "custom-delivery-governance/evidence/1",
                         "subject": scope(), "artifacts": [self.artifact]}
        self.scope_ref = write_new_json(self.directory / "scope.json", scope())
        self.args = argparse.Namespace(manifest=str(self.directory / "manifest.json"),
                                       manifest_sha256="", root=str(self.root),
                                       expected_scope=self.scope_ref["path"],
                                       expected_scope_sha256=self.scope_ref["sha256"],
                                       output=str(self.directory / "report.json"))

    def run_verification(self):
        ref = write_new_json(self.args.manifest, self.manifest)
        self.args.manifest_sha256 = ref["sha256"]
        return verify_evidence.verify(self.args)

    def error_codes(self, report):
        return {error["code"] for item in report["artifacts"] for error in item["errors"]}

    def cli(self):
        argv = [sys.executable, str(SCRIPTS / "verify_evidence.py")]
        for key, value in vars(self.args).items():
            argv.extend(["--" + key.replace("_", "-"), value])
        return subprocess.run(argv, capture_output=True, check=False)

    def test_matching_integrity_does_not_claim_ci_or_authenticity(self):
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MATCH")
        self.assertEqual(report["authenticity"], "NOT_ESTABLISHED")
        self.assertEqual(report["ciOutcome"], "NOT_EVALUATED")
        self.assertEqual(report["artifacts"][0]["actualRef"], file_ref(self.file))
        self.assertEqual(report["artifacts"][0]["declared"], self.artifact)
        self.assertEqual(report["manifestRef"], file_ref(self.args.manifest))
        self.assertEqual(report["expectedScopeRef"], self.scope_ref)

    def test_missing_file_is_reported_without_repairing_manifest(self):
        self.artifact["path"] = "missing.txt"
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        self.assertIn("ARTIFACT_MISSING", self.error_codes(report))
        self.assertFalse((self.root / "missing.txt").exists())
        self.assertEqual(read_document(self.args.manifest)[0], self.manifest)

    def test_tampered_file_reports_hash_and_size_failures(self):
        self.file.write_bytes(b"tampered")
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        self.assertEqual(self.error_codes(report), {"HASH_MISMATCH", "SIZE_MISMATCH"})
        self.assertEqual(report["artifacts"][0]["declared"]["sha256"], sha256_bytes(self.raw))
        self.assertEqual(self.file.read_bytes(), b"tampered")

    def test_size_mismatch_is_independent_of_hash(self):
        self.artifact["bytes"] += 1
        report = self.run_verification()
        self.assertEqual(self.error_codes(report), {"SIZE_MISMATCH"})

    def test_stale_manifest_and_artifact_subjects_are_reported(self):
        self.manifest["subject"]["targetCommit"] = "c" * 40
        self.artifact["subject"]["attempt"] = 0
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        self.assertEqual(report["errors"][0]["code"], "SUBJECT_MISMATCH")
        self.assertIn("SUBJECT_MISMATCH", self.error_codes(report))

    def test_boolean_attempt_does_not_equal_integer_scope(self):
        self.artifact["subject"]["attempt"] = True
        report = self.run_verification()
        self.assertIn("SUBJECT_MISMATCH", self.error_codes(report))

    def test_duplicate_ids_and_paths_are_reported(self):
        self.manifest["artifacts"].append(copy.deepcopy(self.artifact))
        report = self.run_verification()
        self.assertEqual(self.error_codes(report), {"DUPLICATE_ID", "DUPLICATE_PATH"})

    def test_bad_artifact_does_not_hide_later_artifact_outcomes(self):
        self.manifest["artifacts"] = [copy.deepcopy(self.artifact), copy.deepcopy(self.artifact)]
        self.manifest["artifacts"][0]["path"] = "missing.txt"
        self.manifest["artifacts"][1]["id"] = "second-artifact"
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        self.assertEqual(report["artifacts"][0]["status"], "INTEGRITY_MISMATCH")
        self.assertEqual(report["artifacts"][1]["status"], "INTEGRITY_MATCH")

    def test_path_traversal_absolute_and_ambiguous_paths_are_rejected(self):
        paths = ("../outside.txt", "nested/../../outside.txt", "/outside.txt", "C:/outside.txt",
                 "nested\\outside.txt", "nested//file", "nested/./file", "file:stream", "con.txt", "file. ")
        self.manifest["artifacts"] = []
        for index, path in enumerate(paths):
            entry = copy.deepcopy(self.artifact)
            entry.update(id=f"test-{index}", path=path)
            self.manifest["artifacts"].append(entry)
        report = self.run_verification()
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        self.assertTrue(all(item["actualRef"] is None for item in report["artifacts"]))
        self.assertEqual(self.error_codes(report), {"PATH_ESCAPE"})

    def test_symlink_escape_is_rejected_where_supported(self):
        outside = self.directory / "outside.txt"
        outside.write_bytes(self.raw)
        link = self.root / "escape.txt"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest(f"Symlink creation unavailable: {exc}")
        self.artifact["path"] = link.name
        report = self.run_verification()
        self.assertIn("PATH_LINK", self.error_codes(report))
        self.assertIsNone(report["artifacts"][0]["actualRef"])

    def test_reparse_attribute_is_detected(self):
        class FakeStat:
            st_mode = 0
            st_file_attributes = 0x400
        with patch.object(Path, "lstat", return_value=FakeStat()):
            self.assertTrue(verify_evidence._linked(self.file))

    def test_wrong_input_pin_retains_raw_reference_as_tool_error(self):
        self.run_verification()
        self.args.manifest_sha256 = "0" * 64
        report = verify_evidence.verify(self.args)
        self.assertEqual(report["status"], "TOOL_ERROR")
        self.assertEqual(report["errors"][0]["code"], "HASH_MISMATCH")
        self.assertEqual(report["manifestRef"], file_ref(self.args.manifest))

    def test_malformed_manifest_json_is_tool_error_with_raw_reference(self):
        raw = b'{"subject":{},"subject":{}}'
        Path(self.args.manifest).write_bytes(raw)
        self.args.manifest_sha256 = sha256_bytes(raw)
        report = verify_evidence.verify(self.args)
        self.assertEqual(report["status"], "TOOL_ERROR")
        self.assertEqual(report["errors"][0]["code"], "JSON_DUPLICATE_KEY")
        self.assertEqual(report["manifestRef"]["sha256"], sha256_bytes(raw))

    def test_cli_writes_failure_report_and_refuses_overwrite(self):
        self.artifact["bytes"] += 1
        self.run_verification()
        first = self.cli()
        self.assertEqual(first.returncode, 1, first.stderr)
        before = Path(self.args.output).read_bytes()
        report = json_loads(before)
        self.assertEqual(report["status"], "INTEGRITY_MISMATCH")
        second = self.cli()
        self.assertEqual(second.returncode, 64, second.stderr)
        self.assertEqual(json_loads(second.stdout)["helperError"]["code"], "OUTPUT_EXISTS")
        self.assertEqual(Path(self.args.output).read_bytes(), before)

    def test_cli_usage_is_helper_error_and_help_remains_success(self):
        command = [sys.executable, str(SCRIPTS / "verify_evidence.py")]
        invalid = subprocess.run(command, capture_output=True, check=False)
        self.assertEqual(invalid.returncode, 64, invalid.stderr)
        self.assertEqual(json_loads(invalid.stdout)["helperError"]["code"], "USAGE")
        help_result = subprocess.run(command + ["--help"], capture_output=True, check=False)
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertIn(b"--manifest", help_result.stdout)


if __name__ == "__main__":
    unittest.main()
