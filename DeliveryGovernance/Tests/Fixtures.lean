import DeliveryGovernance.Core.Model

namespace DeliveryGovernance.Fixtures

-- Typed versions of the two normative traces; generated from explicit fixture data.
def policy : Policy :=
  ⟨"example-v0.3", .sha1, [⟨"D", .agent, [.developer]⟩, ⟨"L", .agent, [.reviewer]⟩, ⟨"H", .human, [.reviewer, .approver]⟩, ⟨"C", .service, [.ci]⟩, ⟨"K", .service, [.controller]⟩], ⟨"C", "required-build"⟩, false⟩

def initial : InitialInput :=
  ⟨"delivery-001", "example-repository", "D", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"⟩

def directEvents : List Event :=
  [⟨"e1", "delivery-001", "D", 0, .submit "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"⟩,
   ⟨"e2", "delivery-001", "C", 1, .passCI ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ ⟨"C", "required-build"⟩ "q0" 0 "ci:q0"⟩,
   ⟨"e3", "delivery-001", "L", 2, .startReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩⟩,
   ⟨"e4", "delivery-001", "L", 3, .passReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ "r1" "review:r1"⟩,
   ⟨"e5", "delivery-001", "H", 4, .approve ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ "a1" ⟨"L", "r1"⟩ ⟨⟨"C", "required-build"⟩, "q0"⟩⟩,
   ⟨"e6", "delivery-001", "K", 5, .merge ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ ⟨"H", "a1"⟩⟩]

def revalidationEvents : List Event :=
  [⟨"e1", "delivery-001", "D", 0, .submit "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"⟩,
   ⟨"e2", "delivery-001", "C", 1, .passCI ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ ⟨"C", "required-build"⟩ "q0" 0 "ci:q0"⟩,
   ⟨"e3", "delivery-001", "L", 2, .startReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩⟩,
   ⟨"e4", "delivery-001", "L", 3, .recordFinding ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ ⟨"f1", .p0, "修正授權檢查並提供驗證證據"⟩⟩,
   ⟨"e5", "delivery-001", "H", 4, .resolveFinding ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ "f1" "resolution:attempt-1"⟩,
   ⟨"e6", "delivery-001", "L", 5, .rejectReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ "rejection1" "架構仍需重新審查"⟩,
   ⟨"e7", "delivery-001", "D", 6, .resubmit ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 1, "example-v0.3"⟩ "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"⟩,
   ⟨"e8", "delivery-001", "H", 7, .startReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩⟩,
   ⟨"e9", "delivery-001", "H", 8, .resolveFinding ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ "f1" "resolution:attempt-2"⟩,
   ⟨"e10", "delivery-001", "H", 9, .passReview ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ "r2" "review:r2"⟩,
   ⟨"e11", "delivery-001", "C", 10, .passCI ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ ⟨"C", "required-build"⟩ "q1" 1 "ci:q1"⟩,
   ⟨"e12", "delivery-001", "H", 11, .approve ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ "a1" ⟨"H", "r2"⟩ ⟨⟨"C", "required-build"⟩, "q1"⟩⟩,
   ⟨"e13", "delivery-001", "C", 12, .passCI ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ ⟨"C", "required-build"⟩ "q2" 2 "ci:q2"⟩,
   ⟨"e14", "delivery-001", "H", 13, .approve ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ "a2" ⟨"H", "r2"⟩ ⟨⟨"C", "required-build"⟩, "q2"⟩⟩,
   ⟨"e15", "delivery-001", "K", 14, .merge ⟨"delivery-001", "example-repository", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", 2, "example-v0.3"⟩ ⟨"H", "a2"⟩⟩]

end DeliveryGovernance.Fixtures
