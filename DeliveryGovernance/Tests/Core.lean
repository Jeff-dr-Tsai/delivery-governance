import DeliveryGovernance.Runtime.Replay
import DeliveryGovernance.Formal.Invariants
import DeliveryGovernance.Tests.Fixtures
import DeliveryGovernance.IO.Json

open Lean

namespace DeliveryGovernance.Tests

def ensure (condition : Bool) (message : String) : IO Unit :=
  unless condition do throw <| IO.userError message

def unwrap (value : Except String α) : IO α :=
  match value with
  | .ok a => pure a
  | .error e => throw <| IO.userError e

/-- A caller keeps the original immutable state when a transition is rejected. -/
def retainingState (p : Policy) (s : DeliveryState) (e : Event) : DeliveryState × Except GovernanceError Unit :=
  match applyEvent p s e with
  | .ok next => (next, .ok ())
  | .error error => (s, .error error)

def expectError (name : String) (p : Policy) (s : DeliveryState) (e : Event)
    (expected : GovernanceError) : IO Unit := do
  let (retained, result) := retainingState p s e
  ensure (retained == s) s!"{name}: rejected event changed complete state"
  match result with
  | .error actual => ensure (actual == expected) s!"{name}: expected {expected.code}, got {actual.code}"
  | .ok _ => throw <| IO.userError s!"{name}: event was accepted"

def prefixState (events : List Event) (length : Nat) : IO DeliveryState :=
  match mkInitialState Fixtures.policy Fixtures.initial with
  | .error err => throw <| IO.userError err.code
  | .ok initial =>
    match replayEvents Fixtures.policy initial (events.take length) with
    | .error err => throw <| IO.userError err.error.code
    | .ok s => pure s

def eventAt (events : List Event) (index : Nat) : IO Event :=
  match events[index]? with
  | some event => pure event
  | none => throw <| IO.userError "missing fixture event"

def rawStateTests : IO Nat := do
  let s0 ← prefixState Fixtures.directEvents 0
  let s1 ← prefixState Fixtures.directEvents 1
  let p4 ← prefixState Fixtures.directEvents 4
  let p5 ← prefixState Fixtures.directEvents 5
  let merged ← prefixState Fixtures.directEvents 6
  let submit ← eventAt Fixtures.directEvents 0
  let ciInput ← eventAt Fixtures.directEvents 1
  let approve ← eventAt Fixtures.directEvents 4
  let mergeInput ← eventAt Fixtures.directEvents 5
  let merge := { mergeInput with expectedRevision := p4.revision }
  let frozen ← match currentScope merged with
    | some scope => pure scope
    | none => throw <| IO.userError "missing merged frozen scope"
  expectError "raw-submit-attempt" Fixtures.policy { s0 with attempt := 7 } submit .invalidInternalState
  expectError "raw-missing-review" Fixtures.policy { p4 with activeReviewEvidence := none } approve .missingReview
  expectError "raw-missing-ci" Fixtures.policy { p4 with activeCiEvidence := none } approve .missingCi
  let ciFail := { p4 with activeCiEvidence := p4.activeCiEvidence.map fun c => { c with result := .fail } }
  expectError "raw-ci-not-passed" Fixtures.policy ciFail approve .ciNotPassed
  expectError "raw-merge-missing-approval" Fixtures.policy p4 merge .approvalNotFound
  ensure (!checkInvariant Fixtures.policy { merged with mergeRecord := none }) "raw MERGED without record passed invariant"
  ensure (!checkInvariant Fixtures.policy { merged with auditTrail := [] }) "orphan evidence passed invariant"
  ensure (!checkInvariant Fixtures.policy { p5 with activeCiEvidence := none }) "approval without CI passed invariant"
  ensure (!checkInvariant Fixtures.policy { p4 with ciHighWater := some 90 }) "fabricated highwater passed invariant"
  let extraCiPolicy := { Fixtures.policy with
    actors := Fixtures.policy.actors ++ [⟨"C2", .service, [.ci]⟩] }
  let forgedReporter := { p4 with
    activeCiEvidence := p4.activeCiEvidence.map fun evidence => { evidence with reportedBy := "C2" } }
  ensure (!checkInvariant extraCiPolicy forgedReporter)
    "authorized but fabricated CI reportedBy passed provenance check"
  let nonserviceCiPolicy := { Fixtures.policy with
    actors := Fixtures.policy.actors ++ [⟨"C2", .human, [.ci]⟩] }
  expectError "raw-nonservice-ci-role" nonserviceCiPolicy s1 { ciInput with actorId := "C2" }
    .unauthorizedActor
  let candidateEvents := Fixtures.directEvents ++ Fixtures.revalidationEvents ++
    [{ approve with payload := .failCI frozen Fixtures.policy.requiredCiStream "fail-extra" 8 "ci:fail" },
     { approve with payload := .revokeApproval frozen ⟨"H", "a1"⟩ "revoke" }]
  for event in candidateEvents do
    expectError "merged-absorbing" Fixtures.policy merged event .alreadyMerged
  return 11 + candidateEvents.length

def fixtureTests (manifestPath : System.FilePath) : IO (Nat × Nat × Nat) := do
  let manifest ← unwrap (Json.parse (← IO.FS.readFile manifestPath))
  let cases ← unwrap (manifest.getObjValAs? (Array Json) "cases")
  let mut acceptedStates := 0
  let mut rejectedEvents := 0
  let mut decodedCases := 0
  for item in cases do
    let name ← unwrap (item.getObjValAs? String "name")
    let file ← unwrap (item.getObjValAs? String "input")
    let expected ← unwrap (item.getObjVal? "expected")
    let expectedExit ← unwrap (expected.getObjValAs? Nat "exit")
    let bytes ← IO.FS.readFile file
    match JsonIO.parseRequest bytes with
    | .error _ => ensure (expectedExit == 2) s!"{name}: unexpectedly failed decoding"
    | .ok request =>
      match mkInitialState request.policy request.initial with
      | .error _ => ensure (expectedExit == 2) s!"{name}: unexpectedly failed initialization"
      | .ok initial =>
        decodedCases := decodedCases + 1
        ensure (checkInvariant request.policy initial) s!"{name}: initial invariant failed"
        let mut state := initial
        let mut failed := false
        for event in request.events do
          if !failed then
            let original := state
            let (next, result) := retainingState request.policy state event
            match result with
            | .error actual =>
              failed := true
              rejectedEvents := rejectedEvents + 1
              ensure (expectedExit == 1) s!"{name}: unexpectedly rejected {actual.code}"
              let expectedCode ← unwrap (expected.getObjValAs? String "errorCode")
              ensure (actual.code == expectedCode) s!"{name}: wrong governance error {actual.code}"
              ensure (next == original) s!"{name}: rejected event changed complete state"
              ensure (JsonIO.stateJson next == JsonIO.stateJson original) s!"{name}: serialized rejected state differs"
              ensure (next.revision == event.expectedRevision || next.revision == original.revision)
                s!"{name}: rejection changed revision"
            | .ok _ =>
              acceptedStates := acceptedStates + 1
              ensure (next.revision == original.revision + 1) s!"{name}: incorrect accepted revision"
              ensure (checkInvariant request.policy next) s!"{name}: intermediate invariant failed at {event.eventId}"
              state := next
        if !failed then ensure (expectedExit == 0) s!"{name}: unexpectedly accepted all events"
  return (decodedCases, acceptedStates, rejectedEvents)

def run (args : List String) : IO UInt32 := do
  try
    let rawCount ← rawStateTests
    let (cases, accepted, rejected) ← fixtureTests (args.headD "fixtures/manifest.json")
    IO.println (Json.mkObj [("status", toJson "PASS"), ("decodedCases", toJson cases),
      ("acceptedIntermediateStates", toJson accepted), ("rejectedAtomicityChecks", toJson rejected),
      ("rawStateAndTerminalChecks", toJson rawCount)]).compress
    return 0
  catch e =>
    IO.println (Json.mkObj [("status", toJson "FAIL"), ("error", toJson e.toString)]).compress
    return 1

end DeliveryGovernance.Tests

def main (args : List String) : IO UInt32 := DeliveryGovernance.Tests.run args
