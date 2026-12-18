import DeliveryGovernance.Formal.Initialization
import DeliveryGovernance.Formal.TotalPreservation
import DeliveryGovernance.Formal.Replay
import DeliveryGovernance.Formal.Provenance

namespace DeliveryGovernance

theorem reachable_safe (hinit : mkInitialState p input = .ok s0)
    (reachable : Reachable p s0 s) : Invariant p s := by
  induction reachable with
  | refl => exact (mkInitialState_sound p input s0 hinit).2
  | tail _ step ih => exact step_preserves_invariant ih step

theorem replayEvents_safe (hinit : mkInitialState p input = .ok s0)
    (replayed : replayEvents p s0 events = .ok sFinal) : Invariant p sFinal := by
  exact reachable_safe hinit (replayEvents_reachable hinit replayed)

theorem active_evidence_provenance (hinit : mkInitialState p input = .ok s0)
    (reachable : Reachable p s0 s) : EvidenceProvenance p s := by
  exact invariant_evidence_provenance (reachable_safe hinit reachable)

theorem active_approval_provenance (hinit : mkInitialState p input = .ok s0)
    (reachable : Reachable p s0 s) (active : s.activeApprovalEvidence = some approval) :
    ApprovalHistory p s approval := by
  exact invariant_approval_history (reachable_safe hinit reachable) active

theorem merged_evidence_history (hinit : mkInitialState p input = .ok s0)
    (reachable : Reachable p s0 s) (merged : s.phase = .merged) : MergedEvidenceHistory p s := by
  exact invariant_merged_history (reachable_safe hinit reachable) merged

end DeliveryGovernance
