import DeliveryGovernance.Core.Model

namespace DeliveryGovernance

def initialState (policy : Policy) (input : InitialInput) : DeliveryState :=
  { deliveryId := input.deliveryId,
    repositoryId := input.repositoryId,
    developerId := input.developerId,
    policyVersion := policy.policyVersion,
    phase := .developing,
    modelBaselineCommit := input.modelBaselineCommit,
    targetCommit := none,
    attempt := 0,
    findings := [],
    activeReviewEvidence := none,
    activeCiEvidence := none,
    activeApprovalEvidence := none,
    ciHighWater := none,
    mergeRecord := none,
    auditTrail := [] }

def InitialStateValid (policy : Policy) (input : InitialInput) (state : DeliveryState) : Prop :=
  validPolicy policy = true ∧ validInitialInput policy input = true ∧ state = initialState policy input

def mkInitialState (policy : Policy) (input : InitialInput) : Except GovernanceError DeliveryState :=
  if !validPolicy policy then .error .invalidPolicy
  else if !validIdentifier input.deliveryId || !validIdentifier input.repositoryId ||
      !validIdentifier input.developerId then .error .invalidIdentifier
  else if !validCommit policy.objectFormat input.modelBaselineCommit then .error .invalidCommit
  else if !validInitialInput policy input then .error .invalidInitialInput
  else .ok (initialState policy input)

end DeliveryGovernance
