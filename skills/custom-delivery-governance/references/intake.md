# Delivery intake

## Establish the scope

Use authorized Git access to resolve a branch or tag to an immutable commit. Record the repository ID, root or exported snapshot, object format, real baseline and target commits, delivery ID, and responsible developer. Document the requested changes and exclusions. Verify Git object membership, ancestry when required, and the mapping from tested artifacts to the commit outside Lean.

The initial record contains exactly `deliveryId`, `repositoryId`, `developerId`, and `modelBaselineCommit`. Use the original values for an existing delivery. Obtain its complete accepted event array and input digests from the authoritative store. If a project has no governed history, see [onboarding](legacy-onboarding.md).

## Check the operator's inputs

Use the [configuration template](../examples/trust-config.proposed.json) only to identify required fields. The operator supplies an independently recorded SHA-256 of the configuration and maintains these inputs outside both the skill and the governed repository or export.

| Input | Required for live invocation |
|---|---|
| Trust configuration | `custom-delivery-governance/trust/1`, `status=ADOPTED`, a nonblank `adoptedBy`, and `testOnly=false` |
| Repository | Stable ID matching the initial record and an existing absolute directory on the execution host |
| Policy | Absolute path to the policy object and its SHA-256. The policy fixes the actor registry, required CI stream, object format, and role requirements. |
| Lean executable | Absolute path, binary SHA-256, full engine program commit, and accepted engine source digest |
| Engine acceptance receipt | Absolute path and SHA-256. The receipt must report `PASS`, `READY_FOR_REVIEW`, `testOnly=false`, and the configured engine source digest. |
| Timeout | `limits.timeoutSeconds` from 1 through 3600 |

Use lowercase hexadecimal digests. Never replace an expected digest with one calculated from a changed candidate just to make a check succeed. Never promote a sample configuration to an adopted one.

The operator establishes the association between the reviewed source, binary, runtime, and receipt. The helper checks pins and detects some changes during invocation. It provides no OS isolation, identity service, or signing mechanism. An engine acceptance receipt covers the engine itself. A delivery still needs its own review, CI, and human approval.

## Try a synthetic delivery

For a demonstration only, run a locally reviewed v0.3.0 CLI against a bundled example from the skill directory. This assumes the executable is available as `delivery-governance`. Otherwise substitute its explicit path. Label the result as a demonstration and keep it separate from real evidence.

```text
delivery-governance replay --input examples/normal-delivery.json
```

| Synthetic example | Expected model outcome |
|---|---|
| [Normal delivery](../examples/normal-delivery.json) | 5 events, `ACCEPT`, `REVIEW_PASSED`, `canMerge=true`. Stops before the model merge. |
| [Revalidation](../examples/revalidation.json) | 15 events, `ACCEPT`, `MERGED`, `canMerge=false`. A second CI pass requires fresh approval. |
| [First intake](../examples/legacy-onboarding.json) | 0 events, `ACCEPT`, `DEVELOPING`, `canMerge=false`. Initialization only. |

The actors, commit IDs, evidence references, policy, and human approvals in these examples are fictional. For a real delivery use [pinned assembly and invocation](event-protocol.md) and the operator's own inputs.
