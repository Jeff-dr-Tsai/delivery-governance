"""Read operator-pinned configuration; these checks are not an authentication service."""
from pathlib import Path
import re

from _common import ToolError, check, read_document, sha256_file, file_ref

SKILL_ROOT = Path(__file__).resolve().parents[1]


def _sha(value, label):
    check(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
          "TRUST_FORMAT", f"{label} must be a lowercase SHA-256 digest")
    return value


def _path(value, label):
    try:
        check(isinstance(value, str) and bool(value) and Path(value).is_absolute(),
              "TRUST_PATH", f"{label} must be an absolute path on this execution host")
        raw = Path(value)
        check(not raw.is_symlink() and not (hasattr(raw, "is_junction") and raw.is_junction()),
              "TRUST_PATH", f"{label} cannot be a symbolic link or junction")
        return raw.resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        raise ToolError("TRUST_PATH", f"Cannot resolve {label}: {exc}") from exc


def _external(path, repository, label):
    check(not path.is_relative_to(SKILL_ROOT) and not path.is_relative_to(repository),
          "TRUST_LOCATION", f"{label} must be outside the Skill and governed repository/export")


def load_trust(config_path, expected_sha256, *, check_engine=False):
    config_path = _path(str(Path(config_path).absolute()), "trust config")
    check(not config_path.is_relative_to(SKILL_ROOT), "TRUST_LOCATION", "Skill templates are not adopted configuration")
    config, _, config_ref = read_document(config_path, _sha(expected_sha256, "config pin"))
    check(isinstance(config, dict) and config.get("schemaVersion") == "custom-delivery-governance/trust/1",
          "TRUST_FORMAT", "Unknown trust configuration format")
    check(config.get("status") == "ADOPTED" and isinstance(config.get("adoptedBy"), str)
          and bool(config["adoptedBy"].strip()), "TRUST_NOT_ADOPTED", "Operator adoption is required")
    check(type(config.get("testOnly")) is bool, "TRUST_FORMAT", "testOnly must be an explicit boolean")
    repository = config.get("repository")
    check(isinstance(repository, dict) and isinstance(repository.get("id"), str) and bool(repository["id"].strip()),
          "TRUST_FORMAT", "repository.id is required")
    repository_root = _path(repository.get("root"), "repository root")
    check(repository_root.is_dir(), "TRUST_PATH", "Governed repository/export directory does not exist")
    _external(config_path, repository_root, "trust config")
    policy_pin = config.get("policy")
    check(isinstance(policy_pin, dict), "TRUST_FORMAT", "Policy reference is required")
    policy_path = _path(policy_pin.get("path"), "policy")
    _external(policy_path, repository_root, "policy")
    policy, _, policy_ref = read_document(policy_path, _sha(policy_pin.get("sha256"), "policy pin"))
    check(isinstance(policy, dict), "TRUST_FORMAT", "Policy must be a JSON object; Lean validates its governance rules")
    engine = config.get("engine")
    check(isinstance(engine, dict), "TRUST_FORMAT", "Engine reference is required")
    required = {"path", "sha256", "programCommit", "sourceArtifactDigest"}
    check(required <= set(engine) and set(engine) <= required | {"acceptanceReceipt"},
          "TRUST_FORMAT", "Engine configuration supports a fixed executable, not arbitrary command prefixes")
    engine_path = _path(engine["path"], "engine")
    _external(engine_path, repository_root, "engine")
    engine_sha = _sha(engine["sha256"], "engine pin")
    _sha(engine["sourceArtifactDigest"], "engine source digest")
    check(isinstance(engine["programCommit"], str) and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", engine["programCommit"]),
          "TRUST_FORMAT", "Engine programCommit must identify a full fixed Git object")
    limits = config.get("limits")
    check(isinstance(limits, dict) and type(limits.get("timeoutSeconds")) is int
          and 1 <= limits["timeoutSeconds"] <= 3600, "TRUST_FORMAT", "timeoutSeconds must be an integer from 1 to 3600")
    result = {"config": config, "configRef": config_ref, "policy": policy, "policyRef": policy_ref,
              "enginePath": engine_path, "engineSha256": engine_sha,
              "repositoryRoot": repository_root, "testOnly": config["testOnly"]}
    if check_engine:
        check(engine_path.is_file(), "ENGINE_PIN_MISMATCH", "Engine executable does not exist")
        result["engineRef"] = file_ref(engine_path)
        check(result["engineRef"]["sha256"] == engine_sha,
              "ENGINE_PIN_MISMATCH", "Engine executable differs from the operator pin")
        receipt_pin = engine.get("acceptanceReceipt")
        check(config["testOnly"] or isinstance(receipt_pin, dict), "ENGINE_PROVENANCE",
              "Production invocation requires the adopted engine's external acceptance receipt")
        if receipt_pin is not None:
            check(isinstance(receipt_pin, dict), "TRUST_FORMAT", "Invalid engine acceptance receipt reference")
            path = _path(receipt_pin.get("path"), "engine acceptance receipt")
            _external(path, repository_root, "engine acceptance receipt")
            receipt, _, ref = read_document(path, _sha(receipt_pin.get("sha256"), "receipt pin"))
            check(isinstance(receipt, dict) and receipt.get("status") == "PASS"
                  and receipt.get("deliveryStatus") == "READY_FOR_REVIEW" and receipt.get("testOnly") is False
                  and receipt.get("sourceArtifactDigest") == engine["sourceArtifactDigest"],
                  "ENGINE_PROVENANCE", "Acceptance receipt does not cover the declared engine source")
            result["engineAcceptanceReceiptRef"] = ref
    return result


def unchanged(trust):
    """Detect accidental pin drift; not a substitute for trusted runtime ownership."""
    for ref in (trust["configRef"], trust["policyRef"], trust.get("engineRef"), trust.get("engineAcceptanceReceiptRef")):
        if ref is not None:
            check(sha256_file(ref["path"]) == ref["sha256"], "TRUST_CHANGED", "Pinned input changed during invocation")
