import DeliveryGovernance.Formal.PreservationBase

namespace DeliveryGovernance

theorem lookupFinding_eq_of_unique (xs : List Finding) (f : Finding) (id : FindingId)
    (distinct : (xs.map Finding.findingId).Nodup) (member : f ∈ xs) (key : f.findingId = id) :
    xs.find? (fun finding => finding.findingId == id) = some f := by
  induction xs with
  | nil => simp at member
  | cons head rest ih =>
    simp only [List.map_cons, List.nodup_cons] at distinct
    simp only [List.mem_cons] at member
    by_cases found : head.findingId = id
    · have eq : f = head := by
        rcases member with eq | mem
        · exact eq
        · have impossible : head.findingId ∈ rest.map Finding.findingId :=
            List.mem_map.mpr ⟨f, mem, key.trans found.symm⟩
          exact False.elim (distinct.1 impossible)
      simp [List.find?, found, eq]
    · have mem : f ∈ rest := by
        rcases member with eq | mem
        · subst f
          contradiction
        · exact mem
      have notFound : (head.findingId == id) = false := by
        apply Bool.eq_false_iff.mpr
        intro equal
        exact found (beq_iff_eq.mp equal)
      simp [List.find?, notFound, ih distinct.2 mem]

theorem adjacent_append (xs : List α) (added : α) (relation : α → α → Bool)
    (old : (xs.zip xs.tail).all (fun pair => relation pair.1 pair.2) = true)
    (later : ∀ x ∈ xs, relation x added = true) :
    ((xs ++ [added]).zip (xs ++ [added]).tail).all (fun pair => relation pair.1 pair.2) = true := by
  induction xs with
  | nil => simp
  | cons head rest ih =>
    cases rest with
    | nil => simpa using later head (by simp)
    | cons next tail =>
      simp only [List.tail_cons, List.zip_cons_cons, List.all_cons, Bool.and_eq_true] at old
      simp only [List.cons_append, List.tail_cons, List.zip_cons_cons, List.all_cons, Bool.and_eq_true]
      exact ⟨old.1, ih old.2 (fun x hx => later x (List.mem_cons_of_mem _ hx))⟩

theorem resolve_findingIds (xs : List Finding) (id : FindingId) (resolution : FindingResolution) :
    (xs.map (fun finding => if finding.findingId == id then
      { finding with resolutions := finding.resolutions ++ [resolution] } else finding)).map Finding.findingId =
    xs.map Finding.findingId := by
  simp only [List.map_map]
  congr 1
  funext finding
  dsimp only [Function.comp_apply]
  split <;> rfl

theorem step_findingIds_unique (old : unique (s.findings.map Finding.findingId) = true)
    (transition : Step p s e t) : unique (t.findings.map Finding.findingId) = true := by
  cases transition <;>
    simp only [submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect, approveEffect,
      revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals try rw [resolve_findingIds]
  all_goals simp_all [unique, List.nodup_append, lookupFinding, List.find?_eq_none]

theorem step_findingsConsistent (old : findingsConsistent p s = true)
    (ordered : auditOrdered s = true) (transition : Step p s e t) :
    findingsConsistent p t = true := by
  have parts : unique (s.findings.map Finding.findingId) = true ∧
      s.findings.all (findingConsistent p s) = true := by
    simpa only [findingsConsistent, Bool.and_eq_true] using old
  have distinct : unique (s.findings.map Finding.findingId) = true := parts.1
  have previous : ∀ f ∈ s.findings, findingConsistent p s f = true :=
    List.all_eq_true.mp parts.2
  have extended : ∀ f ∈ s.findings, findingConsistent p t f = true := by
    intro f member
    exact findingConsistent_of_audit_prefix ⟨_, (step_audit_exact transition).symm⟩
      (step_identity transition) (previous f member)
  simp only [findingsConsistent, Bool.and_eq_true]
  refine ⟨step_findingIds_unique distinct transition, ?_⟩
  cases transition <;>
    simp only [submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect, approveEffect,
      revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals first | exact List.all_eq_true.mpr extended | skip
  case recordFinding reviewScope finding envelope phase actor scope payload idValid description fresh =>
    simp only [List.all_append, List.all_cons, List.all_nil, Bool.and_true, Bool.and_eq_true]
    refine ⟨List.all_eq_true.mpr extended, ?_⟩
    simp_all [findingConsistent, scopeIdentity, reviewerAuthorized, findingSource,
      ScopeAllowed, EventPayload.scope?, PhaseAllowed, ActorAllowed, currentScope,
      DeliveryState.revision, List.any_append]
    cases target : s.targetCommit <;> simp_all [unique]
    grind
  case resolveFinding reviewScope id ref finding envelope phase actor scope payload idValid reference found unresolved =>
    simp only [List.all_map, List.all_eq_true]
    intro item member
    have prior := previous item member
    have after := extended item member
    by_cases same : item.findingId = id
    · have sameFinding : item = finding := by
        have lookup := lookupFinding_eq_of_unique s.findings item id
          (of_decide_eq_true distinct) member same
        rw [← lookupFinding] at lookup
        exact Option.some.inj (lookup.symm.trans found)
      subst item
      simp only [same, beq_self_eq_true, ite_true, Function.comp_apply]
      have createdBound : finding.createdSequence ≤ s.revision := by
        apply finding_sequence_le ordered
        simp_all [findingConsistent]
      have resolutionBounds : ∀ r ∈ finding.resolutions, r.resolutionSequence ≤ s.revision := by
        intro r member
        apply resolution_sequence_le (f := finding) ordered
        simp_all [findingConsistent]
      have resolutionOrder := adjacent_append finding.resolutions
        ({ scope := reviewScope, resolvedBy := e.actorId, resolutionEventId := e.eventId,
           resolutionSequence := s.revision + 1, evidenceRef := ref } : FindingResolution)
        (fun a b => a.resolutionSequence < b.resolutionSequence)
        (by simp_all [findingConsistent])
        (by intro r member; have bound := resolutionBounds r member; simp only [decide_eq_true_eq]; omega)
      have scopeIdentityValid : scopeIdentity s reviewScope = true := by
        simp only [ScopeAllowed, payload, EventPayload.scope?] at scope
        simp only [PhaseAllowed, payload] at phase
        have current := scope.1
        simp only [currentScope, phase] at current
        cases target : s.targetCommit <;> simp_all [scopeIdentity]
        grind
      simp_all [findingConsistent, scopeIdentity, reviewerAuthorized, findingSource, resolutionSource,
        ScopeAllowed, EventPayload.scope?, PhaseAllowed, ActorAllowed, currentScope,
        DeliveryState.revision, List.any_append, List.all_append, List.nodup_append,
        unique, isResolvedFor, resolveFindingEffect, appendAudit]
      omega
    · simpa [same, resolveFindingEffect, appendAudit] using after

theorem unmerged_record_none (old : mergeConsistent p s = true) (phase : s.phase ≠ .merged) :
    s.mergeRecord = none := by
  cases record : s.mergeRecord <;> simp_all [mergeConsistent]

theorem step_mergeConsistent (old : mergeConsistent p s = true) (ordered : auditOrdered s = true)
    (oldApproval : activeApprovalConsistent p s = true) (transition : Step p s e t) :
    mergeConsistent p t = true := by
  have notMerged := transition.envelope.1
  have record := unmerged_record_none old notMerged
  have approvalBound : ∀ a, s.activeApprovalEvidence = some a → a.sequence ≤ s.revision := by
    intro a present
    apply approval_sequence_le ordered
    simp_all [activeApprovalConsistent]
  cases transition <;>
    simp_all [mergeConsistent, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, mergeEffect, appendAudit,
      PhaseAllowed, ActorAllowed, ScopeAllowed, EventPayload.scope?,
      DeliveryState.revision, List.any_append]
  simp_all [currentScope, scopeIdentity]
  cases target : s.targetCommit <;> simp_all
  grind

end DeliveryGovernance
