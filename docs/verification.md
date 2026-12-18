# Checking a checkout

To evaluate a delivery, use the [CLI](contract-decisions.md). The steps below check the governance software itself. Run them at the repository root with the [pinned Lean toolchain](toolchain.md). Keep generated reports and external trust settings out of the tracked source tree.

## Development checks

Create a Python 3.12 environment with `python -m venv .venv`. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run the following.

```sh
python -m pip install -r requirements-verification.txt
python -B scripts/check.py
```

Supply `--lake PATH` if Lake is outside your current search path. This command checks the dependency and Lean versions, builds the core and proof targets, audits the project proofs, runs the toolchain probe and core tests, verifies the JSON contracts against the compiled CLI, and runs the skill tests with that executable. It leaves a unique log directory under `verification/results/runs/`. Inspect `development-checks.json`, `proof-audit.json`, `contracts.json` and `skill.log` there.

The [manual GitHub Actions workflow](../.github/workflows/checks.yml) invokes the same development checks on Windows. It has read-only repository access. Neither path issues a release receipt.

### Inspect the proofs separately

```sh
lake build DeliveryGovernance delivery-governance core-tests toolchain-probe proof-audit DeliveryGovernance.Formal.All
lake exe toolchain-probe
lake exe core-tests
lake exe proof-audit verification/required-theorems.json
```

The [theorem manifest](../verification/required-theorems.json) uses stable clause IDs. Use this table to find the corresponding statements. [SpecLock](../DeliveryGovernance/Formal/SpecLock.lean) checks the required signatures.

| Clause | Obligations | Starting point |
| --- | --- | --- |
| 16.1 | Initialization, single-step correctness, deterministic execution and invariant preservation | [Soundness](../DeliveryGovernance/Formal/Soundness.lean) and [preservation](../DeliveryGovernance/Formal/TotalPreservation.lean) |
| 16.2 | Replay safety, reachability and the exact audit sequence | [Safety](../DeliveryGovernance/Formal/Safety.lean) and [replay](../DeliveryGovernance/Formal/Replay.lean) |
| 16.3 | History preservation, invalidation, baseline changes and terminal states | [Trace](../DeliveryGovernance/Formal/Trace.lean) and [replay](../DeliveryGovernance/Formal/Replay.lean) |
| 16.4 | Evidence supporting active approvals and completed model merges | [Provenance](../DeliveryGovernance/Formal/Provenance.lean) |
| 16.5 | Two concrete successful executions checked by Lean | [Witnesses](../DeliveryGovernance/Formal/Witnesses.lean) |

The [invariant guide](invariants.md) explains the eight reported checks. The [test manifest](../fixtures/manifest.json) maps positive, negative and regression cases to explicit expected outputs. The malformed files under `fixtures/raw/` are intentional decoder tests.

### Additional controls

```sh
python -B scripts/test_trusted_launcher.py
python -B scripts/test_verification_timeouts.py
python -B scripts/test_report_retention.py --exe .lake/build/bin/delivery-governance
```

On Windows use `.lake/build/bin/delivery-governance.exe` for the last argument. The launcher controls build synthetic, test-only bundles in a sibling work directory. The retention check runs the CLI contract suite twice and verifies that the second report preserves the first. These controls can be slower than a direct replay.

## Check the proposed source baseline

The protected list covers the source, proof definitions, tests, skill and documentation. A proposed baseline records their SHA-256 values. A fresh checkout uses LF endings. Generate a comparison file outside the repository, then compare it with the committed proposal.

```sh
python -B scripts/verify.py --propose-baseline ../baseline-review.json
git diff --no-index -- verification/spec-baseline.proposed.json ../baseline-review.json
```

An empty diff means the proposals match. This is a reproducibility check. An independent operator must still review and adopt any trusted baseline.

If you intentionally changed the source set, inspect all local files first. The inventory can include files ignored by Git. The verifier excludes its own generated artifacts, dependency trees and caches according to [the inventory rules](../scripts/verify.py). Run `python -B scripts/update_protected_list.py` to regenerate the list, then produce a proposal at a new path. Review the diff before replacing a tracked proposal. Keep previous adopted inputs outside the candidate.

## Full verification and mutation tests

```sh
python -B scripts/verify.py --development --mutation-timeout-seconds 7200
```

This longer command cleans the build, runs independent checks where possible and tests deliberate changes in isolated copies. Avoid concurrent builds in that checkout. Without an adopted baseline, the protection stage remains `NOT_RUN`. Development mode deliberately returns nonzero with `NOT_READY` even when the individual executable checks pass. Review each stage and preserve partial, failed and timed-out runs.

For a formal engine release, follow the [external verification procedure](trusted-verification.md). Only the independently adopted launcher can issue a release receipt. It must validate the exact source and runtime inputs and observe all eleven stages passing in one run.
