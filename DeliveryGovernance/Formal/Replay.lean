import DeliveryGovernance.Runtime.Replay
import DeliveryGovernance.Formal.Soundness
import DeliveryGovernance.Formal.Trace

namespace DeliveryGovernance

theorem replayFrom_runs (p : Policy) (events : List Event) (s t : DeliveryState) (index : Nat)
    (h : replayFrom p s index events = .ok t) : Runs p s events t := by
  induction events generalizing s index with
  | nil => simp [replayFrom] at h; subst t; exact .nil _
  | cons e events ih =>
    cases he : applyEvent p s e with
    | error err => simp [replayFrom, he] at h
    | ok next =>
      simp only [replayFrom, he] at h
      exact .cons (applyEvent_sound p s e next he) (ih next (index + 1) h)

theorem replayEvents_reachable
    (_hinit : mkInitialState p input = .ok s0)
    (h : replayEvents p s0 events = .ok sFinal) : Reachable p s0 sFinal := by
  exact runs_reachable (replayFrom_runs p events s0 sFinal 0 h)

def auditEntriesFrom : Nat → List Event → List AuditEntry
  | _, [] => []
  | previous, e :: events => ⟨previous + 1, e⟩ :: auditEntriesFrom (previous + 1) events

theorem runs_audit_exact (h : Runs p s events t) :
    t.auditTrail = s.auditTrail ++ auditEntriesFrom s.revision events := by
  induction h with
  | nil => simp [auditEntriesFrom]
  | cons step _ ih =>
    rw [ih]
    have hx := step_audit_exact step
    simp only [DeliveryState.revision, hx, List.length_append, List.length_singleton,
      auditEntriesFrom, List.append_assoc, List.singleton_append]

theorem replayEvents_trace_exact (h : replayEvents p s events = .ok t) :
    t.auditTrail = s.auditTrail ++ auditEntriesFrom s.revision events := by
  exact runs_audit_exact (replayFrom_runs p events s t 0 h)

theorem resubmit_invalidates_evidence (h : applyEvent p s e = .ok t)
    (payload : e.payload = .resubmit oldScope target) :
    t.activeReviewEvidence = none ∧ t.activeCiEvidence = none ∧
    t.activeApprovalEvidence = none ∧ t.findings = s.findings ∧
    t.ciHighWater = s.ciHighWater ∧ s.auditTrail.IsPrefix t.auditTrail := by
  have step := applyEvent_sound p s e t h
  have hprefix : s.auditTrail.IsPrefix t.auditTrail := ⟨_, (step_audit_exact step).symm⟩
  cases step <;> simp_all [resubmitEffect, appendAudit]

theorem accepted_ci_invalidates_approval (h : applyEvent p s e = .ok t)
    (payload : e.payload = .passCI scope stream invocationId ordinal ref ∨
      e.payload = .failCI scope stream invocationId ordinal ref) :
    t.activeApprovalEvidence = none := by
  have step := applyEvent_sound p s e t h
  cases step <;> simp_all [ciEffect, appendAudit]

theorem revoke_clears_approval (h : applyEvent p s e = .ok t)
    (payload : e.payload = .revokeApproval scope key reason) :
    t.activeApprovalEvidence = none ∧ s.auditTrail.IsPrefix t.auditTrail := by
  have step := applyEvent_sound p s e t h
  have hprefix : s.auditTrail.IsPrefix t.auditTrail := ⟨_, (step_audit_exact step).symm⟩
  cases step <;> simp_all [revokeApprovalEffect, appendAudit]

theorem merged_absorbing (hm : s.phase = .merged) (e : Event) :
    ∃ error, applyEvent p s e = .error error := by
  exact ⟨.alreadyMerged, by simp [applyEvent, checkEnvelope, hm, Bind.bind, Except.bind]⟩

end DeliveryGovernance
