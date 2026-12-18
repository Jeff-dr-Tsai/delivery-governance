"""Check local artifact integrity and scope binding, never authenticity or CI outcome.

CLI: --manifest PATH --manifest-sha256 HASH --root DIR --expected-scope PATH
--expected-scope-sha256 HASH --output NEW_PATH
Exit 0: integrity match; 1: integrity mismatch; 64: helper/tool failure.
These filesystem checks are not a hostile-process security boundary.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from typing import Any

from _common import HelperArgumentParser, ToolError, check, file_ref, json_bytes, read_document, write_new_json


_SCOPE = {"deliveryId", "repositoryId", "baselineCommit", "targetCommit", "attempt", "policyVersion"}
_ARTIFACT = {"id", "path", "sha256", "bytes", "subject", "kind", "producer"}
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_RESERVED = {"con", "prn", "aux", "nul"} | {f"{prefix}{i}" for prefix in ("com", "lpt") for i in range(1, 10)}


def _scope(value: Any) -> bool:
    return (isinstance(value, dict) and set(value) == _SCOPE
            and type(value["attempt"]) is int
            and all(isinstance(value[key], str) for key in _SCOPE - {"attempt"}))


def _issue(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}


def _linked(path: Path) -> bool:
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _local_path(root: Path, text: str) -> Path:
    check(isinstance(text, str) and bool(text), "PATH_FORMAT", "Artifact path must be a nonempty relative POSIX path")
    check("\\" not in text and ":" not in text and not any(ord(ch) < 32 for ch in text),
          "PATH_ESCAPE", "Backslashes, drive names, streams and control characters are not allowed")
    parts = text.split("/")
    check(not PurePosixPath(text).is_absolute() and all(part not in ("", ".", "..") for part in parts),
          "PATH_ESCAPE", "Absolute paths and traversal/noncanonical components are not allowed")
    check(all(not part.endswith((".", " ")) and part.split(".")[0].casefold() not in _RESERVED
              and not any(char in part for char in '<>"|?*') for part in parts),
          "PATH_ESCAPE", "Artifact path contains an ambiguous or reserved filename")
    candidate = root
    try:
        for part in parts:
            candidate = candidate / part
            check(not _linked(candidate), "PATH_LINK", "Symlinks, junctions and reparse points are not evidence files")
        resolved = candidate.resolve(strict=True)
        check(resolved.is_relative_to(root), "PATH_ESCAPE", "Artifact escapes the evidence root")
        check(stat.S_ISREG(resolved.stat().st_mode), "ARTIFACT_TYPE", "Artifact must be a regular file")
        return resolved
    except FileNotFoundError as exc:
        raise ToolError("ARTIFACT_MISSING", f"Artifact is missing: {text}") from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise ToolError("ARTIFACT_READ", f"Cannot inspect artifact {text}: {exc}") from exc


def verify(args: argparse.Namespace) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schemaVersion": "custom-delivery-governance/evidence-report/1",
        "status": "TOOL_ERROR",
        "authenticity": "NOT_ESTABLISHED",
        "ciOutcome": "NOT_EVALUATED",
        "expectedManifestSha256": args.manifest_sha256,
        "expectedScopeSha256": args.expected_scope_sha256,
        "manifestRef": None,
        "expectedScopeRef": None,
        "root": str(Path(args.root).absolute()),
        "subject": None,
        "errors": [],
        "artifacts": [],
    }
    try:
        # Retain raw file references even when parsing or a supplied pin fails.
        for field, path in (("manifestRef", args.manifest), ("expectedScopeRef", args.expected_scope)):
            try:
                report[field] = file_ref(path)
            except ToolError:
                pass
        manifest, _, report["manifestRef"] = read_document(args.manifest, args.manifest_sha256)
        expected, _, report["expectedScopeRef"] = read_document(args.expected_scope, args.expected_scope_sha256)
        check(_scope(expected), "EXPECTED_SCOPE_FORMAT", "Expected scope must contain exactly the six scope fields")
        report["subject"] = expected
        check(isinstance(manifest, dict) and set(manifest) == {"schemaVersion", "subject", "artifacts"}
              and manifest.get("schemaVersion") == "custom-delivery-governance/evidence/1"
              and isinstance(manifest.get("artifacts"), list),
              "MANIFEST_FORMAT", "Unsupported evidence manifest structure")
        check(_scope(manifest["subject"]), "MANIFEST_SCOPE_FORMAT", "Manifest subject must contain exactly the six scope fields")
        if manifest["subject"] != expected:
            report["errors"].append(_issue("SUBJECT_MISMATCH", "Manifest subject differs from the expected scope"))

        root = Path(args.root).absolute()
        check(root.is_dir(), "ROOT_FORMAT", "Evidence root must be an existing directory")
        check(not _linked(root), "ROOT_LINK", "Evidence root must not be a symlink, junction or reparse point")
        root = root.resolve(strict=True)
        report["root"] = str(root)
        seen_ids: set[str] = set()
        seen_paths: set[str] = set()
        for index, artifact in enumerate(manifest["artifacts"]):
            outcome: dict[str, Any] = {"index": index, "declared": artifact, "actualRef": None, "errors": []}
            report["artifacts"].append(outcome)
            errors = outcome["errors"]
            try:
                check(isinstance(artifact, dict) and _ARTIFACT <= set(artifact)
                      and set(artifact) <= _ARTIFACT | {"sourceUri", "notes"},
                      "ARTIFACT_FORMAT", "Artifact fields do not match the evidence manifest schema")
                check(all(isinstance(artifact[key], str) and bool(artifact[key].strip())
                          for key in ("id", "path", "kind", "producer")),
                      "ARTIFACT_FORMAT", "Artifact id, path, kind and producer must be nonblank strings")
                check(all(isinstance(artifact[key], str) for key in ("sourceUri", "notes") if key in artifact),
                      "ARTIFACT_FORMAT", "Optional sourceUri and notes must be strings")
                check(isinstance(artifact["sha256"], str) and _SHA256.fullmatch(artifact["sha256"]) is not None
                      and type(artifact["bytes"]) is int and artifact["bytes"] >= 0,
                      "ARTIFACT_FORMAT", "Artifact SHA-256 must be lowercase and byte size must be a natural integer")
                if artifact["id"] in seen_ids:
                    errors.append(_issue("DUPLICATE_ID", "Artifact id occurs more than once"))
                seen_ids.add(artifact["id"])
                key = artifact["path"].casefold() if os.name == "nt" else artifact["path"]
                if key in seen_paths:
                    errors.append(_issue("DUPLICATE_PATH", "Artifact path occurs more than once"))
                seen_paths.add(key)
                if not _scope(artifact["subject"]) or artifact["subject"] != expected:
                    errors.append(_issue("SUBJECT_MISMATCH", "Artifact subject differs from the expected six-field scope"))
                actual = file_ref(_local_path(root, artifact["path"]))
                outcome["actualRef"] = actual
                if actual["sha256"] != artifact["sha256"]:
                    errors.append(_issue("HASH_MISMATCH", "Artifact SHA-256 differs from the manifest"))
                if actual["bytes"] != artifact["bytes"]:
                    errors.append(_issue("SIZE_MISMATCH", "Artifact byte size differs from the manifest"))
            except ToolError as exc:
                errors.append(_issue(exc.code, str(exc)))
            outcome["status"] = "INTEGRITY_MISMATCH" if errors else "INTEGRITY_MATCH"
        failed = bool(report["errors"]) or any(item["errors"] for item in report["artifacts"])
        report["status"] = "INTEGRITY_MISMATCH" if failed else "INTEGRITY_MATCH"
    except ToolError as exc:
        report["errors"].append(_issue(exc.code, str(exc)))
    except (OSError, ValueError, RuntimeError) as exc:
        report["errors"].append(_issue("FILE_ACCESS", str(exc)))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = HelperArgumentParser(description=__doc__)
    for option in ("manifest", "manifest-sha256", "root", "expected-scope", "expected-scope-sha256", "output"):
        parser.add_argument("--" + option, required=True)
    try:
        args = parser.parse_args(argv)
        report = verify(args)
        ref = write_new_json(args.output, report)
        result = {"status": report["status"], "reportRef": ref,
                  "authenticity": report["authenticity"], "ciOutcome": report["ciOutcome"]}
        code = {"INTEGRITY_MATCH": 0, "INTEGRITY_MISMATCH": 1, "TOOL_ERROR": 64}[report["status"]]
    except ToolError as exc:
        result = {"helperError": {"code": exc.code, "message": str(exc)}}
        code = 64
    sys.stdout.buffer.write(json_bytes(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
