# Roles and separation of duties

The [policy](../DeliveryGovernance/Core/Identity.lean) assigns roles to actor IDs. The initial delivery record fixes one developer ID. An actor may have several compatible roles, but each event must still meet the delivery's separation rules.

| Role | Allowed actor kinds | Authority for this delivery |
| --- | --- | --- |
| `Developer` | `human`, `agent` | Only the fixed developer can submit or resubmit. |
| `Reviewer` | `human`, `agent` | Anyone with this role except the fixed developer may start review, record or resolve findings, and pass or reject review. |
| `Approver` | `human` | A human other than the fixed developer can approve. Only the original approver can revoke the active approval. |
| `CI` | `service` | A registered CI service can report a terminal result on the required stream. |
| `Controller` | `human`, `agent`, `service` | A controller can submit a model merge when all eligibility and event checks pass. |

### Example assignment

AI-agent-1 develops the change. AI-agent-2 reviews it. A CI service reports the required run. A human checks the reviewed scope and approves that exact review and run. A controller can then submit the model merge. These labels illustrate responsibilities. A trusted integration must map actual identities to the configured actor IDs and authenticate the actions.

### May one person review and approve?

The [example policy](../examples/direct.json) sets `requireDistinctReviewerAndApprover` to `false`. One eligible human can issue the passing review and then approve it under the same actor ID. Setting the flag to `true` requires a different approver from the actor who issued the active `PassReview`. The developer exclusion applies in both cases.

`StartReview` does not reserve the review for one person. Different reviewers may contribute findings or resolutions. The model uses one active passing review and has no voting quorum.

### Who reported the CI result?

A policy fixes `requiredCiStream` as a pair of `issuerId` and `pipelineId`. The issuer must be a registered CI service. Another registered CI service can report on that stream under its own ID. The engine stores the actual reporting actor in `reportedBy`. Changing the reporter cannot bypass the stream's invocation or ordering checks.

The policy validates role assignments. Its actor labels alone cannot establish anyone's identity or authorize an external Git operation. See [trust-boundary.md](trust-boundary.md).
