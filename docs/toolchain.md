# Lean toolchain and Python dependencies

The [toolchain file](../lean-toolchain) pins `leanprover/lean4:v4.36.0`. Use the matching Lake from the same distribution. The CLI and proofs use Lean's own libraries. They do not require Mathlib or Python.

## Build the CLI

If the pinned toolchain is already available, run these commands from the repository root.

```sh
lake env lean --version
lake build delivery-governance toolchain-probe
lake exe toolchain-probe
lake exe delivery-governance validate --input examples/direct.json
```

The [probe](../Tools/ToolchainProbe.lean) checks that the toolchain rejects duplicate JSON keys at the top level, in nested objects and after decoding Unicode escapes. It also checks that a natural number larger than the exact range of a binary floating-point value survives a round trip, and that negative and fractional values fail natural-number decoding.

## Optional local installers

Choose the script matching your platform. Each downloads a specific [Lean release archive](https://github.com/leanprover/lean4/releases/tag/v4.36.0), checks its SHA-256 and extracts it if the installation directory does not already exist. Start with a fresh destination to get an installation from the checked archive. The scripts print version information. The commands below make the local tools available in the current shell.

### Windows x86-64 with PowerShell 7

```powershell
./scripts/bootstrap-toolchain.ps1
$env:PATH = (Join-Path $PWD '.tools/lean-4.36.0-windows/bin') + [IO.Path]::PathSeparator + $env:PATH
```

### Linux x86-64 with Bash

The installer uses `curl`, `sha256sum`, and `tar` with Zstandard support.

```sh
bash scripts/bootstrap-toolchain.sh
export PATH="$PWD/.tools/lean-4.36.0-linux/bin:$PATH"
```

| Archive | SHA-256 used by the installer |
| --- | --- |
| `lean-4.36.0-windows.zip` | `5af5f955df6cfe37082d71c56c7d47fe620faa9f59e14b917b43976c08dc676b` |
| `lean-4.36.0-linux.tar.zst` | `2b7ab1ed8b92d2e6abfaf41344823b510064dbc9c0260cac73eb496ab2dea6eb` |

Both scripts default to `.tools` under the checkout. For independent [external verification](trusted-verification.md), use a separate installation outside the candidate and pass its root and Lake executable to the bundle builder.

## Verification dependencies

The development verifier uses Python 3.12 and the pinned packages in [requirements-verification.txt](../requirements-verification.txt). The schema checks use `jsonschema` and an offline schema registry. The agent helpers need only the Python standard library. See [verification.md](verification.md) for the individual checks.

Before changing the Lean pin, review the parser behavior and archive digests, rebuild the proof modules, run the [proof audit](../Tools/ProofAudit.lean), and repeat the CLI and mutation tests. The audit uses `Lean.collectAxioms`. The allowed transitive axiom set contains only `propext`, `Classical.choice` and `Quot.sound`. Record verification results separately for each platform that you test.
