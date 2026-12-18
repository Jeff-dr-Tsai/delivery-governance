"""Assemble pinned inputs without validation or repair.

CLI: --trust-config PATH --trust-config-sha256 HASH --initial PATH
--initial-sha256 HASH --history PATH --history-sha256 HASH
[--append PATH --append-sha256 HASH] --output NEW_PATH
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from _common import HelperArgumentParser, ToolError, check, json_bytes, read_document, write_new_json
from _trust import load_trust


def prepare(args: argparse.Namespace) -> dict:
    check(bool(args.append) == bool(args.append_sha256), "APPEND_PIN",
          "--append and --append-sha256 must be supplied together")
    output = Path(args.output)
    sidecar = Path(str(output) + ".manifest.json")
    for path in (output, sidecar):
        check(not path.exists() and not path.is_symlink(), "OUTPUT_EXISTS",
              f"Refusing to overwrite output: {path}")

    trust = load_trust(args.trust_config, args.trust_config_sha256)
    initial, _, initial_ref = read_document(args.initial, args.initial_sha256)
    history, _, history_ref = read_document(args.history, args.history_sha256)
    check(isinstance(initial, dict), "INITIAL_FORMAT", "Initial input must be an object")
    check(initial.get("repositoryId") == trust["config"]["repository"]["id"],
          "REPOSITORY_BINDING", "Initial repositoryId differs from the adopted external project binding")
    check(isinstance(history, list), "HISTORY_FORMAT", "History must be a JSON array")
    proposed = []
    append_ref = None
    if args.append:
        proposed, _, append_ref = read_document(args.append, args.append_sha256)
        check(isinstance(proposed, list), "APPEND_FORMAT", "Append input must be a JSON array")

    # Schema and event legality belong to the pinned engine, including unknown fields.
    request = {"schemaVersion": "delivery-governance/0.3", "mode": "model",
               "policy": trust["policy"], "initial": initial, "events": history + proposed}
    request_ref = write_new_json(output, request)
    manifest = {
        "schemaVersion": "custom-delivery-governance/preparation/1",
        "status": "PREPARED_NOT_VALIDATED",
        "testOnly": trust["testOnly"],
        "trustConfigRef": trust["configRef"],
        "policyRef": trust["policyRef"],
        "initialRef": initial_ref,
        "historyRef": history_ref,
        "appendRef": append_ref,
        "historyEventCount": len(history),
        "proposedEventCount": len(proposed),
        "requestRef": request_ref,
    }
    manifest_ref = write_new_json(sidecar, manifest)
    return {"status": manifest["status"], "requestRef": request_ref, "manifestRef": manifest_ref}


def main(argv: list[str] | None = None) -> int:
    parser = HelperArgumentParser(description=__doc__)
    for option in ("trust-config", "trust-config-sha256", "initial", "initial-sha256",
                   "history", "history-sha256", "output"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--append")
    parser.add_argument("--append-sha256")
    try:
        args = parser.parse_args(argv)
        result = prepare(args)
        code = 0
    except ToolError as exc:
        result = {"helperError": {"code": exc.code, "message": str(exc)}}
        code = 64
    sys.stdout.buffer.write(json_bytes(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
