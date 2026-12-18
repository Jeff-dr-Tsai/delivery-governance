"""Bounded, lossless JSON and exclusive artifact I/O; not an authentication boundary."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any


MAX_JSON_BYTES = 16 * 1024 * 1024
MAX_JSON_DEPTH = 128
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class ToolError(Exception):
    """A helper failure, never a governance-engine decision."""

    def __init__(self, code: str, message: str):
        # Untrusted keys/paths can be very long; diagnostics must remain serializable.
        super().__init__(message if len(message) <= 4096 else message[:4096] + " [truncated]")
        self.code = code


class HelperArgumentParser(argparse.ArgumentParser):
    """Keep helper usage errors distinct from engine exit codes; --help remains 0."""

    def error(self, message: str) -> None:
        raise ToolError("USAGE", message)


def check(condition: bool, code: str, message: str) -> None:
    if not condition:
        raise ToolError(code, message)


@dataclass(frozen=True)
class RawNumber:
    """Preserve a JSON decimal/exponent token without conversion to binary float."""

    token: str

    def __post_init__(self) -> None:
        check(isinstance(self.token, str) and _NUMBER.fullmatch(self.token) is not None,
              "JSON_NUMBER", "Invalid raw JSON number token")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _hash_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as source:
            while block := source.read(1024 * 1024):
                digest.update(block)
                size += len(block)
    except (OSError, ValueError) as exc:
        raise ToolError("FILE_READ", f"Cannot read {path}: {exc}") from exc
    return digest.hexdigest(), size


def sha256_file(path: str | Path) -> str:
    return _hash_file(Path(path))[0]


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        check(key not in result, "JSON_DUPLICATE_KEY", f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result


def _constant(token: str) -> Any:
    raise ToolError("JSON_NONFINITE", f"Non-finite JSON token: {token}")


def _integer(token: str) -> int | RawNumber:
    # Preserve the signed-zero spelling for the engine; ordinary naturals stay ints.
    return RawNumber(token) if token == "-0" else int(token)


def _check_depth(value: Any, depth: int = 0) -> None:
    check(depth <= MAX_JSON_DEPTH, "JSON_DEPTH", "JSON nesting exceeds the supported limit")
    if isinstance(value, dict):
        for item in value.values():
            _check_depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _check_depth(item, depth + 1)


def json_loads(raw: bytes) -> Any:
    check(isinstance(raw, bytes), "JSON_INPUT", "JSON input must be bytes")
    check(len(raw) <= MAX_JSON_BYTES, "JSON_SIZE", "JSON input exceeds 16 MiB")
    try:
        value = json.loads(raw.decode("utf-8", errors="strict"),
                           object_pairs_hook=_pairs, parse_int=_integer,
                           parse_float=RawNumber, parse_constant=_constant)
        _check_depth(value)
        return value
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ToolError("JSON_INVALID", f"Unsupported or invalid UTF-8 JSON: {exc}") from exc


def json_bytes(value: Any) -> bytes:
    """Serialize supported JSON values losslessly; floats are deliberately unsupported."""
    chunks: list[bytes] = []
    size = 0
    active: set[int] = set()

    def emit(text: str) -> None:
        nonlocal size
        raw = text.encode("utf-8")
        size += len(raw)
        check(size <= MAX_JSON_BYTES, "JSON_SIZE", "JSON output exceeds 16 MiB")
        chunks.append(raw)

    def encode(item: Any, depth: int) -> None:
        check(depth <= MAX_JSON_DEPTH, "JSON_DEPTH", "JSON nesting exceeds the supported limit")
        if item is None:
            emit("null")
        elif type(item) is bool:
            emit("true" if item else "false")
        elif type(item) is int:
            emit(str(item))
        elif isinstance(item, RawNumber):
            emit(item.token)
        elif isinstance(item, str):
            emit(json.dumps(item, ensure_ascii=True))
        elif isinstance(item, (dict, list)):
            check(id(item) not in active, "JSON_CYCLE", "JSON values must not contain cycles")
            active.add(id(item))
            if isinstance(item, dict):
                emit("{")
                for index, (key, nested) in enumerate(item.items()):
                    check(isinstance(key, str), "JSON_KEY", "JSON object keys must be strings")
                    if index:
                        emit(",")
                    emit(json.dumps(key, ensure_ascii=True))
                    emit(":")
                    encode(nested, depth + 1)
                emit("}")
            else:
                emit("[")
                for index, nested in enumerate(item):
                    if index:
                        emit(",")
                    encode(nested, depth + 1)
                emit("]")
            active.remove(id(item))
        else:
            raise ToolError("JSON_TYPE", f"Unsupported JSON value type: {type(item).__name__}")

    try:
        encode(value, 0)
        emit("\n")
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ToolError("JSON_INVALID", f"Cannot serialize JSON: {exc}") from exc
    return b"".join(chunks)


def _absolute(path: str | Path, *, strict: bool = True) -> Path:
    try:
        return Path(path).resolve(strict=strict)
    except (OSError, ValueError, RuntimeError) as exc:
        raise ToolError("FILE_PATH", f"Cannot resolve {path}: {exc}") from exc


def _ref(path: Path, raw: bytes) -> dict[str, Any]:
    return {"path": str(path), "sha256": sha256_bytes(raw), "bytes": len(raw)}


def read_document(path: str | Path, expected_sha256: str | None = None) -> tuple[Any, bytes, dict[str, Any]]:
    resolved = _absolute(path)
    if expected_sha256 is not None:
        check(isinstance(expected_sha256, str) and _SHA256.fullmatch(expected_sha256) is not None,
              "SHA256_FORMAT", "Expected SHA-256 must be 64 lowercase hexadecimal characters")
    try:
        with resolved.open("rb") as source:
            raw = source.read(MAX_JSON_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise ToolError("FILE_READ", f"Cannot read {resolved}: {exc}") from exc
    check(len(raw) <= MAX_JSON_BYTES, "JSON_SIZE", f"JSON input exceeds 16 MiB: {resolved}")
    ref = _ref(resolved, raw)
    if expected_sha256 is not None:
        check(ref["sha256"] == expected_sha256, "HASH_MISMATCH", f"SHA-256 mismatch: {resolved}")
    return json_loads(raw), raw, ref


def file_ref(path: str | Path) -> dict[str, Any]:
    resolved = _absolute(path)
    digest, size = _hash_file(resolved)
    return {"path": str(resolved), "sha256": digest, "bytes": size}


def write_new_bytes(path: str | Path, raw: bytes) -> dict[str, Any]:
    """Create exclusively in an existing directory; retain failed/partial outputs."""
    check(isinstance(raw, bytes), "OUTPUT_TYPE", "Output must be bytes")
    # Do not resolve the final component: even a dangling symlink must count as existing.
    target = Path(path)
    target = _absolute(target.parent) / target.name
    try:
        # Windows exclusive creation can follow a dangling link to a missing target.
        # Refuse every existing entry before open; this is not a hostile-race boundary.
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        else:
            raise ToolError("OUTPUT_EXISTS", f"Refusing to overwrite output: {target}")
        with target.open("xb") as output:
            output.write(raw)
            output.flush()
    except FileExistsError as exc:
        raise ToolError("OUTPUT_EXISTS", f"Refusing to overwrite output: {target}") from exc
    except (OSError, ValueError) as exc:
        raise ToolError("FILE_WRITE", f"Cannot create output {target}; any partial file is retained: {exc}") from exc
    return _ref(target, raw)


def write_new_json(path: str | Path, value: Any) -> dict[str, Any]:
    return write_new_bytes(path, json_bytes(value))
