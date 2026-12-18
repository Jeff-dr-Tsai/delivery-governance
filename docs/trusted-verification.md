# Independent verification of an engine release

Use this procedure when deciding whether to trust a particular source snapshot of **the governance engine**. For ordinary delivery requests, use the [CLI](contract-decisions.md) with the engine your organization has already reviewed.

A source checkout can report its own test results. Independent verification adds a launcher, baseline, runtime and expected hashes controlled by an operator outside that checkout. This repository supplies review materials. It does not ship an organization's adopted configuration or a release receipt.

## 1. Prepare a proposal

Start from the exact candidate tree to be reviewed. Use [verification.md](verification.md) for local checks and baseline preparation. Check that `verification/protected-files.json` and `verification/spec-baseline.proposed.json` represent the intended source files. Inventory hashes depend on file contents, including line endings. Local changes and extra files outside the verifier's exclusions can change the result even if the Git commit ID stays the same.

Use a fresh output directory outside the checkout. From the candidate root, this command prepares review materials without configuring a runtime.

```sh
python -B scripts/build_trusted_bundle.py --output ../runner-proposal --baseline verification/spec-baseline.proposed.json
```

The bundle includes `trusted_launcher.py`, `runner_entry.py`, both proposed JSON files, `bundle-manifest.json` and `BOOTSTRAP.txt`. Its runtime status is `UNCONFIGURED`. The included hashes and command are aids for review. A trusted operator must verify them independently.

## 2. Include the external runtimes

Use a dedicated Python 3.12 virtual environment with the [verification dependencies](../requirements-verification.txt) installed. Keep its base installation, environment and [Lean toolchain](toolchain.md) outside the candidate. None of those roots may contain the candidate. Use regular files, as the inventory rejects symbolic links and junctions inside the inspected trees. Check your environment layout before adopting it.

For a configured proposal, pass **all five** runtime options to the [bundle builder](../scripts/build_trusted_bundle.py). This PowerShell 7 example reads absolute paths from the operator's environment. `DG_PYTHON_BASE` is the base interpreter's `sys.base_prefix` directory. `DG_PYTHON_ENV` contains `pyvenv.cfg`, and `DG_PYTHON_EXE` points to the environment's interpreter. `DG_LEAN_ROOT` contains the distribution, and `DG_LAKE_EXE` points to its Lake executable. Choose a new output location if a previous proposal exists.

```powershell
$bundleArgs = @(
    '-B', 'scripts/build_trusted_bundle.py'
    '--output', '../configured-runner-proposal'
    '--baseline', 'verification/spec-baseline.proposed.json'
    '--python-base', $env:DG_PYTHON_BASE
    '--python-environment', $env:DG_PYTHON_ENV
    '--python-executable', $env:DG_PYTHON_EXE
    '--lean-root', $env:DG_LEAN_ROOT
    '--lake', $env:DG_LAKE_EXE
)
python @bundleArgs
if ($LASTEXITCODE -ne 0) { throw 'Failed to build the runner proposal' }
```

The builder records the environment's observed Python version, executable and base prefix. It inventories both Python roots and Lean. The base inventory excludes `site-packages` and `dist-packages`. The isolated runner appends only the pinned environment's package directories, without executing site customization or `.pth` hooks.

The default budgets are 7,200 seconds for mutation testing and 10,800 seconds for the entire verification subprocess. Override them at proposal time with `--mutation-timeout-seconds` and `--verification-timeout-seconds`. Both values must be integers from 1 through 86,400, with the verification budget strictly larger. Preflight and snapshot copying occur before the subprocess timer. A timeout fails the run.

## 3. Have an independent operator adopt the reviewed inputs

1. Review the rules, proof obligations, full source inventory, verifier implementation, runner entry, launcher, deployment paths, runtime inventories and timeouts. Establish who can authorize changes to these inputs.
2. Keep the original proposals. After approval, create an external baseline copy with `status` set to `ADOPTED` and `adoptedBy` set to the actual adopter's nonblank identifier. Preserve the reviewed file inventory. Calculate the SHA-256 of this finalized baseline.
3. Create an external runner configuration from the configured proposal. Update `baseline.path` and `baseline.sha256` to the adopted baseline. Check the paths and hashes for the launcher and runner entry, runtime bindings and package directories. Set `runDirectory` to a dedicated writable location outside both the candidate and the pinned runtimes. Use a short path on Windows to leave room for nested build and control-test directories.
4. Record the runner configuration's own `status` and `adoptedBy` after its approval. Make `testOnly` explicitly `false` for a real run. Store the finalized configuration digest, launcher digest, bootstrap interpreter digest and invocation in operator-controlled settings. The launcher expects lowercase hexadecimal SHA-256 values.
5. Protect the bootstrap command, shell, Python installation, adopted files, runtimes and execution workspace from replacement by the candidate during verification. A directory boundary alone cannot enforce this. Revisit adoption if the reviewed bytes or configured budgets change.

The adoption fields record an external decision. The launcher checks their format but cannot authenticate the adopter. The runner configuration uses `delivery-governance/trusted-runner/0.3`. The [agent helper configuration](agent-skill.md) serves a different purpose and cannot replace it.

## 4. Launch from the trusted environment

Use a trusted shell and a Python interpreter outside the candidate. In this PowerShell 7 example, set the four path variables and three expected digests through the independent operator configuration. Never derive expected hashes from the checkout being checked.

```powershell
$ErrorActionPreference = 'Stop'
$trustedPython = $env:DG_BOOTSTRAP_PYTHON
$trustedLauncher = $env:DG_EXTERNAL_LAUNCHER
$trustedConfig = $env:DG_ADOPTED_CONFIG
$candidatePath = $env:DG_CANDIDATE
$expectedPython = $env:DG_BOOTSTRAP_PYTHON_SHA256
$expectedLauncher = $env:DG_EXTERNAL_LAUNCHER_SHA256
$expectedConfig = $env:DG_ADOPTED_CONFIG_SHA256

if ((Get-FileHash -LiteralPath $trustedPython -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expectedPython) {
    throw 'Bootstrap Python digest mismatch'
}
if ((Get-FileHash -LiteralPath $trustedLauncher -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expectedLauncher) {
    throw 'Launcher digest mismatch'
}
if ((Get-FileHash -LiteralPath $trustedConfig -Algorithm SHA256).Hash.ToLowerInvariant() -cne $expectedConfig) {
    throw 'Runner configuration digest mismatch'
}

$launcherArgs = @(
    '-I', '-S', $trustedLauncher
    '--candidate', $candidatePath
    '--trust-config', $trustedConfig
    '--trust-config-sha256', $expectedConfig
)
& $trustedPython @launcherArgs
if ($LASTEXITCODE -ne 0) { throw 'External verification failed. Preserve the output and run directory.' }
```

For a preflight run, append `--check-only` to the invocation. A successful preflight returns `TRUST_INPUTS_VERIFIED` and leaves delivery status at `NOT_READY`. It does not build or check the engine.

## 5. Inspect the receipt and evidence

The [launcher](../scripts/trusted_launcher.py) checks the adopted inputs and full candidate inventory without importing candidate code. For a full run, it copies the reviewed files into a new external snapshot, checks their bytes again and starts the [runner entry](../scripts/runner_entry.py) with an isolated Python environment. The snapshot excludes checkout caches such as `.lake`, `.venv` and `__pycache__`. The runner checks the verifier script and its neighboring helpers against their expected hashes.

The launcher reports a unique run ID. Preserve its standard output even on failure. A rejection during early preflight can occur before a run directory exists. For a completed run inspect these paths under `runDirectory/<runId>/`.

| Artifact | What to check |
| --- | --- |
| `receipt.json` | Status, delivery status, `testOnly`, run ID, source digest, configuration and baseline hashes, and the verification report reference. |
| `runner.stdout.log` and `runner.stderr.log` | Runner output and diagnostics, including partial logs on timeout. |
| `source/verification/results/runs/<runId>/verification.json` | Stage results, bound run and source, timeout configuration and source preservation. |
| `contracts.json` and `mutation/baseline-contracts.json` under the report directory | Separate reports for CLI integration and the mutation baseline. The mutation stage checks that the earlier report stayed unchanged. |

For a real run, look for `status=PASS`, `deliveryStatus=READY_FOR_REVIEW` and `testOnly=false` in the external receipt. The launcher requires exit 0, `checksPassed=true`, eleven passing stage records, the expected run and source binding, matching mutation timeout and an unchanged source inventory. The inner report retains `deliveryStatus=NOT_READY` by design.

Synthetic [launcher tests](../scripts/test_trusted_launcher.py) exercise rejection paths and isolation using test fixtures. They cannot supply an engine release receipt. A successful release check still leaves human approval, distribution of a trusted binary and any real repository merge to the operator. See [trust boundaries](trust-boundary.md).
