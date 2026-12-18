# Threat model

Two decisions need separate protection. The first concerns whether a delivery history satisfies its policy. The second concerns whether a particular build of this engine deserves trust. Both depend on external controls.

## Delivery history

| Failure | Model response or check | External dependency |
| --- | --- | --- |
| A new attempt reuses an old review, CI result or resolution. | Check all six scope fields. Resubmission clears active evidence and advances the attempt. | Bind artifact bytes to the reviewed commit and attempt. |
| A sender changes an event ID and reuses the same evidence. | Track event IDs and typed evidence keys independently across attempts. | Issue stable review, approval and CI identities. |
| A late CI pass overwrites a newer failure. | Require the configured stream, a fresh invocation ID and a strictly increasing ordinal. | A trusted producer assigns ordinals and submits terminal events. |
| A developer approves their own work using another assigned role. | Exclude the fixed developer from review and approval. Require a human approver. | Enforce the identity mapping and prevent impersonation. |
| A controller merges after another CI run has superseded the approved result. | Clear the approval on every accepted terminal result, including a new pass. | Deliver results promptly and check freshness before merging. |
| A resolution silently changes a finding. | Keep original metadata, append resolutions and check the current scope. | Review the substance of the fix and preserve the evidence. |
| A caller supplies a fabricated final state. | The CLI accepts only the policy, initial data and events in its versioned request. Replay must start at initialization. | Protect the history itself against deletion, substitution and truncation. |
| A merge changes the model baseline and obscures what was reviewed. | Freeze the original scope and record the exact evidence keys at merge. | Preserve the Git service's confirmation and actual landed commit. |

## Verification of the engine

| Failure | Control | Evidence to inspect |
| --- | --- | --- |
| A proof introduces an unapproved assumption. | Fail compilation on warnings and audit transitive axiom dependencies. | [Proof auditor](../Tools/ProofAudit.lean) and per-run proof report. |
| A theorem or definition is weakened while its name is retained. | Check theorem types, independently review the protected source inventory and run mutation tests. | [SpecLock](../DeliveryGovernance/Formal/SpecLock.lean), adopted baseline and mutation results. |
| The CLI takes a different path from the proven reducer. | Use a common evaluation path for the commands and compare results against contract fixtures. | [CLI](../Main.lean), [fixture manifest](../fixtures/manifest.json) and integration report. |
| The candidate skips its own source comparison. | An independently pinned external launcher verifies candidate and runtime contents before starting the verifier. | [Launcher](../scripts/trusted_launcher.py), bootstrap checks and receipt. |
| Cached files or a replacement helper run during verification. | Use a fresh snapshot, an isolated Python entry, a fresh cache location and pinned helper bytes. | [Runner entry](../scripts/runner_entry.py) and [launcher control tests](../scripts/test_trusted_launcher.py). |
| Later checks overwrite an earlier result. | Use separate report paths for each run and the mutation baseline. Check the integration report digest again. | [Report retention tests](../scripts/test_report_retention.py) and per-run evidence inventory. |

These controls assume a trustworthy operator, operating system and toolchain. The engine cannot prevent someone with direct repository privileges from bypassing it. Restrict actual merge access and record the operation in the external service. Synthetic control tests exercise specific failure paths. Inspect the actual run's results before claiming coverage for a deployment.

See [trust boundaries](trust-boundary.md) and [external verification](trusted-verification.md).
