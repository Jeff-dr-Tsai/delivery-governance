import DeliveryGovernance.Core.Model

namespace DeliveryGovernance

/-- Evidence fields are checked against the complete accepted event, not its tag. -/
def reviewSource (s : DeliveryState) (r : ReviewEvidence) : Bool :=
  s.auditTrail.any fun a => a.sequence == r.sequence &&
    a.event.eventId == r.eventId && a.event.actorId == r.reviewerId &&
    a.event.payload == .passReview r.scope r.key.reviewId r.evidenceRef

def ciSource (s : DeliveryState) (c : CiEvidence) : Bool :=
  s.auditTrail.any fun a => a.sequence == c.sequence &&
    a.event.eventId == c.eventId && a.event.actorId == c.reportedBy &&
    a.event.payload == (match c.result with
      | .pass => .passCI c.scope c.key.stream c.key.invocationId c.runOrdinal c.evidenceRef
      | .fail => .failCI c.scope c.key.stream c.key.invocationId c.runOrdinal c.evidenceRef)

def approvalSource (s : DeliveryState) (a : ApprovalEvidence) : Bool :=
  s.auditTrail.any fun entry => entry.sequence == a.sequence &&
    entry.event.eventId == a.eventId && entry.event.actorId == a.approvedBy &&
    entry.event.payload == .approve a.scope a.key.approvalId a.reviewRef a.ciRef

def findingSource (s : DeliveryState) (f : Finding) : Bool :=
  s.auditTrail.any fun a => a.sequence == f.createdSequence &&
    a.event.eventId == f.createdEventId && a.event.actorId == f.createdBy &&
    a.event.payload == .recordFinding f.createdScope ⟨f.findingId, f.severity, f.description⟩

def resolutionSource (s : DeliveryState) (f : Finding) (r : FindingResolution) : Bool :=
  s.auditTrail.any fun a => a.sequence == r.resolutionSequence &&
    a.event.eventId == r.resolutionEventId && a.event.actorId == r.resolvedBy &&
    a.event.payload == .resolveFinding r.scope f.findingId r.evidenceRef

def scopeIdentity (s : DeliveryState) (scope : EvidenceScope) : Bool :=
  scope.deliveryId == s.deliveryId && scope.repositoryId == s.repositoryId &&
    scope.policyVersion == s.policyVersion

def identityConsistent (p : Policy) (s : DeliveryState) : Bool :=
  validPolicy p && validIdentifier s.deliveryId && validIdentifier s.repositoryId &&
    validIdentifier s.developerId && hasRole p s.developerId .developer &&
    s.policyVersion == p.policyVersion && validCommit p.objectFormat s.modelBaselineCommit &&
    (s.targetCommit.all (validCommit p.objectFormat))

def auditConsistent (s : DeliveryState) : Bool :=
  unique (s.auditTrail.map (fun a => a.event.eventId)) &&
  unique (s.auditTrail.filterMap (fun a => a.event.reviewKey?)) &&
  unique (s.auditTrail.filterMap (fun a => a.event.ciKey?)) &&
  unique (s.auditTrail.filterMap (fun a => a.event.approvalKey?)) &&
  (s.auditTrail.zipIdx.all fun (a, i) =>
    a.sequence == i + 1 && a.event.expectedRevision == i &&
    a.event.deliveryId == s.deliveryId && validIdentifier a.event.eventId) &&
  s.ciHighWater == historyCiHighWater s.auditTrail

def findingConsistent (p : Policy) (s : DeliveryState) (f : Finding) : Bool :=
    validIdentifier f.findingId && nonBlank f.description &&
    validScope p f.createdScope && scopeIdentity s f.createdScope &&
    reviewerAuthorized p s f.createdBy && findingSource s f &&
    unique (f.resolutions.map FindingResolution.scope) &&
    f.resolutions.all (fun r => validScope p r.scope && scopeIdentity s r.scope &&
      reviewerAuthorized p s r.resolvedBy && nonBlank r.evidenceRef &&
      f.createdSequence < r.resolutionSequence && resolutionSource s f r) &&
    (f.resolutions.zip f.resolutions.tail).all (fun (a, b) =>
      a.resolutionSequence < b.resolutionSequence)

def findingsConsistent (p : Policy) (s : DeliveryState) : Bool :=
  unique (s.findings.map Finding.findingId) && s.findings.all (findingConsistent p s)

def activeReviewConsistent (p : Policy) (s : DeliveryState) : Bool :=
  s.activeReviewEvidence.all fun r =>
    currentScope s == some r.scope && validScope p r.scope && validReviewKey r.key &&
    reviewerAuthorized p s r.reviewerId && nonBlank r.evidenceRef && reviewSource s r &&
    s.auditTrail.all (fun a => if r.sequence < a.sequence then
      match a.event.payload with
      | .resubmit _ _ | .rejectReview _ _ _ => false
      | _ => true
      else true)

def activeCiConsistent (p : Policy) (s : DeliveryState) : Bool :=
  s.activeCiEvidence.all fun c =>
    currentScope s == some c.scope && validScope p c.scope && validCiKey c.key &&
    hasRole p c.reportedBy .ci && c.key.stream == p.requiredCiStream &&
    nonBlank c.evidenceRef && ciSource s c && s.ciHighWater == some c.runOrdinal &&
    s.auditTrail.all (fun a => if c.sequence < a.sequence then
      match a.event.payload with
      | .passCI _ _ _ _ _ | .failCI _ _ _ _ _ | .resubmit _ _ | .rejectReview _ _ _ => false
      | _ => true
      else true)

def activeApprovalConsistent (p : Policy) (s : DeliveryState) : Bool :=
  s.activeApprovalEvidence.all fun a =>
    currentScope s == some a.scope && validScope p a.scope && validApprovalKey a.key &&
    approverAuthorized p s a.approvedBy && approvalSource s a &&
    (match s.activeReviewEvidence, s.activeCiEvidence with
      | some r, some c =>
        r.scope == a.scope && c.scope == a.scope && c.result == .pass &&
        a.reviewRef == r.key && a.ciRef == c.key &&
        r.sequence < a.sequence && c.sequence < a.sequence &&
        (!p.requireDistinctReviewerAndApprover || a.approvedBy != r.reviewerId)
      | _, _ => false) &&
    s.auditTrail.all (fun entry => if a.sequence < entry.sequence then
      match entry.event.payload with
      | .passCI _ _ _ _ _ | .failCI _ _ _ _ _ | .resubmit _ _ | .rejectReview _ _ _ => false
      | .revokeApproval _ key _ => key != a.key
      | _ => true
      else true)

def mergeConsistent (p : Policy) (s : DeliveryState) : Bool :=
  match s.mergeRecord with
  | none => s.phase != .merged
  | some m =>
    s.phase == .merged && validScope p m.frozenScope && scopeIdentity s m.frozenScope &&
    s.modelBaselineCommit == m.frozenScope.targetCommit &&
    s.targetCommit == some m.frozenScope.targetCommit && s.attempt == m.frozenScope.attempt &&
    hasRole p m.mergedBy .controller && m.mergeSequence == s.revision &&
    (match s.activeReviewEvidence, s.activeCiEvidence, s.activeApprovalEvidence with
      | some r, some c, some a =>
        m.reviewEvidenceRef == r.key && m.ciEvidenceRef == c.key &&
        m.approvalEvidenceRef == a.key && a.sequence < m.mergeSequence
      | _, _, _ => false) &&
    s.auditTrail.any (fun a => a.sequence == m.mergeSequence &&
      a.event.eventId == m.mergeEventId && a.event.actorId == m.mergedBy &&
      a.event.payload == .merge m.frozenScope m.approvalEvidenceRef)

def phaseConsistent (s : DeliveryState) : Bool :=
  match s.phase with
  | .developing =>
    s.targetCommit.isNone && s.attempt == 0 && s.activeReviewEvidence.isNone &&
    s.activeCiEvidence.isNone && s.activeApprovalEvidence.isNone &&
    s.findings.isEmpty && s.auditTrail.isEmpty && s.ciHighWater.isNone
  | .submitted | .reviewing =>
    s.targetCommit.isSome && 0 < s.attempt &&
    s.targetCommit != some s.modelBaselineCommit &&
    s.activeReviewEvidence.isNone && s.activeApprovalEvidence.isNone
  | .changesRequired =>
    s.targetCommit.isSome && 0 < s.attempt &&
    s.targetCommit != some s.modelBaselineCommit &&
    s.activeReviewEvidence.isNone && s.activeCiEvidence.isNone && s.activeApprovalEvidence.isNone
  | .reviewPassed =>
    s.targetCommit.isSome && 0 < s.attempt && s.targetCommit != some s.modelBaselineCommit &&
    s.activeReviewEvidence.isSome && (currentScope s).any (noBlockers s)
  | .merged =>
    s.targetCommit.isSome && 0 < s.attempt && s.activeReviewEvidence.isSome &&
    s.activeCiEvidence.any (fun c => c.result == .pass) &&
    s.activeApprovalEvidence.isSome && (currentScope s).any (noBlockers s)

/-- Finite state checks. Reachability is a separate trace theorem. -/
def Invariant (p : Policy) (s : DeliveryState) : Prop :=
  identityConsistent p s = true ∧ phaseConsistent s = true ∧ auditConsistent s = true ∧
  findingsConsistent p s = true ∧ activeReviewConsistent p s = true ∧
  activeCiConsistent p s = true ∧ activeApprovalConsistent p s = true ∧ mergeConsistent p s = true

instance (p : Policy) (s : DeliveryState) : Decidable (Invariant p s) :=
  inferInstanceAs (Decidable (_ ∧ _ ∧ _ ∧ _ ∧ _ ∧ _ ∧ _ ∧ _))

def checkInvariant (p : Policy) (s : DeliveryState) : Bool := decide (Invariant p s)

theorem checkInvariant_correct (p : Policy) (s : DeliveryState) :
    checkInvariant p s = true ↔ Invariant p s := by
  simp [checkInvariant]

end DeliveryGovernance
