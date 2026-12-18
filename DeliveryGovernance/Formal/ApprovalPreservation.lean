import DeliveryGovernance.Formal.ReviewCiPreservation

set_option maxHeartbeats 2000000
set_option linter.unusedSimpArgs false

namespace DeliveryGovernance

theorem invariant_auditOrdered (inv : Invariant p s) : auditOrdered s = true := by
  have h := inv.2.2.1
  simp only [auditConsistent, Bool.and_eq_true] at h
  exact h.1.2

theorem invariant_review_sequence_le (inv : Invariant p s)
    (active : s.activeReviewEvidence = some r) : r.sequence ≤ s.revision := by
  have h := inv.2.2.2.2.1
  simp only [activeReviewConsistent, active, Option.all_some, Bool.and_eq_true] at h
  exact review_sequence_le (invariant_auditOrdered inv) h.1.2

theorem invariant_ci_sequence_le (inv : Invariant p s)
    (active : s.activeCiEvidence = some c) : c.sequence ≤ s.revision := by
  have h := inv.2.2.2.2.2.1
  simp only [activeCiConsistent, active, Option.all_some, Bool.and_eq_true] at h
  exact ci_sequence_le (invariant_auditOrdered inv) h.1.1.2

theorem step_activeApprovalConsistent (inv : Invariant p s) (transition : Step p s e t) :
    activeApprovalConsistent p t = true := by
  have oldPhase := inv.2.1
  have oldReview := inv.2.2.2.2.1
  have oldCi := inv.2.2.2.2.2.1
  have oldApproval := inv.2.2.2.2.2.2.1
  have reviewBound : ∀ r, s.activeReviewEvidence = some r → r.sequence ≤ s.revision :=
    fun _ hr => invariant_review_sequence_le inv hr
  have ciBound : ∀ c, s.activeCiEvidence = some c → c.sequence ≤ s.revision :=
    fun _ hc => invariant_ci_sequence_le inv hc
  have ordered := invariant_auditOrdered inv
  have bounds : ∀ entry ∈ s.auditTrail, entry.sequence ≤ s.revision :=
    fun entry member => auditEntry_sequence_le ordered entry member
  clear inv
  cases transition <;> cases hp : s.phase <;>
    simp_all [activeApprovalConsistent, phaseConsistent, PhaseAllowed, ScopeAllowed,
      EventPayload.scope?, currentScope, ActorAllowed, EnvelopeAllowed,
      submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect,
      approveEffect, revokeApprovalEffect, mergeEffect, appendAudit,
      approvalSource, approverAuthorized, validApprovalKey, DistinctAllowed,
      activeReviewConsistent, activeCiConsistent, List.any_append, List.all_append,
      ApprovalEvidence.approvedBy, DeliveryState.revision]
  all_goals grind

end DeliveryGovernance
