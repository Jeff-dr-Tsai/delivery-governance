# Onboarding an existing project

Start a new delivery when a project has no trustworthy history under this policy. Historic reports can explain context and guide a new review. Do not backfill earlier approvals, CI results, review passes, or finding resolutions.

## Select the baseline

- If two distinct, meaningful Git versions are available, verify both, record the reason for the comparison, and prepare the original baseline in the initial record. Submit the actual target as a candidate event.
- If only the current commit is known, verify it, use it as the proposed baseline, and start with `events=[]`. Wait for a genuine change before submitting a target. Lean rejects a target equal to the baseline with `targetEqualsBaseline`.
- If the goal is a review of the entire existing codebase, record the scope and results separately. Never invent a parent, a zero commit, or earlier workflow events.

Use the [intake requirements](intake.md) to identify missing inputs. When they are available, [replay the request](event-protocol.md). A successful empty replay reports `DEVELOPING`, `acceptedEventCount=0`, and `canMerge=false`. It establishes only that the model initialized successfully.

## Report gaps

A suitable summary for a project with only a release note and one known version might look like this.

| Item | Available | Remaining work |
|---|---|---|
| Current version | User-supplied commit | Verify repository membership and tested source |
| Historical tests | Release note says tests passed | Locate the original run and artifacts or rerun against an identified scope |
| Identity and policy | No authoritative mapping supplied | Obtain the adopted configuration and developer identity from the operator |
| First delivery | One candidate baseline | Confirm the baseline and wait for an actual target |

Replace these entries with the facts observed. State which actions actually ran, who can resolve each gap, and whether any authoritative history exists. Do not turn missing inputs into a Lean rejection.
