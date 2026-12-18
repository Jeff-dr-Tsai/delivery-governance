import DeliveryGovernance.Core.Identity

namespace DeliveryGovernance

inductive Severity where
  | p0 | p1 | p2 | p3
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure NewFindingInput where
  findingId : FindingId
  severity : Severity
  description : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

inductive EventPayload where
  | submit (newTarget : CommitId)
  | resubmit (expectedOldScope : EvidenceScope) (newTarget : CommitId)
  | startReview (scope : EvidenceScope)
  | recordFinding (scope : EvidenceScope) (finding : NewFindingInput)
  | resolveFinding (scope : EvidenceScope) (findingId : FindingId) (evidenceRef : String)
  | passReview (scope : EvidenceScope) (reviewId : String) (evidenceRef : String)
  | rejectReview (scope : EvidenceScope) (reviewId : String) (reason : String)
  | passCI (scope : EvidenceScope) (stream : CiStream) (invocationId : String)
      (runOrdinal : Nat) (evidenceRef : String)
  | failCI (scope : EvidenceScope) (stream : CiStream) (invocationId : String)
      (runOrdinal : Nat) (evidenceRef : String)
  | approve (scope : EvidenceScope) (approvalId : String) (reviewRef : ReviewKey) (ciRef : CiKey)
  | revokeApproval (scope : EvidenceScope) (approvalRef : ApprovalKey) (reason : String)
  | merge (scope : EvidenceScope) (approvalRef : ApprovalKey)
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure Event where
  eventId : EventId
  deliveryId : DeliveryId
  actorId : ActorId
  expectedRevision : Nat
  payload : EventPayload
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure AuditEntry where
  sequence : Nat
  event : Event
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

inductive GovernanceError where
  | invalidCliArguments | inputReadError | invalidJson | duplicateJsonKey
  | schemaMismatch | invalidIdentifier | invalidCommit | invalidPolicy | invalidInitialInput
  | alreadyMerged | wrongDelivery | unknownActor | duplicateEventId | revisionMismatch
  | invalidPhase | scopeMismatch | unauthorizedActor | wrongDeveloper | selfReviewForbidden
  | selfApprovalForbidden | nonHumanApprover | distinctReviewerApproverRequired
  | duplicateFindingId | findingNotFound | duplicateResolution | unresolvedBlockers
  | targetEqualsBaseline | duplicateEvidenceId | wrongCiStream | staleCiOrdinal | emptyReason
  | missingReview | missingCi | ciNotPassed | evidenceReferenceMismatch | approvalAlreadyExists
  | approvalNotFound | notOriginalApprover | invalidInternalState | internalInvariantFailure
  | internalError
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

def GovernanceError.code : GovernanceError → String
  | .invalidCliArguments => "invalidCliArguments"
  | .inputReadError => "inputReadError"
  | .invalidJson => "invalidJson"
  | .duplicateJsonKey => "duplicateJsonKey"
  | .schemaMismatch => "schemaMismatch"
  | .invalidIdentifier => "invalidIdentifier"
  | .invalidCommit => "invalidCommit"
  | .invalidPolicy => "invalidPolicy"
  | .invalidInitialInput => "invalidInitialInput"
  | .alreadyMerged => "alreadyMerged"
  | .wrongDelivery => "wrongDelivery"
  | .unknownActor => "unknownActor"
  | .duplicateEventId => "duplicateEventId"
  | .revisionMismatch => "revisionMismatch"
  | .invalidPhase => "invalidPhase"
  | .scopeMismatch => "scopeMismatch"
  | .unauthorizedActor => "unauthorizedActor"
  | .wrongDeveloper => "wrongDeveloper"
  | .selfReviewForbidden => "selfReviewForbidden"
  | .selfApprovalForbidden => "selfApprovalForbidden"
  | .nonHumanApprover => "nonHumanApprover"
  | .distinctReviewerApproverRequired => "distinctReviewerApproverRequired"
  | .duplicateFindingId => "duplicateFindingId"
  | .findingNotFound => "findingNotFound"
  | .duplicateResolution => "duplicateResolution"
  | .unresolvedBlockers => "unresolvedBlockers"
  | .targetEqualsBaseline => "targetEqualsBaseline"
  | .duplicateEvidenceId => "duplicateEvidenceId"
  | .wrongCiStream => "wrongCiStream"
  | .staleCiOrdinal => "staleCiOrdinal"
  | .emptyReason => "emptyReason"
  | .missingReview => "missingReview"
  | .missingCi => "missingCi"
  | .ciNotPassed => "ciNotPassed"
  | .evidenceReferenceMismatch => "evidenceReferenceMismatch"
  | .approvalAlreadyExists => "approvalAlreadyExists"
  | .approvalNotFound => "approvalNotFound"
  | .notOriginalApprover => "notOriginalApprover"
  | .invalidInternalState => "invalidInternalState"
  | .internalInvariantFailure => "internalInvariantFailure"
  | .internalError => "internalError"

structure ReplayError where
  failedEventIndex : Nat
  eventId : EventId
  error : GovernanceError
  acceptedEventCount : Nat
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

def EventPayload.scope? : EventPayload → Option EvidenceScope
  | .submit _ => none
  | .resubmit scope _ | .startReview scope | .recordFinding scope _
  | .resolveFinding scope _ _ | .passReview scope _ _ | .rejectReview scope _ _
  | .passCI scope _ _ _ _ | .failCI scope _ _ _ _ | .approve scope _ _ _
  | .revokeApproval scope _ _ | .merge scope _ => some scope

def Event.reviewKey? (event : Event) : Option ReviewKey :=
  match event.payload with
  | .passReview _ id _ | .rejectReview _ id _ => some ⟨event.actorId, id⟩
  | _ => none

def Event.ciKey? (event : Event) : Option CiKey :=
  match event.payload with
  | .passCI _ stream id _ _ | .failCI _ stream id _ _ => some ⟨stream, id⟩
  | _ => none

def Event.approvalKey? (event : Event) : Option ApprovalKey :=
  match event.payload with
  | .approve _ id _ _ => some ⟨event.actorId, id⟩
  | _ => none

def Event.ciOrdinal? (event : Event) : Option Nat :=
  match event.payload with
  | .passCI _ _ _ ordinal _ | .failCI _ _ _ ordinal _ => some ordinal
  | _ => none

def EventPayload.isMerge : EventPayload → Bool
  | .merge _ _ => true
  | _ => false

end DeliveryGovernance
