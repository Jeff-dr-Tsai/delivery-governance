import DeliveryGovernance.Runtime.Apply
import DeliveryGovernance.Runtime.Init

namespace DeliveryGovernance

def replayFrom (p : Policy) (s : DeliveryState) (index : Nat) :
    List Event → Except ReplayError DeliveryState
  | [] => .ok s
  | e :: events =>
      match applyEvent p s e with
      | .error error => .error ⟨index, e.eventId, error, index⟩
      | .ok next => replayFrom p next (index + 1) events

def replayEvents (p : Policy) (s : DeliveryState) (events : List Event) :
    Except ReplayError DeliveryState := replayFrom p s 0 events

end DeliveryGovernance
