import DeliveryGovernance.Core.Transitions

namespace DeliveryGovernance

def EnvelopeAllowed (p : Policy) (s : DeliveryState) (e : Event) : Prop :=
  s.phase ≠ .merged ∧ validIdentifier e.eventId = true ∧
  validIdentifier e.deliveryId = true ∧ validIdentifier e.actorId = true ∧
  e.deliveryId = s.deliveryId ∧ (lookupActor p e.actorId).isSome = true ∧
  usedEventId s e.eventId = false ∧ e.expectedRevision = s.revision

def PhaseAllowed (s : DeliveryState) (payload : EventPayload) : Prop :=
  match payload with
  | .submit _ => s.phase = .developing
  | .resubmit _ _ => s.phase = .submitted ∨ s.phase = .reviewing ∨
      s.phase = .changesRequired ∨ s.phase = .reviewPassed
  | .startReview _ => s.phase = .submitted
  | .recordFinding _ _ | .resolveFinding _ _ _ | .passReview _ _ _ | .rejectReview _ _ _ =>
      s.phase = .reviewing
  | .passCI _ _ _ _ _ | .failCI _ _ _ _ _ =>
      s.phase = .submitted ∨ s.phase = .reviewing ∨ s.phase = .reviewPassed
  | .approve _ _ _ _ | .revokeApproval _ _ _ | .merge _ _ => s.phase = .reviewPassed

def ActorAllowed (p : Policy) (s : DeliveryState) (e : Event) : Prop :=
  match e.payload with
  | .submit _ | .resubmit _ _ =>
      hasRole p e.actorId .developer = true ∧ e.actorId = s.developerId
  | .startReview _ | .recordFinding _ _ | .resolveFinding _ _ _
  | .passReview _ _ _ | .rejectReview _ _ _ =>
      hasRole p e.actorId .reviewer = true ∧ e.actorId ≠ s.developerId
  | .passCI _ _ _ _ _ | .failCI _ _ _ _ _ =>
      hasRole p e.actorId .ci = true
  | .approve _ _ _ _ | .revokeApproval _ _ _ =>
      (lookupActor p e.actorId).map ActorEntry.kind = some .human ∧
      hasRole p e.actorId .approver = true ∧ e.actorId ≠ s.developerId
  | .merge _ _ => hasRole p e.actorId .controller = true

def ScopeAllowed (p : Policy) (s : DeliveryState) (payload : EventPayload) : Prop :=
  match payload.scope? with
  | none => True
  | some scope => currentScope s = some scope ∧ validScope p scope = true

instance : Decidable (EnvelopeAllowed p s e) := by unfold EnvelopeAllowed; infer_instance
instance : Decidable (PhaseAllowed s payload) := by
  unfold PhaseAllowed; split <;> infer_instance
instance : Decidable (ActorAllowed p s e) := by
  unfold ActorAllowed; split <;> infer_instance
instance : Decidable (ScopeAllowed p s payload) := by
  unfold ScopeAllowed; split <;> infer_instance

def NewerCi (s : DeliveryState) (ordinal : Nat) : Prop :=
  match s.ciHighWater with
  | none => True
  | some previous => previous < ordinal

instance : Decidable (NewerCi s ordinal) := by unfold NewerCi; split <;> infer_instance

def DistinctAllowed (p : Policy) (approver reviewer : ActorId) : Prop :=
  p.requireDistinctReviewerAndApprover = false ∨ approver ≠ reviewer

instance : Decidable (DistinctAllowed p approver reviewer) := by
  unfold DistinctAllowed; infer_instance

/-- State eligibility is separate from authorization of a Merge actor. -/
def CanMerge (p : Policy) (s : DeliveryState) : Prop :=
  s.phase = .reviewPassed ∧
  match currentScope s, s.activeReviewEvidence, s.activeCiEvidence, s.activeApprovalEvidence with
  | some scope, some review, some ci, some approval =>
      review.scope = scope ∧ ci.scope = scope ∧ approval.scope = scope ∧
      ci.result = .pass ∧ approval.reviewRef = review.key ∧ approval.ciRef = ci.key ∧
      reviewerAuthorized p s review.reviewerId = true ∧
      approverAuthorized p s approval.approvedBy = true ∧
      hasRole p ci.reportedBy .ci = true ∧ ci.key.stream = p.requiredCiStream ∧
      DistinctAllowed p approval.approvedBy review.reviewerId ∧ noBlockers s scope = true
  | _, _, _, _ => False

instance : Decidable (CanMerge p s) := by
  unfold CanMerge
  cases currentScope s <;> cases s.activeReviewEvidence <;>
    cases s.activeCiEvidence <;> cases s.activeApprovalEvidence <;>
    simp only <;> infer_instance

/-- Declarative, event-specific rules. No constructor calls the reducer. -/
inductive Step (p : Policy) (s : DeliveryState) (e : Event) : DeliveryState → Prop where
  | submit (target : CommitId)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .submit target)
      (shape : s.attempt = 0 ∧ s.targetCommit = none ∧ s.mergeRecord = none)
      (targetValid : validCommit p.objectFormat target = true)
      (different : target ≠ s.modelBaselineCommit) : Step p s e (submitEffect s e target)
  | resubmit (oldScope : EvidenceScope) (target : CommitId)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .resubmit oldScope target)
      (targetValid : validCommit p.objectFormat target = true)
      (different : target ≠ s.modelBaselineCommit) : Step p s e (resubmitEffect s e target)
  | startReview (reviewScope : EvidenceScope)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .startReview reviewScope) : Step p s e (startReviewEffect s e)
  | recordFinding (reviewScope : EvidenceScope) (finding : NewFindingInput)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .recordFinding reviewScope finding)
      (idValid : validIdentifier finding.findingId = true)
      (description : nonBlank finding.description = true)
      (fresh : lookupFinding s finding.findingId = none) :
      Step p s e (recordFindingEffect s e reviewScope finding)
  | resolveFinding (reviewScope : EvidenceScope) (id : FindingId) (ref : String) (finding : Finding)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .resolveFinding reviewScope id ref)
      (idValid : validIdentifier id = true) (reference : nonBlank ref = true)
      (found : lookupFinding s id = some finding) (unresolved : isResolvedFor finding reviewScope = false) :
      Step p s e (resolveFindingEffect s e reviewScope id ref)
  | passReview (reviewScope : EvidenceScope) (id ref : String)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .passReview reviewScope id ref)
      (idValid : validIdentifier id = true) (reference : nonBlank ref = true)
      (blockers : noBlockers s reviewScope = true)
      (fresh : usedReviewKey s ⟨e.actorId, id⟩ = false) :
      Step p s e (passReviewEffect s e reviewScope id ref)
  | rejectReview (reviewScope : EvidenceScope) (id reason : String)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .rejectReview reviewScope id reason)
      (idValid : validIdentifier id = true) (reasonValid : nonBlank reason = true)
      (fresh : usedReviewKey s ⟨e.actorId, id⟩ = false) : Step p s e (rejectReviewEffect s e)
  | passCI (ciScope : EvidenceScope) (stream : CiStream) (id : String) (ordinal : Nat) (ref : String)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .passCI ciScope stream id ordinal ref)
      (idValid : validIdentifier id = true) (reference : nonBlank ref = true)
      (rightStream : stream = p.requiredCiStream) (fresh : usedCiKey s ⟨stream, id⟩ = false)
      (newer : NewerCi s ordinal) : Step p s e (ciEffect s e ciScope stream id ordinal ref .pass)
  | failCI (ciScope : EvidenceScope) (stream : CiStream) (id : String) (ordinal : Nat) (ref : String)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .failCI ciScope stream id ordinal ref)
      (idValid : validIdentifier id = true) (reference : nonBlank ref = true)
      (rightStream : stream = p.requiredCiStream) (fresh : usedCiKey s ⟨stream, id⟩ = false)
      (newer : NewerCi s ordinal) : Step p s e (ciEffect s e ciScope stream id ordinal ref .fail)
  | approve (approvalScope : EvidenceScope) (id : String) (reviewRef : ReviewKey) (ciRef : CiKey)
      (review : ReviewEvidence) (ci : CiEvidence)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .approve approvalScope id reviewRef ciRef)
      (idValid : validIdentifier id = true)
      (reviewFound : s.activeReviewEvidence = some review) (ciFound : s.activeCiEvidence = some ci)
      (ciPassed : ci.result = .pass) (blockers : noBlockers s approvalScope = true)
      (reviewMatches : reviewRef = review.key) (ciMatches : ciRef = ci.key)
      (noApproval : s.activeApprovalEvidence = none) (fresh : usedApprovalKey s ⟨e.actorId, id⟩ = false)
      (distinct : DistinctAllowed p e.actorId review.reviewerId) :
      Step p s e (approveEffect s e approvalScope id reviewRef ciRef)
  | revokeApproval (approvalScope : EvidenceScope) (approvalRef : ApprovalKey) (reason : String)
      (approval : ApprovalEvidence)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .revokeApproval approvalScope approvalRef reason)
      (reasonValid : nonBlank reason = true)
      (found : s.activeApprovalEvidence = some approval) (referenceMatches : approvalRef = approval.key)
      (original : e.actorId = approval.approvedBy) : Step p s e (revokeApprovalEffect s e)
  | merge (mergeScope : EvidenceScope) (approvalRef : ApprovalKey)
      (review : ReviewEvidence) (ci : CiEvidence) (approval : ApprovalEvidence)
      (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
      (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
      (payload : e.payload = .merge mergeScope approvalRef)
      (reviewFound : s.activeReviewEvidence = some review) (ciFound : s.activeCiEvidence = some ci)
      (approvalFound : s.activeApprovalEvidence = some approval)
      (referenceMatches : approvalRef = approval.key) (eligible : CanMerge p s) :
      Step p s e (mergeEffect s e mergeScope review ci approval)

inductive Reachable (p : Policy) : DeliveryState → DeliveryState → Prop where
  | refl (s : DeliveryState) : Reachable p s s
  | tail {s t u : DeliveryState} {e : Event} : Reachable p s t → Step p t e u → Reachable p s u

inductive Runs (p : Policy) : DeliveryState → List Event → DeliveryState → Prop where
  | nil (s : DeliveryState) : Runs p s [] s
  | cons {s t u : DeliveryState} {e : Event} {events : List Event} :
      Step p s e t → Runs p t events u → Runs p s (e :: events) u

end DeliveryGovernance
