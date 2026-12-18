import DeliveryGovernance.Formal.Invariants
import DeliveryGovernance.Formal.Soundness
import DeliveryGovernance.Formal.Trace

namespace DeliveryGovernance

theorem step_identityConsistent (old : identityConsistent p s = true) (transition : Step p s e t) :
    identityConsistent p t = true := by
  cases transition <;>
    simp_all [identityConsistent, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit,
      ScopeAllowed, EventPayload.scope?, validScope]

theorem step_phaseConsistent (old : phaseConsistent s = true) (transition : Step p s e t) :
    phaseConsistent t = true := by
  cases transition <;> cases hp : s.phase <;>
    simp_all [phaseConsistent, PhaseAllowed, ScopeAllowed, EventPayload.scope?,
      CanMerge, currentScope, noBlockers, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals cases ht : s.targetCommit <;> simp_all [Option.any, noBlockers]

theorem unique_append_key [DecidableEq α] (xs : List AuditEntry) (a : AuditEntry)
    (key : AuditEntry → Option α) (old : unique (xs.filterMap key) = true)
    (fresh : ∀ id, key a = some id → ∀ previous ∈ xs, key previous ≠ some id) :
    unique ((xs ++ [a]).filterMap key) = true := by
  cases added : key a <;>
    simp_all [unique, List.filterMap_append, List.nodup_append, List.mem_filterMap]
  grind

theorem step_eventIds_unique (old : unique (s.auditTrail.map (fun a => a.event.eventId)) = true)
    (transition : Step p s e t) : unique (t.auditTrail.map (fun a => a.event.eventId)) = true := by
  have envelope := transition.envelope
  rw [step_audit_exact transition]
  simp_all [EnvelopeAllowed, usedEventId, unique, List.nodup_append]

theorem step_reviewKeys_unique (old : unique (s.auditTrail.filterMap (fun a => a.event.reviewKey?)) = true)
    (transition : Step p s e t) : unique (t.auditTrail.filterMap (fun a => a.event.reviewKey?)) = true := by
  rw [step_audit_exact transition]
  apply unique_append_key _ _ _ old
  intro id hid previous hprevious
  cases transition <;> simp_all [Event.reviewKey?, usedReviewKey]

theorem step_ciKeys_unique (old : unique (s.auditTrail.filterMap (fun a => a.event.ciKey?)) = true)
    (transition : Step p s e t) : unique (t.auditTrail.filterMap (fun a => a.event.ciKey?)) = true := by
  rw [step_audit_exact transition]
  apply unique_append_key _ _ _ old
  intro id hid previous hprevious
  cases transition <;> simp_all [Event.ciKey?, usedCiKey]

theorem step_approvalKeys_unique (old : unique (s.auditTrail.filterMap (fun a => a.event.approvalKey?)) = true)
    (transition : Step p s e t) : unique (t.auditTrail.filterMap (fun a => a.event.approvalKey?)) = true := by
  rw [step_audit_exact transition]
  apply unique_append_key _ _ _ old
  intro id hid previous hprevious
  cases transition <;> simp_all [Event.approvalKey?, usedApprovalKey]

def auditOrdered (s : DeliveryState) : Bool :=
  s.auditTrail.zipIdx.all fun (a, i) =>
    a.sequence == i + 1 && a.event.expectedRevision == i &&
    a.event.deliveryId == s.deliveryId && validIdentifier a.event.eventId

theorem step_auditOrdered (old : auditOrdered s = true) (transition : Step p s e t) :
    auditOrdered t = true := by
  have envelope := transition.envelope
  have identities := step_identity transition
  simp only [auditOrdered, step_audit_exact transition, identities.1, List.zipIdx_append,
    List.all_append]
  simp_all [auditOrdered, EnvelopeAllowed, DeliveryState.revision]
  exact old

theorem historyCiHighWater_append (xs : List AuditEntry) (a : AuditEntry) :
    historyCiHighWater (xs ++ [a]) =
      (match historyCiHighWater xs, a.event.ciOrdinal? with
      | none, candidate => candidate
      | previous, none => previous
      | some n, some m => some (max n m)) := by
  simp [historyCiHighWater, List.foldl_append]
  rfl

theorem step_highwaterConsistent (old : s.ciHighWater = historyCiHighWater s.auditTrail)
    (transition : Step p s e t) : t.ciHighWater = historyCiHighWater t.auditTrail := by
  rw [step_audit_exact transition, historyCiHighWater_append, ← old]
  clear old
  cases transition <;>
    simp_all [Event.ciOrdinal?, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals cases hw : s.ciHighWater <;> simp_all [NewerCi] <;> omega

theorem step_auditConsistent (old : auditConsistent s = true) (transition : Step p s e t) :
    auditConsistent t = true := by
  simp only [auditConsistent, Bool.and_eq_true, beq_iff_eq] at old ⊢
  obtain ⟨⟨⟨⟨⟨events, reviews⟩, cis⟩, approvals⟩, ordered⟩, highwater⟩ := old
  exact ⟨⟨⟨⟨⟨step_eventIds_unique events transition, step_reviewKeys_unique reviews transition⟩,
    step_ciKeys_unique cis transition⟩, step_approvalKeys_unique approvals transition⟩,
    step_auditOrdered ordered transition⟩, step_highwaterConsistent highwater transition⟩

theorem auditEntry_sequence_le (ordered : auditOrdered s = true) (entry : AuditEntry)
    (member : entry ∈ s.auditTrail) : entry.sequence ≤ s.revision := by
  obtain ⟨i, hi, rfl⟩ := List.mem_iff_getElem.mp member
  have pairMember : (s.auditTrail[i], i) ∈ s.auditTrail.zipIdx := by
    apply List.mem_iff_getElem.mpr
    refine ⟨i, by simpa using hi, ?_⟩
    simp
  have fields := (List.all_eq_true.mp ordered) _ pairMember
  simp only [Bool.and_eq_true, beq_iff_eq] at fields
  have seq := fields.1.1.1
  unfold DeliveryState.revision
  omega

theorem review_sequence_le (ordered : auditOrdered s = true) (source : reviewSource s r = true) :
    r.sequence ≤ s.revision := by
  simp only [reviewSource, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at source
  obtain ⟨entry, member, fields⟩ := source
  have bound := auditEntry_sequence_le ordered entry member
  simp_all

theorem ci_sequence_le (ordered : auditOrdered s = true) (source : ciSource s c = true) :
    c.sequence ≤ s.revision := by
  simp only [ciSource, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at source
  obtain ⟨entry, member, fields⟩ := source
  have bound := auditEntry_sequence_le ordered entry member
  simp_all

theorem approval_sequence_le (ordered : auditOrdered s = true) (source : approvalSource s a = true) :
    a.sequence ≤ s.revision := by
  simp only [approvalSource, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at source
  obtain ⟨entry, member, fields⟩ := source
  have bound := auditEntry_sequence_le ordered entry member
  simp_all

theorem finding_sequence_le (ordered : auditOrdered s = true) (source : findingSource s f = true) :
    f.createdSequence ≤ s.revision := by
  simp only [findingSource, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at source
  obtain ⟨entry, member, fields⟩ := source
  have bound := auditEntry_sequence_le ordered entry member
  simp_all

theorem resolution_sequence_le (ordered : auditOrdered s = true) (source : resolutionSource s f r = true) :
    r.resolutionSequence ≤ s.revision := by
  simp only [resolutionSource, List.any_eq_true, Bool.and_eq_true, beq_iff_eq] at source
  obtain ⟨entry, member, fields⟩ := source
  have bound := auditEntry_sequence_le ordered entry member
  simp_all

theorem findingConsistent_of_audit_prefix (hprefix : s.auditTrail.IsPrefix t.auditTrail)
    (ids : t.deliveryId = s.deliveryId ∧ t.repositoryId = s.repositoryId ∧
      t.developerId = s.developerId ∧ t.policyVersion = s.policyVersion)
    (old : findingConsistent p s f = true) : findingConsistent p t f = true := by
  obtain ⟨suffix, hsuffix⟩ := hprefix
  simp_all [findingConsistent, scopeIdentity, reviewerAuthorized, findingSource,
    resolutionSource, ← hsuffix, List.any_append]

end DeliveryGovernance
