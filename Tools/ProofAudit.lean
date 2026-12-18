import Lean
import Lean.Util.CollectAxioms

open Lean

namespace DeliveryGovernance.Audit

def requiredNames : List String :=
  ["DeliveryGovernance.mkInitialState_sound",
   "DeliveryGovernance.applyEvent_sound",
   "DeliveryGovernance.applyEvent_complete",
   "DeliveryGovernance.applyEvent_deterministic",
   "DeliveryGovernance.step_preserves_invariant",
   "DeliveryGovernance.canMergeBool_correct",
   "DeliveryGovernance.checkInvariant_correct",
   "DeliveryGovernance.reachable_safe",
   "DeliveryGovernance.replayEvents_reachable",
   "DeliveryGovernance.replayEvents_safe",
   "DeliveryGovernance.replayEvents_trace_exact",
   "DeliveryGovernance.reachable_attempt_mono",
   "DeliveryGovernance.reachable_identity_preserved",
   "DeliveryGovernance.reachable_audit_prefix",
   "DeliveryGovernance.runs_audit_length",
   "DeliveryGovernance.runs_audit_strict_of_nonempty",
   "DeliveryGovernance.reachable_findings_preserved",
   "DeliveryGovernance.reachable_resolutions_prefix",
   "DeliveryGovernance.reachable_usedIds_mono",
   "DeliveryGovernance.reachable_ciHighWater_mono",
   "DeliveryGovernance.baseline_unchanged_without_merge",
   "DeliveryGovernance.resubmit_invalidates_evidence",
   "DeliveryGovernance.accepted_ci_invalidates_approval",
   "DeliveryGovernance.revoke_clears_approval",
   "DeliveryGovernance.merged_absorbing",
   "DeliveryGovernance.reachable_from_merged_eq",
   "DeliveryGovernance.active_evidence_provenance",
   "DeliveryGovernance.active_approval_provenance",
   "DeliveryGovernance.merged_evidence_history",
   "DeliveryGovernance.witness_direct",
   "DeliveryGovernance.witness_revalidation"]

def allowedAxioms : List Name := [`propext, `Classical.choice, `Quot.sound]

def readManifest (path : System.FilePath) : IO (Array String) := do
  let raw ← IO.FS.readFile path
  let json ← match Json.parse raw with
    | .ok j => pure j
    | .error e => throw <| IO.userError e
  let entries ← match json.getObjValAs? (Array Json) "requiredTheorems" with
    | .ok xs => pure xs
    | .error e => throw <| IO.userError e
  let names ← entries.mapM fun item => do
    match item.getObjValAs? String "name" with
    | .ok name => pure name
    | .error e => throw <| IO.userError e
  if names.isEmpty || names.toList.eraseDups.length != names.size then
    throw <| IO.userError "manifest empty or contains duplicate names"
  for name in requiredNames do
    unless names.contains name do
      throw <| IO.userError s!"manifest missing required theorem: {name}"
  return names

def sourceModule (env : Environment) (name : Name) : String :=
  match env.getModuleIdxFor? name with
  | some index => (env.header.moduleNames[index.toNat]!).toString
  | none => ""

def isProjectModule (moduleName : String) : Bool :=
  moduleName == "DeliveryGovernance" || moduleName.startsWith "DeliveryGovernance." ||
    moduleName == "Main" || moduleName.startsWith "Tools."

def auditOne (name : Name) : CoreM Json := do
  let env ← getEnv
  unless (env.find? name).isSome do
    throwError "declaration missing: {name}"
  let axioms ← collectAxioms name
  for ax in axioms do
    unless allowedAxioms.contains ax do
      throwError "forbidden axiom {ax} in {name}"
  return Json.mkObj [
    ("name", toJson name.toString), ("module", toJson (sourceModule env name)),
    ("axioms", toJson (axioms.map Name.toString)), ("status", toJson "PASS")]

def auditEnvironment (names : Array String) : CoreM Json := do
  let env ← getEnv
  let mut required : Array Json := #[]
  for str in names do
    let name := str.toName
    match env.find? name with
    | some (.thmInfo _) => required := required.push (← auditOne name)
    | some _ => throwError "required declaration is not a theorem: {name}"
    | none => throwError "required theorem missing: {name}"
  let mut declarations : Array Name := #[]
  for (name, info) in env.constants.toList do
    if isProjectModule (sourceModule env name) then
      match info with
      | .axiomInfo _ => throwError "project declares an axiom: {name}"
      | .thmInfo _ => declarations := declarations.push name
      | _ =>
        let isProof ← (Meta.isProp info.type).run'
        if isProof then declarations := declarations.push name
  let mut allProofs : Array Json := #[]
  for name in declarations do
    allProofs := allProofs.push (← auditOne name)
  return Json.mkObj [
    ("schemaVersion", toJson "delivery-governance/proof-audit/0.3"),
    ("status", toJson "PASS"), ("toolchain", toJson "leanprover/lean4:v4.36.0"),
    ("allowedAxioms", toJson (allowedAxioms.map Name.toString)),
    ("required", toJson required), ("allProjectProofDeclarations", toJson allProofs),
    ("loadedModules", toJson (env.header.moduleNames.map Name.toString))]

def run (args : List String) : IO UInt32 := do
  try
    let path := args.headD "verification/required-theorems.json"
    let names ← readManifest path
    initSearchPath (← findSysroot)
    -- Executable roots each define `main`, so inspect them in separate environments.
    -- No candidate initializers run, and every root is compiled by the verifier.
    let roots : Array Name := #[`DeliveryGovernance.Formal.All, `DeliveryGovernance,
      `Main, `Tools.ToolchainProbe, `Tools.ProofAudit]
    let mut required : Array Json := #[]
    let mut allProofs : Array Json := #[]
    let mut seenProofs : Array String := #[]
    let mut loaded : Array String := #[]
    for root in roots do
      let env ← importModules #[{ module := root }] {} 0 (loadExts := false)
      let report ← (auditEnvironment (if root == `DeliveryGovernance.Formal.All then names else #[])).toIO'
        { fileName := "<proof-audit>", fileMap := FileMap.ofString "" } { env := env }
      match report.getObjValAs? (Array Json) "required" with
      | .ok entries => required := required ++ entries
      | .error error => throw <| IO.userError error
      let entries ← match report.getObjValAs? (Array Json) "allProjectProofDeclarations" with
        | .ok entries => pure entries
        | .error error => throw <| IO.userError error
      for entry in entries do
        let key := (entry.getObjValAs? String "module").toOption.getD "" ++ ":" ++
          (entry.getObjValAs? String "name").toOption.getD ""
        unless seenProofs.contains key do
          seenProofs := seenProofs.push key
          allProofs := allProofs.push entry
      for name in env.header.moduleNames do
        unless loaded.contains name.toString do loaded := loaded.push name.toString
    IO.println (Json.mkObj [
      ("schemaVersion", toJson "delivery-governance/proof-audit/0.3"),
      ("status", toJson "PASS"), ("toolchain", toJson "leanprover/lean4:v4.36.0"),
      ("allowedAxioms", toJson (allowedAxioms.map Name.toString)),
      ("required", toJson required), ("allProjectProofDeclarations", toJson allProofs),
      ("loadedModules", toJson loaded), ("auditedRoots", toJson (roots.map Name.toString))]).compress
    return 0
  catch e =>
    IO.println (Json.mkObj [("status", toJson "FAIL"), ("error", toJson e.toString)]).compress
    return 1

end DeliveryGovernance.Audit

def main (args : List String) : IO UInt32 := DeliveryGovernance.Audit.run args
