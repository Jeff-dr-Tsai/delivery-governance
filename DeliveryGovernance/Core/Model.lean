import DeliveryGovernance.Core.Event

namespace DeliveryGovernance

inductive Phase where
  | developing | submitted | reviewing | changesRequired | reviewPassed | merged
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

inductive CiResult where
  | pass | fail
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure FindingResolution where
  scope : EvidenceScope
  resolvedBy : ActorId
  resolutionEventId : EventId
  resolutionSequence : Nat
  evidenceRef : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure Finding where
  findingId : FindingId
  severity : Severity
  description : String
  createdBy : ActorId
  createdScope : EvidenceScope
  createdEventId : EventId
  createdSequence : Nat
  resolutions : List FindingResolution
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure ReviewEvidence where
  key : ReviewKey
  scope : EvidenceScope
  eventId : EventId
  sequence : Nat
  evidenceRef : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

def ReviewEvidence.reviewerId (evidence : ReviewEvidence) : ActorId := evidence.key.reviewerId

structure CiEvidence where
  key : CiKey
  scope : EvidenceScope
  /-- Actual accepted event actor; the stream issuer identifies the evidence namespace. -/
  reportedBy : ActorId
  eventId : EventId
  sequence : Nat
  runOrdinal : Nat
  result : CiResult
  evidenceRef : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure ApprovalEvidence where
  key : ApprovalKey
  scope : EvidenceScope
  eventId : EventId
  sequence : Nat
  reviewRef : ReviewKey
  ciRef : CiKey
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

def ApprovalEvidence.approvedBy (evidence : ApprovalEvidence) : ActorId := evidence.key.approverId

structure MergeRecord where
  frozenScope : EvidenceScope
  mergedBy : ActorId
  mergeEventId : EventId
  mergeSequence : Nat
  reviewEvidenceRef : ReviewKey
  ciEvidenceRef : CiKey
  approvalEvidenceRef : ApprovalKey
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure DeliveryState where
  deliveryId : DeliveryId
  repositoryId : RepositoryId
  developerId : ActorId
  policyVersion : PolicyVersion
  phase : Phase
  modelBaselineCommit : CommitId
  targetCommit : Option CommitId
  attempt : Nat
  findings : List Finding
  activeReviewEvidence : Option ReviewEvidence
  activeCiEvidence : Option CiEvidence
  activeApprovalEvidence : Option ApprovalEvidence
  ciHighWater : Option Nat
  mergeRecord : Option MergeRecord
  auditTrail : List AuditEntry
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

def DeliveryState.revision (state : DeliveryState) : Nat := state.auditTrail.length

def currentScope (state : DeliveryState) : Option EvidenceScope :=
  match state.phase with
  | .developing => none
  | .merged => state.mergeRecord.map MergeRecord.frozenScope
  | _ => state.targetCommit.map fun target =>
      { deliveryId := state.deliveryId, repositoryId := state.repositoryId,
        baselineCommit := state.modelBaselineCommit, targetCommit := target,
        attempt := state.attempt, policyVersion := state.policyVersion }

def isResolvedFor (finding : Finding) (scope : EvidenceScope) : Bool :=
  finding.resolutions.any (fun resolution => resolution.scope == scope)

def isBlocking (finding : Finding) (scope : EvidenceScope) : Bool :=
  (finding.severity == .p0 || finding.severity == .p1) && !isResolvedFor finding scope

def noBlockers (state : DeliveryState) (scope : EvidenceScope) : Bool :=
  !state.findings.any (fun finding => isBlocking finding scope)

def usedEventId (state : DeliveryState) (id : EventId) : Bool :=
  state.auditTrail.any (fun entry => entry.event.eventId == id)

def usedReviewKey (state : DeliveryState) (key : ReviewKey) : Bool :=
  state.auditTrail.any (fun entry => entry.event.reviewKey? == some key)

def usedCiKey (state : DeliveryState) (key : CiKey) : Bool :=
  state.auditTrail.any (fun entry => entry.event.ciKey? == some key)

def usedApprovalKey (state : DeliveryState) (key : ApprovalKey) : Bool :=
  state.auditTrail.any (fun entry => entry.event.approvalKey? == some key)

def lookupFinding (state : DeliveryState) (id : FindingId) : Option Finding :=
  state.findings.find? (fun finding => finding.findingId == id)

def appendAudit (state : DeliveryState) (event : Event) : DeliveryState :=
  { state with auditTrail := state.auditTrail ++ [⟨state.revision + 1, event⟩] }

/-- The stored high-water mark remains after active evidence is cleared. -/
def historyCiHighWater (audit : List AuditEntry) : Option Nat :=
  audit.foldl (fun previous entry =>
    match previous, entry.event.ciOrdinal? with
    | none, candidate => candidate
    | previous, none => previous
    | some n, some m => some (max n m)) none

def reviewerAuthorized (policy : Policy) (state : DeliveryState) (actor : ActorId) : Bool :=
  actor != state.developerId && hasRole policy actor .reviewer

def approverAuthorized (policy : Policy) (state : DeliveryState) (actor : ActorId) : Bool :=
  actor != state.developerId && hasRole policy actor .approver

end DeliveryGovernance
