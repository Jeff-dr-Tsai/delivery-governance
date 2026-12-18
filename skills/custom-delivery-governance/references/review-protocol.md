# Review and revalidation

## Coordinate reviewers

First [replay](event-protocol.md) the accepted history. Pin the target commit, source digest, current scope, and revision. Give each authorized reviewer the same identified source, review question, permitted access, and expected evidence.

For example, **AI-agent-1** can inspect the code change and **AI-agent-2** can independently match CI artifacts to the commit. These are task labels. Only the external identity mapping establishes who may act as a registered reviewer. Neither label grants authority to approve. Do not count multiple agent responses as a voting quorum.

When the environment has no delegation mechanism, record what you checked yourself and which independent checks remain open. Use the [adapter guidance](mcp-adapters.md) before sending any material to another system.

## Record findings and review decisions

- For each finding, preserve its ID, severity, file and line, trigger, impact, supporting evidence, and a way to verify the fix. Mark untested hypotheses explicitly.
- Propose `RecordFinding` only for an authorized report. Keep detailed review material outside the strict event payload. Preserve the original finding even after a fix.
- Ask a qualified reviewer who is independent of the developer to inspect the current fix and supply an accessible evidence reference. A developer's claim alone cannot establish a resolution.
- Use the actual review issuer for `PassReview` or `RejectReview`. Other reviewers' notes remain artifacts unless separately recorded as authorized events. Let Lean determine which findings block progress.

## Revalidate after changes

1. Keep rejected submissions, earlier reports, findings, and prior resolutions. Get the current old scope from replay and the actual target from Git.
2. Prepare the developer's `Resubmit` with `expectedOldScope` and `newTarget`. After acceptance and persistence, replay again. Even the same target starts a new attempt.
3. Recheck fixes against the new scope and collect fresh reviewer resolutions. Historical resolutions remain in the record. Do not carry old review, CI, or approval evidence into the new attempt.
4. Verify [current CI and review artifacts](evidence-protocol.md). The CI stream's ordinal sequence continues across attempts. Changing an event ID cannot make reused evidence current.
5. Read the new engine decision and share the latest evidence with the [human approver](approval-merge.md). If the engine rejects an event, preserve the error and resolve the cause using new evidence or corrected candidate data.
