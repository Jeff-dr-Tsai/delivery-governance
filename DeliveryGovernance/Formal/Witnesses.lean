import DeliveryGovernance.Tests.Fixtures
import DeliveryGovernance.Runtime.Replay
import DeliveryGovernance.Formal.Invariants

set_option maxRecDepth 100000
set_option maxHeartbeats 10000000

namespace DeliveryGovernance

def directFinal : DeliveryState :=
  match replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.directEvents with
  | .ok state => state
  | .error _ => initialState Fixtures.policy Fixtures.initial

def revalidationFinal : DeliveryState :=
  match replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.revalidationEvents with
  | .ok state => state
  | .error _ => initialState Fixtures.policy Fixtures.initial

theorem witness_direct :
    mkInitialState Fixtures.policy Fixtures.initial = .ok (initialState Fixtures.policy Fixtures.initial) ∧
    replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.directEvents = .ok directFinal ∧
    directFinal.phase = .merged ∧ directFinal.revision = 6 ∧
    directFinal.modelBaselineCommit = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" ∧
    (currentScope directFinal).map EvidenceScope.baselineCommit = some Fixtures.initial.modelBaselineCommit ∧
    (currentScope directFinal).map EvidenceScope.attempt = some 1 ∧
    directFinal.activeReviewEvidence.map ReviewEvidence.sequence = some 4 ∧
    directFinal.activeCiEvidence.map CiEvidence.sequence = some 2 ∧
    directFinal.activeApprovalEvidence.map ApprovalEvidence.sequence = some 5 ∧
    directFinal.mergeRecord.map MergeRecord.mergeSequence = some 6 ∧
    Invariant Fixtures.policy directFinal := by
  repeat' apply And.intro
  all_goals rfl

theorem witness_revalidation :
    mkInitialState Fixtures.policy Fixtures.initial = .ok (initialState Fixtures.policy Fixtures.initial) ∧
    replayEvents Fixtures.policy (initialState Fixtures.policy Fixtures.initial) Fixtures.revalidationEvents = .ok revalidationFinal ∧
    revalidationFinal.phase = .merged ∧ revalidationFinal.revision = 15 ∧
    revalidationFinal.attempt = 2 ∧ revalidationFinal.ciHighWater = some 2 ∧
    revalidationFinal.modelBaselineCommit = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb" ∧
    (currentScope revalidationFinal).map EvidenceScope.baselineCommit = some Fixtures.initial.modelBaselineCommit ∧
    (currentScope revalidationFinal).map EvidenceScope.attempt = some 2 ∧
    revalidationFinal.activeReviewEvidence.map (fun r => r.key.reviewId) = some "r2" ∧
    revalidationFinal.activeCiEvidence.map (fun c => c.key.invocationId) = some "q2" ∧
    revalidationFinal.activeApprovalEvidence.map (fun a => a.key.approvalId) = some "a2" ∧
    revalidationFinal.findings.map (fun f => f.resolutions.map (fun r => r.scope.attempt)) = [[1, 2]] ∧
    usedCiKey revalidationFinal ⟨Fixtures.policy.requiredCiStream, "q0"⟩ = true ∧
    usedReviewKey revalidationFinal ⟨"L", "rejection1"⟩ = true ∧
    usedApprovalKey revalidationFinal ⟨"H", "a1"⟩ = true ∧
    Invariant Fixtures.policy revalidationFinal := by
  repeat' apply And.intro
  all_goals rfl

end DeliveryGovernance
