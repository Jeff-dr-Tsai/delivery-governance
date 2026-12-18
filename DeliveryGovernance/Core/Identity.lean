import Std

namespace DeliveryGovernance

abbrev ActorId := String
abbrev DeliveryId := String
abbrev RepositoryId := String
abbrev EventId := String
abbrev FindingId := String
abbrev PolicyVersion := String
abbrev CommitId := String

inductive ActorKind where
  | human | agent | service
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

inductive Role where
  | developer | reviewer | approver | ci | controller
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

inductive ObjectFormat where
  | sha1 | sha256
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure ActorEntry where
  id : ActorId
  kind : ActorKind
  roles : List Role
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure CiStream where
  issuerId : ActorId
  pipelineId : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure Policy where
  policyVersion : PolicyVersion
  objectFormat : ObjectFormat
  actors : List ActorEntry
  requiredCiStream : CiStream
  requireDistinctReviewerAndApprover : Bool
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure InitialInput where
  deliveryId : DeliveryId
  repositoryId : RepositoryId
  developerId : ActorId
  modelBaselineCommit : CommitId
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure EvidenceScope where
  deliveryId : DeliveryId
  repositoryId : RepositoryId
  baselineCommit : CommitId
  targetCommit : CommitId
  attempt : Nat
  policyVersion : PolicyVersion
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

abbrev Scope := EvidenceScope

structure ReviewKey where
  reviewerId : ActorId
  reviewId : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure CiKey where
  stream : CiStream
  invocationId : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

structure ApprovalKey where
  approverId : ActorId
  approvalId : String
  deriving DecidableEq, BEq, Repr, ReflBEq, LawfulBEq

/-- Unicode White_Space code points; identifiers retain their exact spelling. -/
def whitespace (c : Char) : Bool :=
  let n := c.toNat
  (9 ≤ n && n ≤ 13) || n == 32 || n == 133 || n == 160 || n == 5760 ||
    (8192 ≤ n && n ≤ 8202) || n == 8232 || n == 8233 || n == 8239 ||
    n == 8287 || n == 12288

/-- Unicode Cc: the C0 and C1 control ranges. -/
def controlCharacter (c : Char) : Bool :=
  c.toNat < 32 || (127 ≤ c.toNat && c.toNat ≤ 159)

def nonBlank (s : String) : Bool := s.toList.any (fun c => !whitespace c)

def validIdentifier (s : String) : Bool :=
  nonBlank s && s.toList.all (fun c => !controlCharacter c)

def validCommit (format : ObjectFormat) (s : CommitId) : Bool :=
  s.length == (match format with | .sha1 => 40 | .sha256 => 64) &&
    s.toList.all (fun c => ('0' ≤ c && c ≤ '9') || ('a' ≤ c && c ≤ 'f'))

def unique [DecidableEq α] (xs : List α) : Bool := decide xs.Nodup

def compatibleRole (kind : ActorKind) : Role → Bool
  | .developer | .reviewer => kind == .human || kind == .agent
  | .approver => kind == .human
  | .ci => kind == .service
  | .controller => true

def validActor (actor : ActorEntry) : Bool :=
  validIdentifier actor.id && unique actor.roles && actor.roles.all (compatibleRole actor.kind)

def lookupActor (policy : Policy) (id : ActorId) : Option ActorEntry :=
  policy.actors.find? (fun actor => actor.id == id)

def hasRole (policy : Policy) (id : ActorId) (role : Role) : Bool :=
  match lookupActor policy id with
  | none => false
  | some actor => actor.roles.contains role && compatibleRole actor.kind role

def validCiStream (stream : CiStream) : Bool :=
  validIdentifier stream.issuerId && validIdentifier stream.pipelineId

def validPolicy (policy : Policy) : Bool :=
  validIdentifier policy.policyVersion &&
  unique (policy.actors.map ActorEntry.id) && policy.actors.all validActor &&
  validCiStream policy.requiredCiStream &&
  hasRole policy policy.requiredCiStream.issuerId .ci

def validInitialInput (policy : Policy) (input : InitialInput) : Bool :=
  validIdentifier input.deliveryId && validIdentifier input.repositoryId &&
  validIdentifier input.developerId && validCommit policy.objectFormat input.modelBaselineCommit &&
  hasRole policy input.developerId .developer

def validScope (policy : Policy) (scope : EvidenceScope) : Bool :=
  validIdentifier scope.deliveryId && validIdentifier scope.repositoryId &&
  validIdentifier scope.policyVersion && validCommit policy.objectFormat scope.baselineCommit &&
  validCommit policy.objectFormat scope.targetCommit && 0 < scope.attempt

def validReviewKey (key : ReviewKey) : Bool :=
  validIdentifier key.reviewerId && validIdentifier key.reviewId

def validCiKey (key : CiKey) : Bool :=
  validCiStream key.stream && validIdentifier key.invocationId

def validApprovalKey (key : ApprovalKey) : Bool :=
  validIdentifier key.approverId && validIdentifier key.approvalId

end DeliveryGovernance
