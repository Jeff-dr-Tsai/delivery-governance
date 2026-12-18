import DeliveryGovernance.Formal.PreservationBase

namespace DeliveryGovernance

theorem invariant_auditEntry_bound (inv : Invariant p s) (entry : AuditEntry)
    (member : entry ∈ s.auditTrail) : entry.sequence ≤ s.revision := by
  have ordered : auditOrdered s = true := by
    have audit := inv.2.2.1
    simp only [auditConsistent, Bool.and_eq_true] at audit
    exact audit.1.2
  exact auditEntry_sequence_le ordered entry member

set_option maxHeartbeats 1000000 in
theorem step_activeReviewConsistent (inv : Invariant p s) (transition : Step p s e t) :
    activeReviewConsistent p t = true := by
  have bounds := invariant_auditEntry_bound inv
  rcases inv with ⟨identity, phases, audit, findings, old, ci, approval, merged⟩
  cases transition <;> cases hp : s.phase <;>
    simp_all [activeReviewConsistent, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit,
      PhaseAllowed, ScopeAllowed, EventPayload.scope?, currentScope, phaseConsistent,
      reviewSource, reviewerAuthorized, ActorAllowed, EnvelopeAllowed,
      ReviewEvidence.reviewerId, validReviewKey, List.any_append, List.all_append,
      DeliveryState.revision]
  all_goals cases hr : s.activeReviewEvidence <;> simp_all [Option.all, List.all_eq_true]
  all_goals grind

set_option maxHeartbeats 1000000 in
theorem step_activeCiConsistent (inv : Invariant p s) (transition : Step p s e t) :
    activeCiConsistent p t = true := by
  have bounds := invariant_auditEntry_bound inv
  rcases inv with ⟨identity, phases, audit, findings, review, old, approval, merged⟩
  cases transition <;> cases hp : s.phase <;>
    simp_all [activeCiConsistent, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit,
      PhaseAllowed, ScopeAllowed, EventPayload.scope?, currentScope, phaseConsistent,
      ciSource, ActorAllowed, EnvelopeAllowed, validCiKey,
      List.any_append, List.all_append, DeliveryState.revision, identityConsistent, validPolicy]
  all_goals cases hc : s.activeCiEvidence <;> simp_all [Option.all, List.all_eq_true]
  all_goals grind

end DeliveryGovernance
