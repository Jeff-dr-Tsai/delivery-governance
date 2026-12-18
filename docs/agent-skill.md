# Give the workflow to an AI agent

The [custom-delivery-governance skill](../skills/custom-delivery-governance/SKILL.md) is a portable directory of instructions, examples and Python helpers. It can be used without a cloud account, a specific chat product or a particular Git provider. An agent with read-only access can prepare an intake report. Running the helpers requires local process and file access.

## Install or share

Copy the complete [skill directory](../skills/custom-delivery-governance/) from a reviewed checkout into a location your agent can read. If your host discovers skills, use its skill directory and keep the folder name `custom-delivery-governance`. Otherwise tell the agent to open `SKILL.md` there and resolve references relative to that file. Keep `references/`, `examples/`, `scripts/`, `tests/` and the [license](../skills/custom-delivery-governance/LICENSE) together.

To package just the committed skill, run this in the repository root. Use an unused output path outside the checkout.

```sh
git archive --format=zip --prefix=custom-delivery-governance/ --output=../custom-delivery-governance-v0.3.0.zip HEAD:skills/custom-delivery-governance
```

The package does not contain a Lean executable, live credentials, adopted policy or project evidence.

## Try it locally

After [building the CLI](toolchain.md), run these two synthetic examples from the repository root.

```sh
lake exe delivery-governance validate --input skills/custom-delivery-governance/examples/legacy-onboarding.json
lake exe delivery-governance validate --input skills/custom-delivery-governance/examples/normal-delivery.json
```

Both return `ACCEPT`. The first initializes a delivery with zero events and no merge eligibility. The second stops after five events with a matching review, passing CI result and human approval, so `summary.canMerge` is true. No real approval or merge takes place.

## Start a conversation

> Read the custom-delivery-governance skill. Use onboarding mode for the repository in this workspace. Resolve the supplied release tag to a commit. Separate historical notes from evidence you can verify. Report any missing inputs before proposing a governance event.

For a handoff, **AI-agent-1** can collect a pinned diff and a developer's change summary. **AI-agent-2** can independently review that same commit, verify the CI artifacts and report any findings. These are example task labels. The operator must connect them to authenticated actors in the policy. The delivery's developer cannot review their own work. Only an authorized human may approve.

| Mode | Useful result |
| --- | --- |
| `intake` | A fixed repository, baseline, target, developer and list of missing inputs |
| `onboarding` | A starting point for an existing project without inventing historical approvals |
| `review` | Findings tied to exact source and artifact references |
| `revalidation` | A new attempt with fresh review, resolution and CI evidence |
| `finalize` | Latest engine decision, human authorization and external merge status reported separately |

## Use it on a real project

1. Have the operator verify the engine release and pin its executable, policy, runtime and [acceptance receipt](trusted-verification.md). The [configuration example](../skills/custom-delivery-governance/examples/trust-config.proposed.json) is deliberately incomplete. A live configuration uses `custom-delivery-governance/trust/1` outside the skill and the governed project. Supply its SHA-256 through a separate trusted channel.
2. Obtain the initial record, complete accepted event list and their expected digests. Keep candidate events separate. [Prepare and replay the request](../skills/custom-delivery-governance/references/event-protocol.md) with Python 3.12 or later. The helpers use only the standard library.
3. [Verify artifacts](../skills/custom-delivery-governance/references/evidence-protocol.md) against the current scope. On a mismatch, preserve the failed observation. Check the original producer and outcome independently.
4. Preserve the raw response and exit code. A trusted external controller handles persistent history and any real merge. See [approval and merge](../skills/custom-delivery-governance/references/approval-merge.md) for the checks to make before proceeding.

If the agent cannot execute the CLI, it can still organize evidence and draft a request. Report the engine as unexecuted and leave the decision open.
