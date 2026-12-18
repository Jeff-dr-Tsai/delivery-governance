# Delivery Governance v0.3.0

[繁體中文](README.zh-TW.md) · [Agent skill](docs/agent-skill.md) · [CLI reference](docs/contract-decisions.md) · [Verification](docs/verification.md) · [MIT](LICENSE)

This Lean 4 engine helps teams working with AI coding agents decide whether a change is eligible to merge. Its formally verified core replays code review, CI, and human approval events against a fixed policy.

**Does the approval still cover the commit and CI run you're about to merge?**

A reviewer signs off. CI passes. A human approves the change. Then someone reruns CI on the same commit, and it passes again. The dashboard is green, but the approver saw the *first* run.

Under this project's v0.3.0 policy, every newly accepted CI result clears the active approval, even when both runs pass. The approver must sign off on the new evidence before the change is eligible to merge. You can [read the Lean proof](DeliveryGovernance/Formal/Replay.lean#L50) or try the example below.

## Try the same delivery three ways

Use [Lean 4.36.0 and its bundled Lake](docs/toolchain.md). Run these commands from the repository root. The CLI uses Lean's own libraries and needs no Python packages.

```sh
lake build delivery-governance
lake exe delivery-governance validate --input fixtures/requests/revalidation-prefix-13.json
```

The engine returns `ACCEPT` with `summary.phase = REVIEW_PASSED` and `summary.canMerge = false`. The first 13 events form a valid history. Event 13 records the new CI result, so there is no active approval.

Try merging with the previous approval. **This command intentionally exits with code 1.**

```sh
lake exe delivery-governance validate --input fixtures/requests/merge-after-ci-update.json
```

The engine rejects event 14 with `approvalNotFound`. Now try the history where a human approves the new CI result before the merge.

```sh
lake exe delivery-governance validate --input examples/revalidation.json
```

All 15 events are accepted. The model reaches `MERGED` and records which review, CI run, and approval it used. At that point `canMerge` is false again because the delivery is complete. These examples use synthetic events and make no changes to Git.

To see an eligible delivery *before* merge, run `lake exe delivery-governance validate --input fixtures/requests/direct-prefix-5.json`. This returns `ACCEPT` and `summary.canMerge = true`. Executing a real merge still requires separate authorization.

## Use the agent skill

Give an agent the [skill folder](skills/custom-delivery-governance/) and ask it to read `SKILL.md`. The [setup guide](docs/agent-skill.md) covers installation, the five modes and a local trial. For a first conversation, try this prompt.

> Use custom-delivery-governance in onboarding mode. We have one release commit and no recorded review history. List what can be verified now and what we need before our first governed change.

## How it works

The CLI takes a [JSON request](contracts/delivery.schema.json) containing a policy, an initial delivery record, and the ordered event history. It reconstructs the state from the beginning on every run. Use `validate` for the decision and summary, or `replay` to inspect the full state and audit trail after a successful run.

- **Humans and AI agents** can develop and review changes within their assigned roles. The optional [delivery governance skill](skills/custom-delivery-governance/SKILL.md) helps gather evidence and prepare events. Approval requires a human role.
- **The Lean 4 core** checks the history against the policy. It tracks unresolved findings and ties evidence to the repository, delivery, baseline, target commit, submission attempt, and policy version. Resubmitting the same commit starts a new attempt.
- **The operator or external controller** authenticates participants, verifies artifacts, preserves the authoritative history, and controls the actual merge.

## What the proofs cover

The [transition rules](DeliveryGovernance/Core/Step.lean) define which steps are legal. The [correctness proofs](DeliveryGovernance/Formal/Soundness.lean) relate the executable implementation to those rules. The [safety proofs](DeliveryGovernance/Formal/Safety.lean) show that successful replay from a valid initialization preserves the model's invariants and that a modeled merge has supporting evidence in the history.

The proofs start with decoded Lean values. Application correctness, the authenticity of CI reports, and the completeness of the supplied history remain separate concerns. See the [trust boundary](docs/trust-boundary.md) and [decision schema](contracts/decision.schema.json) for details.

## Explore and contribute

- [Delivery model](docs/model.md) and [roles](docs/role-policy.md) explain the twelve events, six phases and separation of duties.
- [Invariants](docs/invariants.md) connect the guarantees to Lean declarations. The [verification guide](docs/verification.md) shows how to check the proofs and exercise the CLI and skill locally.
- [Contributing](CONTRIBUTING.md) covers reproducible bug reports and changes to the model.

## License and responsibility

The [MIT License](LICENSE) permits personal and commercial use. Keep the copyright and permission notices with copies or substantial portions of the software. The software is provided **as is**, without warranty. The license disclaims author and copyright holder liability for claims and damages arising from its use, to the extent permitted by applicable law.
