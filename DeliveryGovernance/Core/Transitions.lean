import DeliveryGovernance.Core.Model

namespace DeliveryGovernance

/-! Field updates shared by the declarative specification and executable reducer.
These functions do not authorize any action; their preconditions live in Step. -/

def submitEffect (s : DeliveryState) (e : Event) (target : CommitId) : DeliveryState :=
  appendAudit { s with
    phase := .submitted, attempt := 1, targetCommit := some target } e

def resubmitEffect (s : DeliveryState) (e : Event) (target : CommitId) : DeliveryState :=
  appendAudit { s with
    phase := .submitted, attempt := s.attempt + 1,
    targetCommit := some target, activeReviewEvidence := none,
    activeCiEvidence := none, activeApprovalEvidence := none } e

def startReviewEffect (s : DeliveryState) (e : Event) : DeliveryState :=
  appendAudit { s with
    phase := .reviewing } e

def recordFindingEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope)
    (finding : NewFindingInput) : DeliveryState :=
  let stored : Finding :=
    { findingId := finding.findingId, severity := finding.severity,
      description := finding.description, createdBy := e.actorId, createdScope := scope,
      createdEventId := e.eventId, createdSequence := s.revision + 1, resolutions := [] }
  appendAudit { s with
    findings := s.findings ++ [stored] } e

def resolveFindingEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope)
    (id : FindingId) (evidenceRef : String) : DeliveryState :=
  let resolution : FindingResolution :=
    { scope := scope, resolvedBy := e.actorId, resolutionEventId := e.eventId,
      resolutionSequence := s.revision + 1, evidenceRef := evidenceRef }
  appendAudit { s with
    findings := s.findings.map fun finding =>
    if finding.findingId == id then
      { finding with resolutions := finding.resolutions ++ [resolution] }
    else finding } e

def passReviewEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope)
    (id : String) (evidenceRef : String) : DeliveryState :=
  appendAudit { s with
    phase := .reviewPassed, activeReviewEvidence := some
      { key := ⟨e.actorId, id⟩, scope := scope, eventId := e.eventId,
        sequence := s.revision + 1, evidenceRef := evidenceRef } } e

def rejectReviewEffect (s : DeliveryState) (e : Event) : DeliveryState :=
  appendAudit { s with
    phase := .changesRequired, activeReviewEvidence := none,
    activeCiEvidence := none, activeApprovalEvidence := none } e

def ciEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope) (stream : CiStream)
    (id : String) (ordinal : Nat) (evidenceRef : String) (result : CiResult) : DeliveryState :=
  appendAudit { s with
    ciHighWater := some ordinal, activeApprovalEvidence := none,
    activeCiEvidence := some
      { key := ⟨stream, id⟩, scope := scope, reportedBy := e.actorId, eventId := e.eventId,
        sequence := s.revision + 1, runOrdinal := ordinal, result := result,
        evidenceRef := evidenceRef } } e

def approveEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope)
    (id : String) (reviewRef : ReviewKey) (ciRef : CiKey) : DeliveryState :=
  appendAudit { s with
    activeApprovalEvidence := some
      { key := ⟨e.actorId, id⟩, scope := scope, eventId := e.eventId,
        sequence := s.revision + 1, reviewRef := reviewRef, ciRef := ciRef } } e

def revokeApprovalEffect (s : DeliveryState) (e : Event) : DeliveryState :=
  appendAudit { s with
    activeApprovalEvidence := none } e

def mergeEffect (s : DeliveryState) (e : Event) (scope : EvidenceScope)
    (review : ReviewEvidence) (ci : CiEvidence) (approval : ApprovalEvidence) : DeliveryState :=
  appendAudit { s with
    phase := .merged, modelBaselineCommit := scope.targetCommit,
    mergeRecord := some
      { frozenScope := scope, mergedBy := e.actorId, mergeEventId := e.eventId,
        mergeSequence := s.revision + 1, reviewEvidenceRef := review.key,
        ciEvidenceRef := ci.key, approvalEvidenceRef := approval.key } } e

end DeliveryGovernance
