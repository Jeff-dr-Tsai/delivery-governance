# Verify evidence

Gather the original bytes, byte count, SHA-256, run ID, producer, tool version, tested scope, command, numeric exit status, and output streams as applicable. Reassemble chunks only when their order and completeness are known. Mark screenshots, summaries, or truncated logs as incomplete when the original artifact is required.

Keep derived summaries and redactions separate. Preserve raw bytes before any line-ending conversion, decoding, or editing. For independent acceptance, use the operator's trusted tools outside the candidate. Do not rely on a candidate's own verifier or hooks to establish its trustworthiness.

## Build a local evidence manifest

The manifest is separate from the Lean request. Use the following fields.

| Object | Fields |
|---|---|
| Manifest | `schemaVersion="custom-delivery-governance/evidence/1"`, `subject`, `artifacts` |
| Subject | Exact six-field scope from the [current replay](event-protocol.md) |
| Each artifact | `id`, `path`, `sha256`, `bytes`, `subject`, `kind`, `producer` |
| Optional artifact fields | `sourceUri`, `notes` |

Use a distinct ID and a relative POSIX path for each file under the evidence root. Exclude links, junctions, traversal, and ambiguous paths. Record each artifact's actual declared subject. Never relabel an old artifact with today's scope.

Save the current non-null `summary.currentScope` in a separate file. Obtain the manifest and scope pins from the trusted workflow. Substitute actual paths and digests in this command. The output parent must exist.

```text
python -B scripts/verify_evidence.py --manifest MANIFEST_JSON --manifest-sha256 MANIFEST_SHA256 --root ARTIFACT_DIRECTORY --expected-scope SCOPE_JSON --expected-scope-sha256 SCOPE_SHA256 --output NEW_REPORT_JSON
```

The helper compares the listed artifacts and subjects. Exit 0 means `INTEGRITY_MATCH`, exit 1 means `INTEGRITY_MISMATCH`, and exit 64 indicates a helper error. Inspect the report for missing files, changed bytes, or stale subjects. Preserve the report and any diagnostic. Do not change expected hashes to match unexpected files.

An integrity match alone says nothing about whether all required artifacts were listed, tests passed, or the producer was authentic. Check for missing required evidence separately. Keep `authenticity=NOT_ESTABLISHED` and `ciOutcome=NOT_EVALUATED` in the helper result.

## Connect evidence to events

Use the CI producer's authenticated result, stream, invocation ID, ordinal, and tested scope. The authorized reporting service may differ from the stream issuer. Preserve both identities. A CI result is an external assertion. Lean checks the reported event against the policy.

Use a durable artifact reference for `evidenceRef`. Approval requires the exact review and CI keys from replay. A URL, matching hash, or agent summary cannot substitute for these keys or authorize a `PassCI` or `PassReview` event.
