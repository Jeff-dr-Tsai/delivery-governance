# What the Lean proofs establish

Start with a policy and initial input for which `mkInitialState` succeeds. If the engine accepts an event history, its final state satisfies `Invariant`. The proof covers every successful replay from a valid initialization, including an empty history. It also explains which events support the evidence recorded at a model merge.

## From rules to execution

1. [Step.lean](../DeliveryGovernance/Core/Step.lean) defines each permitted transition as a proposition. `Runs` relates a sequence of events to its endpoints. `Reachable` describes states connected by legal steps.
2. [Soundness.lean](../DeliveryGovernance/Formal/Soundness.lean) proves that a successful `applyEvent` realizes a legal step, that every legal step can be executed and that the result is deterministic. The specification and reducer share domain predicates and field updates.
3. [Initialization.lean](../DeliveryGovernance/Formal/Initialization.lean) establishes the initial invariant. [TotalPreservation.lean](../DeliveryGovernance/Formal/TotalPreservation.lean) proves `step_preserves_invariant` for each legal transition.
4. [Safety.lean](../DeliveryGovernance/Formal/Safety.lean) uses induction over reachability to prove `reachable_safe` and derives `replayEvents_safe`. [Replay.lean](../DeliveryGovernance/Formal/Replay.lean) also proves exact correspondence between replayed events and the appended audit entries.

## Eight checks reported by the CLI

The CLI labels summarize the obligations below. The executable [invariant](../DeliveryGovernance/Formal/Invariants.lean) combines eight predicates covering identity, phase, audit, findings, active review, active CI, active approval and merge. `checkInvariant_correct` relates the Boolean check to the proposition. Some obligations involve several predicates and history theorems.

| ID | Property | Where to look |
| --- | --- | --- |
| INV-001 | Legal phase changes and terminal merge | `PhaseAllowed`, `applyEvent_sound`, `merged_absorbing` |
| INV-002 | Delivery identity and commit scope across attempts | `reachable_identity_preserved`, `resubmit_invalidates_evidence` |
| INV-003 | Stable baseline until merge and a frozen review scope afterward | `baseline_unchanged_without_merge`, `merged_evidence_history` |
| INV-004 | Preserved findings and append-only resolutions | `reachable_findings_preserved`, `reachable_resolutions_prefix`, `noBlockers` |
| INV-005 | Evidence matches the accepted events and CI order | `active_evidence_provenance`, `reachable_ciHighWater_mono` |
| INV-006 | Role compatibility and separation of duties | `compatibleRole`, `ActorAllowed`, `DistinctAllowed` |
| INV-007 | New CI results, resubmission and revocation clear approval | `accepted_ci_invalidates_approval`, `resubmit_invalidates_evidence`, `revoke_clears_approval` |
| INV-008 | Accepted events remain traceable in order | `reachable_audit_prefix`, `runs_audit_length`, `replayEvents_trace_exact` |

A state can satisfy local consistency checks without establishing how it was reached. The CLI always reconstructs it from the full history. The [provenance predicates](../DeliveryGovernance/Formal/Provenance.lean) link evidence to its original event, scope, actor and sequence. In a merged state, the review and passing CI result precede approval, approval precedes merge, and the merge record contains the matching keys and frozen scope.

## Concrete witnesses and independent checks

[Witnesses.lean](../DeliveryGovernance/Formal/Witnesses.lean) proves by kernel reduction that two example histories reach `MERGED` at revisions 6 and 15. The longer example proves that the same finding has resolutions for both attempts and that the final approval refers to the later CI run. These examples demonstrate that the rules permit successful deliveries.

The [required theorem manifest](../verification/required-theorems.json) lists 31 names. [SpecLock.lean](../DeliveryGovernance/Formal/SpecLock.lean) checks their types. The [proof auditor](../Tools/ProofAudit.lean) checks transitive axiom dependencies. An independent review of the definitions still matters because a theorem about a weaker specification may retain the same name.

See [verification](verification.md) for running the checks and [trust boundaries](trust-boundary.md) for what the model assumes about its inputs.
