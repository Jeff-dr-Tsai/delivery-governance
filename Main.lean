import DeliveryGovernance.IO.Json
import DeliveryGovernance.Runtime.Replay
import DeliveryGovernance.Formal.Invariants

open Lean DeliveryGovernance DeliveryGovernance.JsonIO

namespace DeliveryGovernance.Cli

def directDemo : String := include_str "examples/direct.json"
def revalidationDemo : String := include_str "examples/revalidation.json"

def invariantIds : List String :=
  ["INV-001", "INV-002", "INV-003", "INV-004", "INV-005", "INV-006", "INV-007", "INV-008"]

def summaryJson (p : Policy) (s : DeliveryState) : Json := Json.mkObj [
  ("deliveryId", toJson s.deliveryId), ("phase", toJson (phaseName s.phase)),
  ("attempt", toJson s.attempt), ("revision", toJson s.revision),
  ("modelBaselineCommit", toJson s.modelBaselineCommit), ("targetCommit", opt toJson s.targetCommit),
  ("currentScope", opt scopeJson (currentScope s)), ("canMerge", toJson (canMergeBool p s)),
  ("mergeRecord", opt mergeJson s.mergeRecord)]

def reject (command : String) (error : GovernanceError)
    (index : Option Nat := none) (eventId : Option String := none) (accepted : Nat := 0) : Json :=
  Json.mkObj [
    ("schemaVersion", toJson "delivery-governance/0.3"), ("mode", toJson "model"),
    ("command", toJson command), ("decision", toJson "REJECT"), ("errorCode", toJson error.code),
    ("failedEventIndex", opt jnat index), ("eventId", opt toJson eventId), ("acceptedEventCount", toJson accepted),
    ("invariant", Json.mkObj [
      ("status", toJson (if error == .internalInvariantFailure then "FAIL" else "NOT_CHECKED")),
      ("checkedIds", toJson (if error == .internalInvariantFailure then invariantIds else []))]),
    ("summary", .null), ("state", .null)]

def accept (command : String) (p : Policy) (s : DeliveryState) : Json := Json.mkObj [
  ("schemaVersion", toJson "delivery-governance/0.3"), ("mode", toJson "model"),
  ("command", toJson command), ("decision", toJson "ACCEPT"), ("errorCode", .null),
  ("failedEventIndex", .null), ("eventId", .null), ("acceptedEventCount", toJson s.revision),
  ("invariant", Json.mkObj [("status", toJson "PASS"), ("checkedIds", toJson invariantIds)]),
  ("summary", summaryJson p s), ("state", if command == "validate" then .null else stateJson s)]

/-- This is the only CLI execution path, including demos and validation. -/
def evaluate (command bytes : String) : Json × UInt32 :=
  match parseRequest bytes with
  | .error e => (reject command e, 2)
  | .ok request =>
    match mkInitialState request.policy request.initial with
    | .error e => (reject command e, 2)
    | .ok initial =>
      match replayEvents request.policy initial request.events with
      | .error e =>
        (reject command e.error (some e.failedEventIndex) (some e.eventId) e.acceptedEventCount,
          if e.error == .invalidInternalState || e.error == .internalError then 3 else 1)
      | .ok final =>
        if checkInvariant request.policy final then (accept command request.policy final, 0)
        else (reject command .internalInvariantFailure none none request.events.length, 3)

def emit (result : Json × UInt32) : IO UInt32 := do
  (← IO.getStdout).putStrLn result.1.compress
  return result.2

def readInput (path : String) : IO String := do
  if path == "-" then (← IO.getStdin).readToEnd else IO.FS.readFile path

def run (args : List String) : IO UInt32 := do
  match args with
  | ["demo", "direct"] => emit (evaluate "demo" directDemo)
  | ["demo", "revalidation"] => emit (evaluate "demo" revalidationDemo)
  | [command, "--input", path] =>
    if command != "replay" && command != "validate" then
      return ← emit (reject command .invalidCliArguments, 2)
    let input ← try
      pure (Except.ok (← readInput path))
    catch e => pure (Except.error e)
    match input with
    | .error e =>
      (← IO.getStderr).putStrLn s!"inputReadError: {e}"
      emit (reject command .inputReadError, 2)
    | .ok bytes => emit (evaluate command bytes)
  | _ =>
    (← IO.getStderr).putStrLn "Usage: delivery-governance demo direct|revalidation; replay|validate --input PATH|-"
    emit (reject (args.headD "unknown") .invalidCliArguments, 2)

end DeliveryGovernance.Cli

def main (args : List String) : IO UInt32 := do
  try DeliveryGovernance.Cli.run args
  catch e =>
    (← IO.getStderr).putStrLn s!"internalError: {e}"
    DeliveryGovernance.Cli.emit (DeliveryGovernance.Cli.reject (args.headD "unknown") .internalError, 3)
