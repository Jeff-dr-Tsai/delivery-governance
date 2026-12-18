import DeliveryGovernance.Core.Step

namespace DeliveryGovernance

theorem step_audit_exact (h : Step p s e t) :
    t.auditTrail = s.auditTrail ++ [⟨s.revision + 1, e⟩] := by
  cases h <;> rfl

theorem step_identity (h : Step p s e t) :
    t.deliveryId = s.deliveryId ∧ t.repositoryId = s.repositoryId ∧
    t.developerId = s.developerId ∧ t.policyVersion = s.policyVersion := by
  cases h <;> exact ⟨rfl, rfl, rfl, rfl⟩

theorem step_attempt_mono (h : Step p s e t) : s.attempt ≤ t.attempt := by
  cases h <;>
    simp_all [submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect,
      approveEffect, revokeApprovalEffect, mergeEffect, appendAudit]

theorem reachable_attempt_mono (h : Reachable p s t) : s.attempt ≤ t.attempt := by
  induction h with
  | refl => exact Nat.le_refl _
  | tail _ step ih => exact Nat.le_trans ih (step_attempt_mono step)

theorem reachable_identity_preserved (h : Reachable p s t) :
    t.deliveryId = s.deliveryId ∧ t.repositoryId = s.repositoryId ∧
    t.developerId = s.developerId ∧ t.policyVersion = s.policyVersion := by
  induction h with
  | refl => exact ⟨rfl, rfl, rfl, rfl⟩
  | tail _ step ih =>
    obtain ⟨hd, hr, hu, hp⟩ := step_identity step
    exact ⟨hd.trans ih.1, hr.trans ih.2.1, hu.trans ih.2.2.1, hp.trans ih.2.2.2⟩

theorem reachable_audit_prefix (h : Reachable p s t) :
    s.auditTrail.IsPrefix t.auditTrail := by
  induction h with
  | refl => exact ⟨[], by simp⟩
  | tail _ step ih =>
    apply List.IsPrefix.trans ih
    exact ⟨_, (step_audit_exact step).symm⟩

theorem runs_audit_length (h : Runs p s events t) :
    t.auditTrail.length = s.auditTrail.length + events.length := by
  induction h with
  | nil => simp
  | cons step _ ih =>
    rw [ih, step_audit_exact step]
    simp [Nat.add_comm, Nat.add_left_comm]

theorem runs_reachable (h : Runs p s events t) : Reachable p s t := by
  have trans : ∀ {s t u : DeliveryState}, Reachable p s t → Reachable p t u → Reachable p s u := by
    intro s t u hst htu
    induction htu with
    | refl => exact hst
    | tail _ step ih => exact .tail ih step
  induction h with
  | nil => exact .refl _
  | cons step _ ih => exact trans (.tail (.refl _) step) ih

theorem runs_audit_strict_of_nonempty (h : Runs p s events t) (hne : events ≠ []) :
    s.auditTrail.IsPrefix t.auditTrail ∧ s.auditTrail.length < t.auditTrail.length := by
  refine ⟨reachable_audit_prefix (runs_reachable h), ?_⟩
  rw [runs_audit_length h]
  have : events.length ≠ 0 := by simpa using hne
  omega

theorem step_not_merged (h : Step p s e t) : s.phase ≠ .merged := by
  cases h <;> simp_all [EnvelopeAllowed]

theorem reachable_from_merged_eq (hm : s.phase = .merged) (h : Reachable p s t) : t = s := by
  induction h with
  | refl => rfl
  | tail _ step ih =>
    subst_vars
    exact False.elim (step_not_merged step hm)

theorem step_baseline_without_merge (h : Step p s e t) (hn : e.payload.isMerge = false) :
    t.modelBaselineCommit = s.modelBaselineCommit := by
  cases h <;>
    simp_all [EventPayload.isMerge, submitEffect, resubmitEffect, startReviewEffect,
      recordFindingEffect, resolveFindingEffect, passReviewEffect, rejectReviewEffect,
      ciEffect, approveEffect, revokeApprovalEffect, appendAudit]

theorem baseline_unchanged_without_merge (h : Runs p s events t)
    (hn : ∀ e ∈ events, e.payload.isMerge = false) :
    t.modelBaselineCommit = s.modelBaselineCommit := by
  induction h with
  | nil => rfl
  | cons step _ ih =>
    rw [ih (by intro e he; exact hn e (List.mem_cons_of_mem _ he))]
    exact step_baseline_without_merge step (hn _ (List.mem_cons_self))

def HighWaterLE : Option Nat → Option Nat → Prop
  | none, _ => True
  | some _, none => False
  | some n, some m => n ≤ m

theorem highWater_refl (a : Option Nat) : HighWaterLE a a := by
  cases a <;> simp [HighWaterLE]

theorem highWater_trans {a b c : Option Nat} (hab : HighWaterLE a b) (hbc : HighWaterLE b c) :
    HighWaterLE a c := by
  cases a <;> cases b <;> cases c <;> simp_all [HighWaterLE] <;> omega

theorem step_highWater_mono (h : Step p s e t) : HighWaterLE s.ciHighWater t.ciHighWater := by
  cases h <;>
    simp only [submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect,
      approveEffect, revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals first
    | exact highWater_refl _
    | (rename_i newer; cases hw : s.ciHighWater <;> simp_all [NewerCi, HighWaterLE] <;> omega)

theorem reachable_ciHighWater_mono (h : Reachable p s t) : HighWaterLE s.ciHighWater t.ciHighWater := by
  induction h with
  | refl => exact highWater_refl _
  | tail _ step ih => exact highWater_trans ih (step_highWater_mono step)

/-- Original finding fields remain identical; only resolution histories can grow. -/
def FindingExtended (f g : Finding) : Prop :=
  f.findingId = g.findingId ∧ f.severity = g.severity ∧ f.description = g.description ∧
  f.createdBy = g.createdBy ∧ f.createdScope = g.createdScope ∧
  f.createdEventId = g.createdEventId ∧ f.createdSequence = g.createdSequence ∧
  f.resolutions.IsPrefix g.resolutions

theorem findingExtended_refl (f : Finding) : FindingExtended f f := by
  exact ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, [], by simp⟩

theorem findingExtended_trans (hfg : FindingExtended f g) (hgh : FindingExtended g h) :
    FindingExtended f h := by
  unfold FindingExtended at *
  obtain ⟨hi, hs, hd, hb, hc, he, hq, hx⟩ := hfg
  obtain ⟨hi', hs', hd', hb', hc', he', hq', hx'⟩ := hgh
  exact ⟨hi.trans hi', hs.trans hs', hd.trans hd', hb.trans hb', hc.trans hc',
    he.trans he', hq.trans hq', hx.trans hx'⟩

theorem resolution_map_preserves (findings : List Finding) (id : FindingId)
    (resolution : FindingResolution) (f : Finding) (hf : f ∈ findings) :
    ∃ g ∈ findings.map (fun old => if old.findingId == id then
        { old with resolutions := old.resolutions ++ [resolution] } else old), FindingExtended f g := by
  refine ⟨(if f.findingId == id then { f with resolutions := f.resolutions ++ [resolution] } else f),
    List.mem_map.mpr ⟨f, hf, rfl⟩, ?_⟩
  split
  · exact ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, [resolution], rfl⟩
  · exact findingExtended_refl f

theorem step_findings_extended (h : Step p s e t) (f : Finding) (hf : f ∈ s.findings) :
    ∃ g ∈ t.findings, FindingExtended f g := by
  cases h <;>
    simp only [submitEffect, resubmitEffect, startReviewEffect, recordFindingEffect,
      resolveFindingEffect, passReviewEffect, rejectReviewEffect, ciEffect,
      approveEffect, revokeApprovalEffect, mergeEffect, appendAudit]
  all_goals first
    | exact ⟨f, hf, findingExtended_refl f⟩
    | exact ⟨f, List.mem_append_left _ hf, findingExtended_refl f⟩
    | exact resolution_map_preserves _ _ _ f hf

theorem reachable_findings_preserved (h : Reachable p s t) (f : Finding) (hf : f ∈ s.findings) :
    ∃ g ∈ t.findings, FindingExtended f g := by
  induction h with
  | refl => exact ⟨f, hf, findingExtended_refl f⟩
  | tail _ step ih =>
    obtain ⟨g, hg, hfg⟩ := ih
    obtain ⟨last, hl, hgl⟩ := step_findings_extended step g hg
    exact ⟨last, hl, findingExtended_trans hfg hgl⟩

theorem reachable_resolutions_prefix (h : Reachable p s t) (f : Finding) (hf : f ∈ s.findings) :
    ∃ g ∈ t.findings, g.findingId = f.findingId ∧ f.resolutions.IsPrefix g.resolutions := by
  obtain ⟨g, hg, extended⟩ := reachable_findings_preserved h f hf
  exact ⟨g, hg, extended.1.symm, extended.2.2.2.2.2.2.2⟩

theorem reachable_usedIds_mono (h : Reachable p s t) :
    (∀ id, usedEventId s id = true → usedEventId t id = true) ∧
    (∀ key, usedReviewKey s key = true → usedReviewKey t key = true) ∧
    (∀ key, usedCiKey s key = true → usedCiKey t key = true) ∧
    (∀ key, usedApprovalKey s key = true → usedApprovalKey t key = true) := by
  obtain ⟨suffix, hs⟩ := reachable_audit_prefix h
  simp only [usedEventId, usedReviewKey, usedCiKey, usedApprovalKey, ← hs, List.any_append,
    Bool.or_eq_true]
  exact ⟨fun _ he => Or.inl he, fun _ he => Or.inl he, fun _ he => Or.inl he, fun _ he => Or.inl he⟩

end DeliveryGovernance
