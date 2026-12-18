import DeliveryGovernance.Core.Step

namespace DeliveryGovernance

def canMergeBool (p : Policy) (s : DeliveryState) : Bool := decide (CanMerge p s)

def checkEnvelope (p : Policy) (s : DeliveryState) (e : Event) : Except GovernanceError Unit :=
  if s.phase = .merged then .error .alreadyMerged
  else if validIdentifier e.eventId ≠ true ∨ validIdentifier e.deliveryId ≠ true ∨
      validIdentifier e.actorId ≠ true then .error .invalidIdentifier
  else if e.deliveryId ≠ s.deliveryId then .error .wrongDelivery
  else if (lookupActor p e.actorId).isSome ≠ true then .error .unknownActor
  else if usedEventId s e.eventId ≠ false then .error .duplicateEventId
  else if e.expectedRevision ≠ s.revision then .error .revisionMismatch
  else .ok ()

def checkPhase (s : DeliveryState) (payload : EventPayload) : Except GovernanceError Unit :=
  if PhaseAllowed s payload then .ok () else .error .invalidPhase

def checkActor (p : Policy) (s : DeliveryState) (e : Event) : Except GovernanceError Unit :=
  match e.payload with
  | .submit _ | .resubmit _ _ =>
      if hasRole p e.actorId .developer ≠ true then .error .unauthorizedActor
      else if e.actorId ≠ s.developerId then .error .wrongDeveloper else .ok ()
  | .startReview _ | .recordFinding _ _ | .resolveFinding _ _ _
  | .passReview _ _ _ | .rejectReview _ _ _ =>
      if hasRole p e.actorId .reviewer ≠ true then .error .unauthorizedActor
      else if e.actorId = s.developerId then .error .selfReviewForbidden else .ok ()
  | .passCI _ _ _ _ _ | .failCI _ _ _ _ _ =>
      if hasRole p e.actorId .ci ≠ true then .error .unauthorizedActor else .ok ()
  | .approve _ _ _ _ | .revokeApproval _ _ _ =>
      if (lookupActor p e.actorId).map ActorEntry.kind ≠ some .human then .error .nonHumanApprover
      else if hasRole p e.actorId .approver ≠ true then .error .unauthorizedActor
      else if e.actorId = s.developerId then .error .selfApprovalForbidden else .ok ()
  | .merge _ _ =>
      if hasRole p e.actorId .controller ≠ true then .error .unauthorizedActor else .ok ()

def checkScope (p : Policy) (s : DeliveryState) (payload : EventPayload) : Except GovernanceError Unit :=
  match payload.scope? with
  | none => .ok ()
  | some scope =>
      if currentScope s ≠ some scope then .error .scopeMismatch
      else if validScope p scope ≠ true then .error .invalidInternalState
      else .ok ()

def applyPayload (p : Policy) (s : DeliveryState) (e : Event) : Except GovernanceError DeliveryState :=
  match e.payload with
  | .submit target =>
      if s.attempt ≠ 0 ∨ s.targetCommit ≠ none ∨ s.mergeRecord ≠ none then .error .invalidInternalState
      else if validCommit p.objectFormat target ≠ true then .error .invalidCommit
      else if target = s.modelBaselineCommit then .error .targetEqualsBaseline
      else .ok (submitEffect s e target)
  | .resubmit _ target =>
      if validCommit p.objectFormat target ≠ true then .error .invalidCommit
      else if target = s.modelBaselineCommit then .error .targetEqualsBaseline
      else .ok (resubmitEffect s e target)
  | .startReview _ => .ok (startReviewEffect s e)
  | .recordFinding scope finding =>
      if validIdentifier finding.findingId ≠ true then .error .invalidIdentifier
      else if nonBlank finding.description ≠ true then .error .emptyReason
      else if lookupFinding s finding.findingId ≠ none then .error .duplicateFindingId
      else .ok (recordFindingEffect s e scope finding)
  | .resolveFinding scope id ref =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else if nonBlank ref ≠ true then .error .emptyReason
      else match lookupFinding s id with
        | none => .error .findingNotFound
        | some finding =>
            if isResolvedFor finding scope ≠ false then .error .duplicateResolution
            else .ok (resolveFindingEffect s e scope id ref)
  | .passReview scope id ref =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else if nonBlank ref ≠ true then .error .emptyReason
      else if noBlockers s scope ≠ true then .error .unresolvedBlockers
      else if usedReviewKey s ⟨e.actorId, id⟩ ≠ false then .error .duplicateEvidenceId
      else .ok (passReviewEffect s e scope id ref)
  | .rejectReview _ id reason =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else if nonBlank reason ≠ true then .error .emptyReason
      else if usedReviewKey s ⟨e.actorId, id⟩ ≠ false then .error .duplicateEvidenceId
      else .ok (rejectReviewEffect s e)
  | .passCI scope stream id ordinal ref =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else if nonBlank ref ≠ true then .error .emptyReason
      else if stream ≠ p.requiredCiStream then .error .wrongCiStream
      else if usedCiKey s ⟨stream, id⟩ ≠ false then .error .duplicateEvidenceId
      else if ¬NewerCi s ordinal then .error .staleCiOrdinal
      else .ok (ciEffect s e scope stream id ordinal ref .pass)
  | .failCI scope stream id ordinal ref =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else if nonBlank ref ≠ true then .error .emptyReason
      else if stream ≠ p.requiredCiStream then .error .wrongCiStream
      else if usedCiKey s ⟨stream, id⟩ ≠ false then .error .duplicateEvidenceId
      else if ¬NewerCi s ordinal then .error .staleCiOrdinal
      else .ok (ciEffect s e scope stream id ordinal ref .fail)
  | .approve scope id reviewRef ciRef =>
      if validIdentifier id ≠ true then .error .invalidIdentifier
      else match s.activeReviewEvidence with
        | none => .error .missingReview
        | some review => match s.activeCiEvidence with
          | none => .error .missingCi
          | some ci =>
              if ci.result ≠ .pass then .error .ciNotPassed
              else if noBlockers s scope ≠ true then .error .unresolvedBlockers
              else if reviewRef ≠ review.key ∨ ciRef ≠ ci.key then .error .evidenceReferenceMismatch
              else if s.activeApprovalEvidence ≠ none then .error .approvalAlreadyExists
              else if usedApprovalKey s ⟨e.actorId, id⟩ ≠ false then .error .duplicateEvidenceId
              else if ¬DistinctAllowed p e.actorId review.reviewerId then .error .distinctReviewerApproverRequired
              else .ok (approveEffect s e scope id reviewRef ciRef)
  | .revokeApproval _ approvalRef reason =>
      if nonBlank reason ≠ true then .error .emptyReason
      else match s.activeApprovalEvidence with
        | none => .error .approvalNotFound
        | some approval =>
            if approvalRef ≠ approval.key then .error .evidenceReferenceMismatch
            else if e.actorId ≠ approval.approvedBy then .error .notOriginalApprover
            else .ok (revokeApprovalEffect s e)
  | .merge scope approvalRef =>
      match s.activeReviewEvidence with
      | none => .error .missingReview
      | some review => match s.activeCiEvidence with
        | none => .error .missingCi
        | some ci =>
            if ci.result ≠ .pass then .error .ciNotPassed
            else if noBlockers s scope ≠ true then .error .unresolvedBlockers
            else match s.activeApprovalEvidence with
              | none => .error .approvalNotFound
              | some approval =>
                  if approvalRef ≠ approval.key then .error .evidenceReferenceMismatch
                  else if ¬CanMerge p s then .error .invalidInternalState
                  else .ok (mergeEffect s e scope review ci approval)

def applyEvent (p : Policy) (s : DeliveryState) (e : Event) : Except GovernanceError DeliveryState := do
  checkEnvelope p s e
  checkPhase s e.payload
  checkActor p s e
  checkScope p s e.payload
  applyPayload p s e

end DeliveryGovernance
