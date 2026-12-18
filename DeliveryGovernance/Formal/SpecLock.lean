import DeliveryGovernance.Formal.Safety
import DeliveryGovernance.Formal.Witnesses

/-! Reviewable, literal signature assertions. Referenced definitions and this file
are protected by the independently adopted semantic baseline. -/
namespace DeliveryGovernance.SpecLock

example : ∀ p input s0, mkInitialState p input = .ok s0 →
    InitialStateValid p input s0 ∧ Invariant p s0 := @mkInitialState_sound

example : ∀ p s e t, applyEvent p s e = .ok t → Step p s e t := @applyEvent_sound
example : ∀ p s e t, Step p s e t → applyEvent p s e = .ok t := @applyEvent_complete
example : ∀ p s e t₁ t₂, Step p s e t₁ → Step p s e t₂ → t₁ = t₂ := @applyEvent_deterministic
example : ∀ p s e t, Invariant p s → Step p s e t → Invariant p t := @step_preserves_invariant
example : ∀ p s, canMergeBool p s = true ↔ CanMerge p s := @canMergeBool_correct
example : ∀ p s, checkInvariant p s = true ↔ Invariant p s := @checkInvariant_correct

example : ∀ p input s0 s, mkInitialState p input = .ok s0 →
    Reachable p s0 s → Invariant p s := @reachable_safe
example : ∀ p input s0 events sFinal, mkInitialState p input = .ok s0 →
    replayEvents p s0 events = .ok sFinal → Reachable p s0 sFinal := @replayEvents_reachable
example : ∀ p input s0 events sFinal, mkInitialState p input = .ok s0 →
    replayEvents p s0 events = .ok sFinal → Invariant p sFinal := @replayEvents_safe
example : ∀ p s events t, replayEvents p s events = .ok t →
    t.auditTrail = s.auditTrail ++ auditEntriesFrom s.revision events := @replayEvents_trace_exact

example : ∀ p s t, Reachable p s t → s.attempt ≤ t.attempt := @reachable_attempt_mono
example : ∀ p s t, Reachable p s t →
    t.deliveryId = s.deliveryId ∧ t.repositoryId = s.repositoryId ∧
    t.developerId = s.developerId ∧ t.policyVersion = s.policyVersion := @reachable_identity_preserved
example : ∀ p s t, Reachable p s t → s.auditTrail.IsPrefix t.auditTrail := @reachable_audit_prefix
example : ∀ p s events t, Runs p s events t →
    t.auditTrail.length = s.auditTrail.length + events.length := @runs_audit_length
example : ∀ p s events t, Runs p s events t → events ≠ [] →
    s.auditTrail.IsPrefix t.auditTrail ∧ s.auditTrail.length < t.auditTrail.length := @runs_audit_strict_of_nonempty
example : ∀ p s t, Reachable p s t → ∀ f ∈ s.findings,
    ∃ g ∈ t.findings, FindingExtended f g := @reachable_findings_preserved
example : ∀ p s t, Reachable p s t → ∀ f ∈ s.findings,
    ∃ g ∈ t.findings, g.findingId = f.findingId ∧ f.resolutions.IsPrefix g.resolutions := @reachable_resolutions_prefix
example : ∀ p s t, Reachable p s t →
    (∀ id, usedEventId s id = true → usedEventId t id = true) ∧
    (∀ key, usedReviewKey s key = true → usedReviewKey t key = true) ∧
    (∀ key, usedCiKey s key = true → usedCiKey t key = true) ∧
    (∀ key, usedApprovalKey s key = true → usedApprovalKey t key = true) := @reachable_usedIds_mono
example : ∀ p s t, Reachable p s t → HighWaterLE s.ciHighWater t.ciHighWater := @reachable_ciHighWater_mono
example : ∀ p s events t, Runs p s events t → (∀ e ∈ events, e.payload.isMerge = false) →
    t.modelBaselineCommit = s.modelBaselineCommit := @baseline_unchanged_without_merge

example : ∀ p s e t oldScope target, applyEvent p s e = .ok t → e.payload = .resubmit oldScope target →
    t.activeReviewEvidence = none ∧ t.activeCiEvidence = none ∧ t.activeApprovalEvidence = none ∧
    t.findings = s.findings ∧ t.ciHighWater = s.ciHighWater ∧ s.auditTrail.IsPrefix t.auditTrail :=
    @resubmit_invalidates_evidence
example : ∀ p s e t scope stream invocationId ordinal ref, applyEvent p s e = .ok t →
    (e.payload = .passCI scope stream invocationId ordinal ref ∨ e.payload = .failCI scope stream invocationId ordinal ref) →
    t.activeApprovalEvidence = none := @accepted_ci_invalidates_approval
example : ∀ p s e t scope key reason, applyEvent p s e = .ok t → e.payload = .revokeApproval scope key reason →
    t.activeApprovalEvidence = none ∧ s.auditTrail.IsPrefix t.auditTrail := @revoke_clears_approval
example : ∀ p s, s.phase = .merged → ∀ e, ∃ error, applyEvent p s e = .error error := @merged_absorbing
example : ∀ p s t, s.phase = .merged → Reachable p s t → t = s := @reachable_from_merged_eq

example : ∀ p input s0 s, mkInitialState p input = .ok s0 → Reachable p s0 s →
    EvidenceProvenance p s := @active_evidence_provenance
example : ∀ p input s0 s approval, mkInitialState p input = .ok s0 → Reachable p s0 s →
    s.activeApprovalEvidence = some approval → ApprovalHistory p s approval := @active_approval_provenance
example : ∀ p input s0 s, mkInitialState p input = .ok s0 → Reachable p s0 s → s.phase = .merged →
    MergedEvidenceHistory p s := @merged_evidence_history

example :
    mkInitialState Fixtures.policy Fixtures.initial = .ok (initialState Fixtures.policy Fixtures.initial) ∧
    replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.directEvents = .ok directFinal ∧
    directFinal.phase = .merged ∧ directFinal.revision = 6 ∧
    directFinal.modelBaselineCommit = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" ∧
    (currentScope directFinal).map EvidenceScope.baselineCommit = some Fixtures.initial.modelBaselineCommit ∧
    (currentScope directFinal).map EvidenceScope.attempt = some 1 ∧
    directFinal.activeReviewEvidence.map ReviewEvidence.sequence = some 4 ∧
    directFinal.activeCiEvidence.map CiEvidence.sequence = some 2 ∧
    directFinal.activeApprovalEvidence.map ApprovalEvidence.sequence = some 5 ∧
    directFinal.mergeRecord.map MergeRecord.mergeSequence = some 6 ∧
    Invariant Fixtures.policy directFinal := witness_direct

example :
    mkInitialState Fixtures.policy Fixtures.initial = .ok (initialState Fixtures.policy Fixtures.initial) ∧
    replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.revalidationEvents = .ok revalidationFinal ∧
    revalidationFinal.phase = .merged ∧ revalidationFinal.revision = 15 ∧
    revalidationFinal.attempt = 2 ∧ revalidationFinal.ciHighWater = some 2 ∧
    revalidationFinal.modelBaselineCommit = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" ∧
    (currentScope revalidationFinal).map EvidenceScope.baselineCommit = some Fixtures.initial.modelBaselineCommit ∧
    (currentScope revalidationFinal).map EvidenceScope.attempt = some 2 ∧
    revalidationFinal.activeReviewEvidence.map (fun r => r.key.reviewId) = some "r2" ∧
    revalidationFinal.activeCiEvidence.map (fun c => c.key.invocationId) = some "q2" ∧
    revalidationFinal.activeApprovalEvidence.map (fun a => a.key.approvalId) = some "a2" ∧
    revalidationFinal.findings.map (fun f => f.resolutions.map (fun r => r.scope.attempt)) = [[1, 2]] ∧
    usedCiKey revalidationFinal ⟨Fixtures.policy.requiredCiStream, "q0"⟩ = true ∧
    usedReviewKey revalidationFinal ⟨"L", "rejection1"⟩ = true ∧
    usedApprovalKey revalidationFinal ⟨"H", "a1"⟩ = true ∧
    Invariant Fixtures.policy revalidationFinal := witness_revalidation

end DeliveryGovernance.SpecLock
