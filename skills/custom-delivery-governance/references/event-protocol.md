# Assemble and replay events

Use `schemaVersion="delivery-governance/0.3"` and `mode="model"` for every Lean request. The other three top-level keys are `policy`, `initial`, and `events`. Keep skill modes, reports, snapshots, and controller metadata outside this JSON.

## Read the current state

Replay the complete accepted history before proposing an event. Use `summary.revision` for the next event's `expectedRevision`. It starts at zero. Read `summary.currentScope` and the active evidence keys from the actual replay. A new delivery has no scope before submission.

Each event has exactly `eventId`, `deliveryId`, `actorId`, `expectedRevision`, and `payload`. Obtain the event ID and authenticated actor from the operator or controller. Preserve identifier case and whitespace exactly. Commit IDs use the full lowercase hexadecimal value for the policy's Git object format.

A scope contains exactly `deliveryId`, `repositoryId`, `baselineCommit`, `targetCommit`, `attempt`, and `policyVersion`.

| `payload.type` | Other payload fields |
|---|---|
| `Submit` | `newTarget` |
| `Resubmit` | `expectedOldScope`, `newTarget` |
| `StartReview` | `scope` |
| `RecordFinding` | `scope`, `finding={findingId,severity,description}` |
| `ResolveFinding` | `scope`, `findingId`, `evidenceRef` |
| `PassReview` | `scope`, `reviewId`, `evidenceRef` |
| `RejectReview` | `scope`, `reviewId`, `reason` |
| `PassCI` | `scope`, `stream={issuerId,pipelineId}`, `invocationId`, `runOrdinal`, `evidenceRef` |
| `FailCI` | Same fields as `PassCI` |
| `Approve` | `scope`, `approvalId`, `reviewRef={reviewerId,reviewId}`, `ciRef={stream,invocationId}` |
| `RevokeApproval` | `scope`, `approvalRef={approverId,approvalId}`, `reason` |
| `Merge` | `scope`, `approvalRef={approverId,approvalId}` |

Use severity `P0` through `P3`. The nested `ciRef.stream` uses the same stream fields as CI events. Leave finding provenance, CI `reportedBy`, and audit sequences to the engine.

## Run the helpers

The commands below are argument templates. Substitute real file paths and lowercase SHA-256 values. Use a pre-existing work directory outside this skill. Supply the original initial object and accepted event array. For a history-only replay omit both optional append arguments. When proposing a change, keep the proposed events in a separate array.

```text
python -B scripts/prepare_request.py --trust-config CONFIG --trust-config-sha256 CONFIG_SHA256 --initial INITIAL_JSON --initial-sha256 INITIAL_SHA256 --history HISTORY_JSON --history-sha256 HISTORY_SHA256 --append CANDIDATES_JSON --append-sha256 CANDIDATES_SHA256 --output NEW_REQUEST_JSON
```

Check the returned `requestRef` and preserve the adjacent `<output>.manifest.json`. The status `PREPARED_NOT_VALIDATED` means the helper assembled the inputs. Verify their origin and confirm the prepared request hash before passing it to the engine.

```text
python -B scripts/invoke_engine.py --trust-config CONFIG --trust-config-sha256 CONFIG_SHA256 --request NEW_REQUEST_JSON --request-sha256 REQUEST_SHA256 --output-dir NEW_RUN_DIRECTORY --command replay
```

The invocation directory must be new. Preserve `invocation.json`, the copied request, and the raw `engine.stdout.txt` and `engine.stderr.txt` when available. The wrapper records `runnerExitCode` and observations. It never issues an authoritative receipt. Use `validate` for a summary when no full state is needed.

## Interpret the result

| Exit | Meaning |
|---|---|
| 0 | Engine accepted the history and checked its invariants |
| 1 | Engine rejected a governance event |
| 2 | CLI, input, decoding, policy, or initialization error |
| 3 | Internal engine failure |
| 64 | Helper error. Report the diagnostic without inventing an engine decision. |
| 124 | Helper timed out. Retain partial output and report the interruption. |

Only `ENGINE_RESULT` carries a decision. On `REJECT`, inspect the original `errorCode`, zero-based `failedEventIndex`, `eventId`, and `acceptedEventCount`. Both `summary` and `state` are null. The CLI decodes all events before replay, so a malformed late payload can produce a count of zero. Never persist a prefix based on this count.

On `ACCEPT`, inspect `summary.phase` and `summary.canMerge` separately. Obtain confirmation that the controller saved any new event against the expected revision before treating it as authoritative. On a conflict, preserve the rejected request, fetch current history, and replay again. Never silently edit and resubmit a human approval.

The helpers accept UTF-8 JSON up to 16 MiB and 128 nesting levels. They reject duplicate keys and unsupported values. A helper limit is an execution issue. Report it separately from model decisions.
