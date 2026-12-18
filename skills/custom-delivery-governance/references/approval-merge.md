# Human approval and merge

## Confirm what the human approved

Replay the latest authoritative history. Show the approver the exact scope and revision, review issuer and key, latest accepted CI key and result, outstanding findings, artifact references, and the engine decision. If all you have is a pasted result, describe what it says and identify what remains unverified.

Check [reviewer identity and independence](review-protocol.md) and inspect the [original CI artifacts](evidence-protocol.md) before relying on an agent's summary.

An `Approve` event requires authenticated human authorization for this scope and these exact `reviewRef` and `ciRef` values. Do not infer it from a general request to finish a task, an agent's message, example data, or approval of a previous attempt. If the policy permits the same human to review and approve, retain the same actor ID.

Use the [event protocol](event-protocol.md) to propose an authorized event. Verify that the external controller persisted it at the expected revision. On a conflict, obtain the latest context and present any changes to the human. Never rewrite a signed-off decision to fit a newer revision.

A newly accepted CI result clears the active approval even when that result is another pass. Resubmission also changes the attempt. Replay before relying on any earlier decision. Record a revocation with `RevokeApproval`, its exact approval key, and the reason. Keep the earlier event intact.

## Distinguish three outcomes

| Observation | Safe conclusion |
|---|---|
| `ACCEPT` | The supplied event history is legal under the selected policy. It can still be empty. |
| `summary.canMerge=true` | The model reports current eligibility. Check external permissions and current inputs separately. |
| `summary.phase=MERGED` | The model has recorded its terminal merge. A subsequent `canMerge=false` is expected. Git still needs independent confirmation. |

Only propose a model `Merge` when the operator or controller requests it. Use the active approval key and the current scope. Preserve the resulting merge record and its original frozen baseline and target.

A real merge requires explicit authority covering the repository, change, branch, and strategy, plus a fresh valid governance decision. The external controller must handle identity, races, revocations, retries, and confirmation. If these are unavailable, leave the real merge to the operator and report the gap.

Record the actual landed commit from independent confirmation. A squash merge can produce a different commit from the reviewed target. Keep the mapping between the two. Report model eligibility, approvals, persisted history, and real merge status separately.
