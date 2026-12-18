import DeliveryGovernance.Runtime.Init
import DeliveryGovernance.Formal.Invariants

namespace DeliveryGovernance

theorem initial_invariant (p : Policy) (input : InitialInput)
    (hp : validPolicy p = true) (hi : validInitialInput p input = true) :
    Invariant p (initialState p input) := by
  simp_all [Invariant, identityConsistent, phaseConsistent, auditConsistent,
    findingsConsistent, activeReviewConsistent, activeCiConsistent,
    activeApprovalConsistent, mergeConsistent, initialState, validInitialInput,
    historyCiHighWater, unique] <;> decide

theorem mkInitialState_valid (p : Policy) (input : InitialInput) (s : DeliveryState)
    (h : mkInitialState p input = .ok s) : InitialStateValid p input s := by
  unfold mkInitialState at h
  split at h
  · simp_all
  · split at h
    · simp_all
    · split at h
      · simp_all
      · split at h <;> simp_all [InitialStateValid]

theorem mkInitialState_sound (p : Policy) (input : InitialInput) (s : DeliveryState)
    (h : mkInitialState p input = .ok s) : InitialStateValid p input s ∧ Invariant p s := by
  have valid := mkInitialState_valid p input s h
  refine ⟨valid, ?_⟩
  obtain ⟨hp, hi, rfl⟩ := valid
  exact initial_invariant p input hp hi

end DeliveryGovernance
