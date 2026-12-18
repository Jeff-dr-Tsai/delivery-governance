import DeliveryGovernance.Formal.Invariants

namespace DeliveryGovernance

def EvidenceProvenance (p : Policy) (s : DeliveryState) : Prop :=
  (∀ r, s.activeReviewEvidence = some r →
    reviewSource s r = true ∧ reviewerAuthorized p s r.reviewerId = true) ∧
  (∀ c, s.activeCiEvidence = some c →
    ciSource s c = true ∧ hasRole p c.reportedBy .ci = true) ∧
  (∀ a, s.activeApprovalEvidence = some a →
    approvalSource s a = true ∧ approverAuthorized p s a.approvedBy = true) ∧
  (∀ f ∈ s.findings, findingSource s f = true ∧ reviewerAuthorized p s f.createdBy = true ∧
    ∀ r ∈ f.resolutions, resolutionSource s f r = true ∧ reviewerAuthorized p s r.resolvedBy = true)

def ApprovalHistory (p : Policy) (s : DeliveryState) (a : ApprovalEvidence) : Prop :=
  ∃ r c, s.activeReviewEvidence = some r ∧ s.activeCiEvidence = some c ∧
    r.scope = a.scope ∧ c.scope = a.scope ∧ c.result = .pass ∧
    a.reviewRef = r.key ∧ a.ciRef = c.key ∧ r.sequence < a.sequence ∧ c.sequence < a.sequence ∧
    reviewSource s r = true ∧ ciSource s c = true ∧ approvalSource s a = true ∧
    approverAuthorized p s a.approvedBy = true

def MergedEvidenceHistory (p : Policy) (s : DeliveryState) : Prop :=
  ∃ m r c a, s.mergeRecord = some m ∧ s.activeReviewEvidence = some r ∧
    s.activeCiEvidence = some c ∧ s.activeApprovalEvidence = some a ∧
    currentScope s = some m.frozenScope ∧
    r.scope = m.frozenScope ∧ c.scope = m.frozenScope ∧ a.scope = m.frozenScope ∧
    m.reviewEvidenceRef = r.key ∧ m.ciEvidenceRef = c.key ∧ m.approvalEvidenceRef = a.key ∧
    r.sequence < a.sequence ∧ c.sequence < a.sequence ∧ a.sequence < m.mergeSequence ∧
    c.result = .pass ∧ ApprovalHistory p s a ∧
    activeReviewConsistent p s = true ∧ activeCiConsistent p s = true ∧ activeApprovalConsistent p s = true ∧
    (∃ entry ∈ s.auditTrail, entry.sequence = m.mergeSequence ∧
      entry.event.eventId = m.mergeEventId ∧ entry.event.actorId = m.mergedBy ∧
      entry.event.payload = .merge m.frozenScope m.approvalEvidenceRef)

theorem invariant_evidence_provenance (inv : Invariant p s) : EvidenceProvenance p s := by
  obtain ⟨_, _, _, findings, review, ci, approval, _⟩ := inv
  refine ⟨?_, ?_, ?_, ?_⟩
  · intro r hr
    simp only [activeReviewConsistent, hr, Option.all_some, Bool.and_eq_true] at review
    grind
  · intro c hc
    simp only [activeCiConsistent, hc, Option.all_some, Bool.and_eq_true] at ci
    grind
  · intro a ha
    simp only [activeApprovalConsistent, ha, Option.all_some, Bool.and_eq_true] at approval
    grind
  · intro f hf
    simp only [findingsConsistent, Bool.and_eq_true, List.all_eq_true] at findings
    have h := findings.2 f hf
    simp only [findingConsistent, Bool.and_eq_true, List.all_eq_true] at h
    grind

theorem invariant_approval_history (inv : Invariant p s)
    (ha : s.activeApprovalEvidence = some a) : ApprovalHistory p s a := by
  have sources := invariant_evidence_provenance inv
  have approval := inv.2.2.2.2.2.2.1
  cases hr : s.activeReviewEvidence with
  | none => simp [activeApprovalConsistent, ha, hr] at approval
  | some r =>
    cases hc : s.activeCiEvidence with
    | none => simp [activeApprovalConsistent, ha, hr, hc] at approval
    | some c =>
      have rs := sources.1 r hr
      have cs := sources.2.1 c hc
      have aps := sources.2.2.1 a ha
      simp only [activeApprovalConsistent, ha, hr, hc, Option.all_some,
        Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at approval
      refine ⟨r, c, hr, hc, ?_⟩
      grind

theorem invariant_merged_history (inv : Invariant p s) (phase : s.phase = .merged) :
    MergedEvidenceHistory p s := by
  have merged := inv.2.2.2.2.2.2.2
  have review := inv.2.2.2.2.1
  have ci := inv.2.2.2.2.2.1
  have approval := inv.2.2.2.2.2.2.1
  cases hm : s.mergeRecord with
  | none => simp [mergeConsistent, hm, phase] at merged
  | some m =>
    cases hr : s.activeReviewEvidence with
    | none => simp [mergeConsistent, hm, hr] at merged
    | some r =>
      cases hc : s.activeCiEvidence with
      | none => simp [mergeConsistent, hm, hr, hc] at merged
      | some c =>
        cases ha : s.activeApprovalEvidence with
        | none => simp [mergeConsistent, hm, hr, hc, ha] at merged
        | some a =>
          have history := invariant_approval_history inv ha
          have hreview := review
          have hci := ci
          have happ := approval
          simp only [activeReviewConsistent, hr, Option.all_some, Bool.and_eq_true,
            beq_iff_eq] at hreview
          simp only [activeCiConsistent, hc, Option.all_some, Bool.and_eq_true,
            beq_iff_eq] at hci
          simp only [activeApprovalConsistent, ha, hr, hc, Option.all_some,
            Bool.and_eq_true, beq_iff_eq, decide_eq_true_eq] at happ
          simp only [mergeConsistent, hm, hr, hc, ha, Bool.and_eq_true,
            beq_iff_eq, decide_eq_true_eq, List.any_eq_true] at merged
          have scope : currentScope s = some m.frozenScope := by simp [currentScope, phase, hm]
          refine ⟨m, r, c, a, hm, hr, hc, ha, scope, ?_⟩
          grind

end DeliveryGovernance
