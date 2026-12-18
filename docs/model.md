# Delivery state and evidence

A delivery follows one developer's proposed change from a known baseline commit to a target commit. The CLI reconstructs one delivery from a fixed policy, an initial record and an ordered list of events. It starts in `DEVELOPING` with revision 0, attempt 0 and no target.

A **revision** counts accepted events. An **attempt** counts submissions. After the first submission the attempt is 1. Each accepted event appends its full typed value to the audit trail, with a sequence number one greater than its expected revision. A refused event produces no new state and consumes no identifiers.

## Transitions

The table describes the phase checks. Every event also has [role](role-policy.md), identity and payload requirements. For the full specification, see [Step.lean](../DeliveryGovernance/Core/Step.lean). The [executable reducer](../DeliveryGovernance/Runtime/Apply.lean) and the declarative specification share [field updates](../DeliveryGovernance/Core/Transitions.lean).

| Event | Allowed phase before the event | Effect |
| --- | --- | --- |
| `Submit` | `DEVELOPING` | Set the target and start attempt 1 in `SUBMITTED`. |
| `Resubmit` | `SUBMITTED`, `REVIEWING`, `CHANGES_REQUIRED`, `REVIEW_PASSED` | Check the old scope, increment the attempt, clear active evidence and return to `SUBMITTED`. |
| `StartReview` | `SUBMITTED` | Enter `REVIEWING`. |
| `RecordFinding`, `ResolveFinding` | `REVIEWING` | Add a finding or append a resolution for this scope. |
| `PassReview` | `REVIEWING` | Record the review and enter `REVIEW_PASSED` if no blockers remain. |
| `RejectReview` | `REVIEWING` | Record the reason, clear active evidence and enter `CHANGES_REQUIRED`. |
| `PassCI`, `FailCI` | `SUBMITTED`, `REVIEWING`, `REVIEW_PASSED` | Replace the active CI result and clear the approval. The phase stays the same. |
| `Approve` | `REVIEW_PASSED` | Bind a human approval to the active review and passing CI run. |
| `RevokeApproval` | `REVIEW_PASSED` | The original approver withdraws the current approval and records a reason. |
| `Merge` | `REVIEW_PASSED` | Freeze the evidence, advance the model baseline to the target and enter `MERGED`. |

The target must differ from the baseline. It may match the previous attempt's target. After `MERGED` the model rejects every further event.

## Why an unchanged commit can need a new review

An evidence scope consists of `deliveryId`, `repositoryId`, `baselineCommit`, `targetCommit`, `attempt` and `policyVersion`. A resubmission changes the attempt even when the target stays the same. Review, CI and approval evidence from the earlier attempt remains in the audit trail but loses its active status.

Findings retain their original metadata. A reviewer resolves a finding by appending a reference to evidence for the current scope. Unresolved P0 and P1 findings block review passage, approval and merge. P2 and P3 findings remain visible without blocking. A new attempt needs a fresh resolution for each blocker. The model has no waiver or severity downgrade event.

## Which CI result counts

For a given delivery, the required CI stream accepts a first ordinal of zero or greater. Each subsequent result must have a strictly higher ordinal and a fresh invocation key, including after resubmission. Both passing and failing results count. The model sees only accepted terminal results. An in-progress run has no effect until a terminal event is accepted.

When a new result arrives, the prior approval loses validity even if the result is another pass. The review can remain active. A rejected CI event has no effect. Compare [the history through the second passing run](../fixtures/requests/revalidation-prefix-13.json) with [a merge that reuses the old approval](../fixtures/requests/merge-after-ci-update.json) and [the full history with a fresh approval](../examples/revalidation.json).

## Model merge and repository merge

`summary.canMerge` describes the current state's eligibility. A `Merge` event must also carry a valid envelope, a Controller actor and the active approval key. If the baseline was A and the target B, the merge record retains the reviewed A-to-B scope and the exact evidence keys. The model baseline becomes B. The terminal state's `canMerge` is false because the delivery is already complete.

A repository may create a different commit M through a squash merge. An external integration must record how B maps to M and confirm the actual outcome. See the [trust boundary](trust-boundary.md) and [CLI contract](contract-decisions.md).
