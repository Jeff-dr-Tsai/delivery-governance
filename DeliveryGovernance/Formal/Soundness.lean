import DeliveryGovernance.Runtime.Replay

namespace DeliveryGovernance

theorem canMergeBool_correct (p : Policy) (s : DeliveryState) :
    canMergeBool p s = true ↔ CanMerge p s := by
  simp [canMergeBool]

theorem checkEnvelope_correct (p : Policy) (s : DeliveryState) (e : Event) :
    checkEnvelope p s e = .ok () ↔ EnvelopeAllowed p s e := by
  grind [checkEnvelope, EnvelopeAllowed]

theorem checkPhase_correct (s : DeliveryState) (payload : EventPayload) :
    checkPhase s payload = .ok () ↔ PhaseAllowed s payload := by
  simp [checkPhase]

theorem checkActor_correct (p : Policy) (s : DeliveryState) (e : Event) :
    checkActor p s e = .ok () ↔ ActorAllowed p s e := by
  cases h : e.payload <;> simp only [checkActor, h]
  all_goals repeat' split <;> simp_all [ActorAllowed]

theorem checkScope_correct (p : Policy) (s : DeliveryState) (payload : EventPayload) :
    checkScope p s payload = .ok () ↔ ScopeAllowed p s payload := by
  grind [checkScope, ScopeAllowed]

theorem applyPayload_sound (p : Policy) (s : DeliveryState) (e : Event) (t : DeliveryState)
    (envelope : EnvelopeAllowed p s e) (phase : PhaseAllowed s e.payload)
    (actor : ActorAllowed p s e) (scope : ScopeAllowed p s e.payload)
    (result : applyPayload p s e = .ok t) : Step p s e t := by
  cases payload : e.payload
  all_goals simp only [applyPayload, payload] at result
  all_goals grind [Step.submit, Step.resubmit, Step.startReview, Step.recordFinding,
    Step.resolveFinding, Step.passReview, Step.rejectReview, Step.passCI, Step.failCI,
    Step.approve, Step.revokeApproval, Step.merge]

theorem applyEvent_sound (p : Policy) (s : DeliveryState) (e : Event) (t : DeliveryState)
    (result : applyEvent p s e = .ok t) : Step p s e t := by
  cases envelope : checkEnvelope p s e with
  | error err => simp [applyEvent, envelope, Bind.bind, Except.bind] at result
  | ok value =>
    cases value
    cases phase : checkPhase s e.payload with
    | error err => simp [applyEvent, envelope, phase, Bind.bind, Except.bind] at result
    | ok value =>
      cases value
      cases actor : checkActor p s e with
      | error err => simp [applyEvent, envelope, phase, actor, Bind.bind, Except.bind] at result
      | ok value =>
        cases value
        cases scope : checkScope p s e.payload with
        | error err => simp [applyEvent, envelope, phase, actor, scope, Bind.bind, Except.bind] at result
        | ok value =>
          cases value
          simp only [applyEvent, envelope, phase, actor, scope, Bind.bind, Except.bind] at result
          exact applyPayload_sound p s e t ((checkEnvelope_correct p s e).mp envelope)
            ((checkPhase_correct s e.payload).mp phase) ((checkActor_correct p s e).mp actor)
            ((checkScope_correct p s e.payload).mp scope) result

theorem Step.envelope {p : Policy} {s t : DeliveryState} {e : Event}
    (step : Step p s e t) : EnvelopeAllowed p s e := by
  cases step <;> assumption

theorem Step.phase {p : Policy} {s t : DeliveryState} {e : Event}
    (step : Step p s e t) : PhaseAllowed s e.payload := by
  cases step <;> assumption

theorem Step.actor {p : Policy} {s t : DeliveryState} {e : Event}
    (step : Step p s e t) : ActorAllowed p s e := by
  cases step <;> assumption

theorem Step.scope {p : Policy} {s t : DeliveryState} {e : Event}
    (step : Step p s e t) : ScopeAllowed p s e.payload := by
  cases step <;> assumption

theorem applyPayload_complete (p : Policy) (s : DeliveryState) (e : Event) (t : DeliveryState)
    (step : Step p s e t) : applyPayload p s e = .ok t := by
  cases step <;> simp_all [applyPayload]
  all_goals grind [CanMerge, ScopeAllowed, EventPayload.scope?]

theorem applyEvent_complete (p : Policy) (s : DeliveryState) (e : Event) (t : DeliveryState)
    (step : Step p s e t) : applyEvent p s e = .ok t := by
  have envelope := (checkEnvelope_correct p s e).mpr step.envelope
  have phase := (checkPhase_correct s e.payload).mpr step.phase
  have actor := (checkActor_correct p s e).mpr step.actor
  have scope := (checkScope_correct p s e.payload).mpr step.scope
  simpa [applyEvent, envelope, phase, actor, scope, Bind.bind, Except.bind] using applyPayload_complete p s e t step

theorem applyEvent_deterministic (p : Policy) (s : DeliveryState) (e : Event) (t₁ t₂ : DeliveryState)
    (first : Step p s e t₁) (second : Step p s e t₂) : t₁ = t₂ := by
  have one := applyEvent_complete p s e t₁ first
  have two := applyEvent_complete p s e t₂ second
  exact Except.ok.inj (one.symm.trans two)

end DeliveryGovernance
