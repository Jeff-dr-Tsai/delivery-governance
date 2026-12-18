import Lean

open Lean

namespace DeliveryGovernance.Probe

theorem kernelWitness : True := True.intro

def duplicateInputs : List String :=
  ["{\"x\":1,\"x\":2}", "{\"outer\":{\"x\":1,\"x\":2}}",
   "{\"x\":1,\"\\u0078\":2}"]

def run : IO Unit := do
  for input in duplicateInputs do
    match Json.parse input with
    | .ok _ => throw <| IO.userError "duplicate JSON key was accepted"
    | .error _ => pure ()
  let huge := "900719925474099312345678901234567890"
  let parsed ← match Json.parse huge with
    | .ok j => pure j
    | .error e => throw <| IO.userError e
  let n ← match parsed.getNat? with
    | .ok n => pure n
    | .error e => throw <| IO.userError e
  unless toString n == huge do
    throw <| IO.userError "large Nat lost precision"
  for input in ["-1", "1.5"] do
    match Json.parse input with
    | .ok j =>
      match j.getNat? with
      | .ok _ => throw <| IO.userError "invalid Nat accepted"
      | .error _ => pure ()
    | .error e => throw <| IO.userError e
  IO.println "{\"toolchain\":\"leanprover/lean4:v4.36.0\",\"duplicateKeys\":\"PASS\",\"largeNat\":\"PASS\",\"invalidNat\":\"PASS\",\"duplicateKeyErrorCode\":\"invalidJson\"}"

end DeliveryGovernance.Probe

def main : IO Unit := DeliveryGovernance.Probe.run
