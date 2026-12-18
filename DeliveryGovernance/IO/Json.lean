import Lean.Data.Json
import DeliveryGovernance.Core.Model

/-! Strict byte/JSON boundary. Governance decisions are made by the Lean core.
No field defaults, caller-owned evidence objects, or state snapshots are decoded. -/
namespace DeliveryGovernance.JsonIO
open Lean

abbrev Decode := Except GovernanceError

structure ReplayRequest where
  policy : Policy
  initial : InitialInput
  events : List Event

def structural (result : Except String α) : Decode α := result.mapError (fun _ => .schemaMismatch)

def fields (value : Json) (expected : List String) : Decode Unit := do
  let object ← structural value.getObj?
  let names := object.toList.map Prod.fst
  unless names.length == expected.length && names.all expected.contains do
    throw .schemaMismatch

def field (value : Json) (name : String) : Decode Json := structural (value.getObjVal? name)
def string (value : Json) : Decode String := structural value.getStr?
def nat (value : Json) : Decode Nat := structural value.getNat?
def bool (value : Json) : Decode Bool := structural value.getBool?

def identifier (value : Json) : Decode String := do
  let s ← string value
  if validIdentifier s then pure s else throw .invalidIdentifier

def nonblank (value : Json) (error : GovernanceError := .schemaMismatch) : Decode String := do
  let s ← string value
  if nonBlank s then pure s else throw error

def commit (format : ObjectFormat) (value : Json) : Decode String := do
  let s ← string value
  if validCommit format s then pure s else throw .invalidCommit

def list (decode : Json → Decode α) (value : Json) : Decode (List α) := do
  let values ← structural value.getArr?
  values.toList.mapM decode

def role (value : Json) : Decode Role := do
  match ← string value with
  | "Developer" => pure .developer
  | "Reviewer" => pure .reviewer
  | "Approver" => pure .approver
  | "CI" => pure .ci
  | "Controller" => pure .controller
  | _ => throw .schemaMismatch

def actorKind (value : Json) : Decode ActorKind := do
  match ← string value with
  | "human" => pure .human
  | "agent" => pure .agent
  | "service" => pure .service
  | _ => throw .schemaMismatch

def actor (value : Json) : Decode ActorEntry := do
  fields value ["id", "kind", "roles"]
  return {
    id := (← identifier (← field value "id")),
    kind := (← actorKind (← field value "kind")), roles := (← list role (← field value "roles")) }

def ciStream (value : Json) : Decode CiStream := do
  fields value ["issuerId", "pipelineId"]
  return ⟨← identifier (← field value "issuerId"), ← identifier (← field value "pipelineId")⟩

def objectFormat (value : Json) : Decode ObjectFormat := do
  match ← string value with
  | "sha1" => pure .sha1
  | "sha256" => pure .sha256
  | _ => throw .schemaMismatch

def policy (value : Json) : Decode Policy := do
  fields value ["policyVersion", "objectFormat", "actors", "requiredCiStream", "requireDistinctReviewerAndApprover"]
  return {
    policyVersion := (← identifier (← field value "policyVersion")),
    objectFormat := (← objectFormat (← field value "objectFormat")),
    actors := (← list actor (← field value "actors")),
    requiredCiStream := (← ciStream (← field value "requiredCiStream")),
    requireDistinctReviewerAndApprover := (← bool (← field value "requireDistinctReviewerAndApprover")) }

def initial (format : ObjectFormat) (value : Json) : Decode InitialInput := do
  fields value ["deliveryId", "repositoryId", "developerId", "modelBaselineCommit"]
  return {
    deliveryId := (← identifier (← field value "deliveryId")),
    repositoryId := (← identifier (← field value "repositoryId")),
    developerId := (← identifier (← field value "developerId")),
    modelBaselineCommit := (← commit format (← field value "modelBaselineCommit")) }

def scope (format : ObjectFormat) (value : Json) : Decode EvidenceScope := do
  fields value ["deliveryId", "repositoryId", "baselineCommit", "targetCommit", "attempt", "policyVersion"]
  return {
    deliveryId := (← identifier (← field value "deliveryId")),
    repositoryId := (← identifier (← field value "repositoryId")),
    baselineCommit := (← commit format (← field value "baselineCommit")),
    targetCommit := (← commit format (← field value "targetCommit")),
    attempt := (← nat (← field value "attempt")),
    policyVersion := (← identifier (← field value "policyVersion")) }

def reviewKey (value : Json) : Decode ReviewKey := do
  fields value ["reviewerId", "reviewId"]
  return ⟨← identifier (← field value "reviewerId"), ← identifier (← field value "reviewId")⟩

def ciKey (value : Json) : Decode CiKey := do
  fields value ["stream", "invocationId"]
  return ⟨← ciStream (← field value "stream"), ← identifier (← field value "invocationId")⟩

def approvalKey (value : Json) : Decode ApprovalKey := do
  fields value ["approverId", "approvalId"]
  return ⟨← identifier (← field value "approverId"), ← identifier (← field value "approvalId")⟩

def severity (value : Json) : Decode Severity := do
  match ← string value with
  | "P0" => pure .p0
  | "P1" => pure .p1
  | "P2" => pure .p2
  | "P3" => pure .p3
  | _ => throw .schemaMismatch

def newFinding (value : Json) : Decode NewFindingInput := do
  fields value ["findingId", "severity", "description"]
  return ⟨← identifier (← field value "findingId"), ← severity (← field value "severity"),
    ← nonblank (← field value "description")⟩

def payload (format : ObjectFormat) (value : Json) : Decode EventPayload := do
  let tag ← string (← field value "type")
  match tag with
  | "Submit" =>
    fields value ["type", "newTarget"]
    return .submit (← commit format (← field value "newTarget"))
  | "Resubmit" =>
    fields value ["type", "expectedOldScope", "newTarget"]
    return .resubmit (← scope format (← field value "expectedOldScope"))
      (← commit format (← field value "newTarget"))
  | "StartReview" =>
    fields value ["type", "scope"]
    return .startReview (← scope format (← field value "scope"))
  | "RecordFinding" =>
    fields value ["type", "scope", "finding"]
    return .recordFinding (← scope format (← field value "scope")) (← newFinding (← field value "finding"))
  | "ResolveFinding" =>
    fields value ["type", "scope", "findingId", "evidenceRef"]
    return .resolveFinding (← scope format (← field value "scope"))
      (← identifier (← field value "findingId")) (← nonblank (← field value "evidenceRef"))
  | "PassReview" =>
    fields value ["type", "scope", "reviewId", "evidenceRef"]
    return .passReview (← scope format (← field value "scope"))
      (← identifier (← field value "reviewId")) (← nonblank (← field value "evidenceRef"))
  | "RejectReview" =>
    fields value ["type", "scope", "reviewId", "reason"]
    return .rejectReview (← scope format (← field value "scope"))
      (← identifier (← field value "reviewId")) (← nonblank (← field value "reason") .emptyReason)
  | "PassCI" | "FailCI" =>
    fields value ["type", "scope", "stream", "invocationId", "runOrdinal", "evidenceRef"]
    let s ← scope format (← field value "scope")
    let stream ← ciStream (← field value "stream")
    let invocation ← identifier (← field value "invocationId")
    let ordinal ← nat (← field value "runOrdinal")
    let evidence ← nonblank (← field value "evidenceRef")
    return if tag == "PassCI" then .passCI s stream invocation ordinal evidence
      else .failCI s stream invocation ordinal evidence
  | "Approve" =>
    fields value ["type", "scope", "approvalId", "reviewRef", "ciRef"]
    return .approve (← scope format (← field value "scope"))
      (← identifier (← field value "approvalId")) (← reviewKey (← field value "reviewRef"))
      (← ciKey (← field value "ciRef"))
  | "RevokeApproval" =>
    fields value ["type", "scope", "approvalRef", "reason"]
    return .revokeApproval (← scope format (← field value "scope"))
      (← approvalKey (← field value "approvalRef")) (← nonblank (← field value "reason") .emptyReason)
  | "Merge" =>
    fields value ["type", "scope", "approvalRef"]
    return .merge (← scope format (← field value "scope")) (← approvalKey (← field value "approvalRef"))
  | _ => throw .schemaMismatch

def event (format : ObjectFormat) (value : Json) : Decode Event := do
  fields value ["eventId", "deliveryId", "actorId", "expectedRevision", "payload"]
  return {
    eventId := (← identifier (← field value "eventId")),
    deliveryId := (← identifier (← field value "deliveryId")),
    actorId := (← identifier (← field value "actorId")),
    expectedRevision := (← nat (← field value "expectedRevision")),
    payload := (← payload format (← field value "payload")) }

def decodeRequest (value : Json) : Decode ReplayRequest := do
  fields value ["schemaVersion", "mode", "policy", "initial", "events"]
  unless (← string (← field value "schemaVersion")) == "delivery-governance/0.3" do
    throw .schemaMismatch
  unless (← string (← field value "mode")) == "model" do throw .schemaMismatch
  let p ← policy (← field value "policy")
  return ⟨p, ← initial p.objectFormat (← field value "initial"),
    ← list (event p.objectFormat) (← field value "events")⟩

def parseRequest (bytes : String) : Decode ReplayRequest := do
  let json ← (Json.parse bytes).mapError (fun _ => GovernanceError.invalidJson)
  decodeRequest json

def opt (encode : α → Json) : Option α → Json
  | none => .null
  | some a => encode a

def array (encode : α → Json) (values : List α) : Json := .arr (values.map encode).toArray
def jnat (n : Nat) : Json := toJson n

def scopeJson (s : EvidenceScope) : Json := Json.mkObj [
  ("deliveryId", toJson s.deliveryId), ("repositoryId", toJson s.repositoryId),
  ("baselineCommit", toJson s.baselineCommit), ("targetCommit", toJson s.targetCommit),
  ("attempt", toJson s.attempt), ("policyVersion", toJson s.policyVersion)]

def streamJson (s : CiStream) : Json := Json.mkObj [
  ("issuerId", toJson s.issuerId), ("pipelineId", toJson s.pipelineId)]
def reviewKeyJson (k : ReviewKey) : Json := Json.mkObj [
  ("reviewerId", toJson k.reviewerId), ("reviewId", toJson k.reviewId)]
def ciKeyJson (k : CiKey) : Json := Json.mkObj [
  ("stream", streamJson k.stream), ("invocationId", toJson k.invocationId)]
def approvalKeyJson (k : ApprovalKey) : Json := Json.mkObj [
  ("approverId", toJson k.approverId), ("approvalId", toJson k.approvalId)]

def severityName : Severity → String
  | .p0 => "P0" | .p1 => "P1" | .p2 => "P2" | .p3 => "P3"
def phaseName : Phase → String
  | .developing => "DEVELOPING" | .submitted => "SUBMITTED" | .reviewing => "REVIEWING"
  | .changesRequired => "CHANGES_REQUIRED" | .reviewPassed => "REVIEW_PASSED" | .merged => "MERGED"

def newFindingJson (f : NewFindingInput) : Json := Json.mkObj [
  ("findingId", toJson f.findingId), ("severity", toJson (severityName f.severity)),
  ("description", toJson f.description)]

def tagged (tag : String) (properties : List (String × Json)) : Json :=
  Json.mkObj (("type", toJson tag) :: properties)

def payloadJson : EventPayload → Json
  | .submit t => tagged "Submit" [("newTarget", toJson t)]
  | .resubmit s t => tagged "Resubmit" [("expectedOldScope", scopeJson s), ("newTarget", toJson t)]
  | .startReview s => tagged "StartReview" [("scope", scopeJson s)]
  | .recordFinding s f => tagged "RecordFinding" [("scope", scopeJson s), ("finding", newFindingJson f)]
  | .resolveFinding s id evidence => tagged "ResolveFinding" [
      ("scope", scopeJson s), ("findingId", toJson id), ("evidenceRef", toJson evidence)]
  | .passReview s id evidence => tagged "PassReview" [
      ("scope", scopeJson s), ("reviewId", toJson id), ("evidenceRef", toJson evidence)]
  | .rejectReview s id reason => tagged "RejectReview" [
      ("scope", scopeJson s), ("reviewId", toJson id), ("reason", toJson reason)]
  | .passCI s stream id ordinal evidence => tagged "PassCI" [
      ("scope", scopeJson s), ("stream", streamJson stream), ("invocationId", toJson id),
      ("runOrdinal", toJson ordinal), ("evidenceRef", toJson evidence)]
  | .failCI s stream id ordinal evidence => tagged "FailCI" [
      ("scope", scopeJson s), ("stream", streamJson stream), ("invocationId", toJson id),
      ("runOrdinal", toJson ordinal), ("evidenceRef", toJson evidence)]
  | .approve s id review ci => tagged "Approve" [
      ("scope", scopeJson s), ("approvalId", toJson id),
      ("reviewRef", reviewKeyJson review), ("ciRef", ciKeyJson ci)]
  | .revokeApproval s key reason => tagged "RevokeApproval" [
      ("scope", scopeJson s), ("approvalRef", approvalKeyJson key), ("reason", toJson reason)]
  | .merge s key => tagged "Merge" [("scope", scopeJson s), ("approvalRef", approvalKeyJson key)]

def eventJson (e : Event) : Json := Json.mkObj [
  ("eventId", toJson e.eventId), ("deliveryId", toJson e.deliveryId), ("actorId", toJson e.actorId),
  ("expectedRevision", toJson e.expectedRevision), ("payload", payloadJson e.payload)]

def resolutionJson (r : FindingResolution) : Json := Json.mkObj [
  ("scope", scopeJson r.scope), ("resolvedBy", toJson r.resolvedBy),
  ("resolutionEventId", toJson r.resolutionEventId), ("resolutionSequence", toJson r.resolutionSequence),
  ("evidenceRef", toJson r.evidenceRef)]

def findingJson (f : Finding) : Json := Json.mkObj [
  ("findingId", toJson f.findingId), ("severity", toJson (severityName f.severity)),
  ("description", toJson f.description), ("createdBy", toJson f.createdBy),
  ("createdScope", scopeJson f.createdScope), ("createdEventId", toJson f.createdEventId),
  ("createdSequence", toJson f.createdSequence), ("resolutions", array resolutionJson f.resolutions)]

def reviewJson (e : ReviewEvidence) : Json := Json.mkObj [
  ("key", reviewKeyJson e.key), ("scope", scopeJson e.scope), ("reviewerId", toJson e.reviewerId),
  ("eventId", toJson e.eventId), ("sequence", toJson e.sequence), ("evidenceRef", toJson e.evidenceRef)]
def ciJson (e : CiEvidence) : Json := Json.mkObj [
  ("key", ciKeyJson e.key), ("scope", scopeJson e.scope), ("reportedBy", toJson e.reportedBy),
  ("eventId", toJson e.eventId), ("sequence", toJson e.sequence), ("runOrdinal", toJson e.runOrdinal),
  ("result", toJson (if e.result == .pass then "pass" else "fail")), ("evidenceRef", toJson e.evidenceRef)]
def approvalJson (e : ApprovalEvidence) : Json := Json.mkObj [
  ("key", approvalKeyJson e.key), ("scope", scopeJson e.scope), ("approvedBy", toJson e.approvedBy),
  ("eventId", toJson e.eventId), ("sequence", toJson e.sequence),
  ("reviewRef", reviewKeyJson e.reviewRef), ("ciRef", ciKeyJson e.ciRef)]
def mergeJson (m : MergeRecord) : Json := Json.mkObj [
  ("frozenScope", scopeJson m.frozenScope), ("mergedBy", toJson m.mergedBy),
  ("mergeEventId", toJson m.mergeEventId), ("mergeSequence", toJson m.mergeSequence),
  ("reviewEvidenceRef", reviewKeyJson m.reviewEvidenceRef), ("ciEvidenceRef", ciKeyJson m.ciEvidenceRef),
  ("approvalEvidenceRef", approvalKeyJson m.approvalEvidenceRef)]
def auditJson (a : AuditEntry) : Json := Json.mkObj [
  ("sequence", toJson a.sequence), ("event", eventJson a.event)]

def stateJson (s : DeliveryState) : Json := Json.mkObj [
  ("deliveryId", toJson s.deliveryId), ("repositoryId", toJson s.repositoryId),
  ("developerId", toJson s.developerId), ("policyVersion", toJson s.policyVersion),
  ("phase", toJson (phaseName s.phase)), ("modelBaselineCommit", toJson s.modelBaselineCommit),
  ("targetCommit", opt toJson s.targetCommit), ("attempt", toJson s.attempt),
  ("findings", array findingJson s.findings), ("activeReviewEvidence", opt reviewJson s.activeReviewEvidence),
  ("activeCiEvidence", opt ciJson s.activeCiEvidence), ("activeApprovalEvidence", opt approvalJson s.activeApprovalEvidence),
  ("ciHighWater", opt jnat s.ciHighWater), ("mergeRecord", opt mergeJson s.mergeRecord),
  ("auditTrail", array auditJson s.auditTrail)]

end DeliveryGovernance.JsonIO
