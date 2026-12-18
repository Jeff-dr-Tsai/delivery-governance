# CLI and JSON contract

The v0.3.0 CLI reads one JSON request from a file or standard input. It writes one JSON decision to standard output and diagnostics to standard error. Run these commands from the repository root with the [pinned toolchain](toolchain.md).

```sh
lake exe delivery-governance validate --input examples/direct.json
lake exe delivery-governance replay --input examples/revalidation.json
lake exe delivery-governance replay --input -
```

For the last command, supply a complete JSON document on standard input and close the stream. `demo direct` and `demo revalidation` use examples embedded at build time. All commands use the same [evaluation path](../Main.lean). The CLI reads the supplied history without writing it back or contacting a Git service.

## Request fields

The [request schema](../contracts/delivery.schema.json) requires exactly these five fields.

| Field | Content |
| --- | --- |
| `schemaVersion` | `"delivery-governance/0.3"` |
| `mode` | `"model"` |
| `policy` | Policy version, Git object format, actor registry, required CI stream and the reviewer/approver separation flag. |
| `initial` | `deliveryId`, `repositoryId`, `developerId` and `modelBaselineCommit`. |
| `events` | An ordered array of [event envelopes](../contracts/event.schema.json), each containing `eventId`, `deliveryId`, `actorId`, `expectedRevision` and `payload`. |

`payload.type` selects one of the [twelve events](model.md). The first event expects revision 0. Use the previous successful response's `summary.revision` and `summary.currentScope` to prepare subsequent events. The engine reconstructs the state from the input each time. It accepts no state snapshot.

[Shared field definitions](../contracts/review.schema.json) use exact spelling and casing. Identifiers must contain a non-whitespace character and exclude Unicode C0 and C1 controls. The engine preserves whitespace and case. Descriptions, reasons and evidence references require nonblank content. Commit IDs use lowercase hexadecimal with exactly 40 digits for `sha1` or 64 for `sha256`. JSON natural numbers are decoded without conversion to floating point.

The [four schemas](../contracts/) use JSON Schema 2020-12 and an offline registry. Their `delivery-governance.example` IDs are local resolution keys. The schemas enforce structure and local field constraints. Lean checks cross-field agreement, role assignments, actor references, evidence and state transitions. A request can pass schema validation and still fail initialization or replay.

## Evidence identity

| Evidence | Key |
| --- | --- |
| Review | `{reviewerId, reviewId}` |
| CI | `{stream, invocationId}` where `stream` is `{issuerId, pipelineId}` |
| Approval | `{approverId, approvalId}` |

These keys identify events within a delivery. Changing an envelope's `eventId` does not make a used key fresh. `PassCI` and `FailCI` share the same key space. The engine derives `reportedBy` from the CI envelope's `actorId`, which can differ from the [stream issuer](role-policy.md). The caller cannot inject that output field.

## Decisions and exit status

| Exit | Decision | Interpretation |
| --- | --- | --- |
| 0 | `ACCEPT` | Initialization, replay and the final invariant check succeeded. Consult `summary.canMerge` separately. |
| 1 | `REJECT` | An event violated a rule. Inspect `errorCode`, `eventId` and the zero-based `failedEventIndex`. |
| 2 | `REJECT` | Arguments, input reading, JSON decoding or initialization failed. |
| 3 | `REJECT` | The engine encountered an internal error or an invariant failure. Preserve the inputs and outputs for investigation. |

The [decision schema](../contracts/decision.schema.json) defines the complete response. On success, `replay` includes the full state and audit trail. `validate` returns the same summary with `state: null`. A rejection always returns null state and summary. `acceptedEventCount` on a replay error counts the valid prefix for diagnosis. It does not commit those events.

The parser rejects duplicate keys, including escaped equivalents, with `invalidJson`. The decoder processes the whole request before replay begins. A malformed last event can therefore produce exit 2 and an accepted count of zero even when earlier events are valid.

The [contract generator](../scripts/generate_contracts.py) writes fixture inputs, expected assertions and matching typed Lean examples. The [contract tests](../scripts/test_contracts.py) compare the compiled CLI's observed decisions, exit codes, schemas, event positions and evidence with those assertions.
