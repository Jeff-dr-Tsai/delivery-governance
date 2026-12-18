# Trust boundaries

The Lean theorems begin with **decoded Lean values**. A successful replay shows how a particular event history satisfies the rules. A deployment must establish that the history is authentic, complete and current, and that the executable corresponds to the reviewed source.

## Reading a decision

| Observation | What it establishes | What still needs external confirmation |
| --- | --- | --- |
| `decision = ACCEPT` | The supplied history replayed successfully and the final invariant check passed. | Whether the policy and events came from authoritative sources. |
| `summary.canMerge = true` | The replayed state meets the model's eligibility criteria. | The controller's authority, the current Git head and the actual repository operation. |
| `summary.phase = MERGED` | The model accepted a merge event and retained its evidence keys and frozen scope. | Whether a Git service actually merged the change and which commit landed. |
| External receipt `PASS` and `READY_FOR_REVIEW` with `testOnly=false` | The adopted verification process accepted a specific engine source snapshot for review. | Who approved the engine for use and how its binary was built, distributed and protected. |

An engine verification receipt concerns the governance software itself. Running the engine on another project's history does not test that project's application code.

## Responsibilities outside the model

- **Identity and policy.** Authenticate the sender, bind that identity to an actor and protect the approved policy. A JSON actor with kind `human` is a claim supplied to the model. A nonblank `adoptedBy` field also requires an independent record of that person's authority.
- **Git and CI.** Verify that commit IDs exist in the intended repository. Confirm the code used by CI, the authorized producer, the run identity, ordering and result. The core checks the shape and use of `evidenceRef` without retrieving the artifact.
- **Review quality.** Reviewers remain responsible for the substance of a review and its supporting evidence. Lean can check that an authorized reviewer resolved a blocker for the right attempt. It cannot establish that the repair works.
- **Persistence and concurrency.** Maintain the accepted history in storage protected against replacement or truncation. `expectedRevision` checks the order within a replay. A controller must also guard the write against concurrent updates and recheck the target before executing an authorized merge.
- **Execution.** The JSON parser, compiled executable, toolchain, operating system and deployment process remain trusted dependencies. Contract tests exercise the byte interface. The Lean proofs do not extend to arbitrary machine code or an untrusted runtime.

## Protecting an engine release

Review the [specification](model.md), its [proof obligations](invariants.md) and the verifier together. The [external verification process](trusted-verification.md) checks the chosen file inventory and runtime against independently held hashes before running a fresh copy of the candidate. Only the operator can establish who controls those files. Keeping them in another directory alone gives no permission isolation.

A content digest lets a reader check bytes against a known reference. It does not authenticate the person who provided both values. See the [threat model](threat-model.md) for examples of failures and controls.
