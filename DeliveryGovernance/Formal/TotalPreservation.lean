import DeliveryGovernance.Formal.Preservation
import DeliveryGovernance.Formal.ReviewCiPreservation
import DeliveryGovernance.Formal.ApprovalPreservation

namespace DeliveryGovernance

theorem step_preserves_invariant (inv : Invariant p s) (transition : Step p s e t) :
    Invariant p t := by
  exact ⟨step_identityConsistent inv.1 transition,
    step_phaseConsistent inv.2.1 transition,
    step_auditConsistent inv.2.2.1 transition,
    step_findingsConsistent inv.2.2.2.1 (invariant_auditOrdered inv) transition,
    step_activeReviewConsistent inv transition,
    step_activeCiConsistent inv transition,
    step_activeApprovalConsistent inv transition,
    step_mergeConsistent inv.2.2.2.2.2.2.2 (invariant_auditOrdered inv)
      inv.2.2.2.2.2.2.1 transition⟩

end DeliveryGovernance
