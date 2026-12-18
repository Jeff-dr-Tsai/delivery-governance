"""Prepare an external runner bundle for independent review; never adopt it."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess

import trusted_launcher as launcher

ROOT = Path(__file__).resolve().parents[1]


def timeout_seconds(value):
    try:
        seconds = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("timeout must be an integer from 1 to 86400 seconds") from None
    if not 1 <= seconds <= 86400:
        raise argparse.ArgumentTypeError("timeout must be an integer from 1 to 86400 seconds")
    return seconds


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--baseline", type=Path, default=ROOT / "verification/spec-baseline.proposed.json")
    parser.add_argument("--python-base", type=Path)
    parser.add_argument("--python-environment", type=Path)
    parser.add_argument("--python-executable", type=Path)
    parser.add_argument("--lean-root", type=Path)
    parser.add_argument("--lake", type=Path)
    parser.add_argument("--mutation-timeout-seconds", type=timeout_seconds, default=7200)
    parser.add_argument("--verification-timeout-seconds", type=timeout_seconds, default=10800)
    args = parser.parse_args()
    if args.verification_timeout_seconds <= args.mutation_timeout_seconds:
        parser.error("verification timeout must be greater than mutation timeout")
    output = launcher.external(args.output, ROOT, "bundle output")
    if output.exists():
        raise RuntimeError("bundle output already exists; use a new reviewable version directory")
    runtime_values = [args.python_base, args.python_environment, args.python_executable, args.lean_root, args.lake]
    if any(runtime_values) and not all(runtime_values):
        parser.error("provide all five external runtime options, or omit all to create an UNCONFIGURED proposal")
    output.mkdir(parents=True)
    for name in ["trusted_launcher.py", "runner_entry.py"]:
        shutil.copyfile(ROOT / "scripts" / name, output / name)
    baseline = launcher.read_json(args.baseline)
    # Preserve baseline contents exactly. This builder cannot add adoption metadata.
    shutil.copyfile(args.baseline, output / "spec-baseline.proposed.json")
    runtime = {"status": "UNCONFIGURED", "roots": {}, "pythonExecutable": None,
               "lakeExecutable": None, "sitePaths": []}
    if all(runtime_values):
        roots = {"pythonBase": args.python_base, "pythonEnvironment": args.python_environment,
                 "leanToolchain": args.lean_root}
        runtime["roots"] = {}
        for label, path in roots.items():
            resolved = launcher.external(path, ROOT, label)
            if ROOT.is_relative_to(resolved):
                raise RuntimeError("runtime root must not contain the candidate")
            runtime["roots"][label] = {"path": str(resolved), "files": launcher.inventory(resolved, runtime_kind=label)}
        python = launcher.external(args.python_executable, ROOT, "verification Python")
        lake = launcher.external(args.lake, ROOT, "Lake")
        if not python.is_relative_to(args.python_environment.resolve()) or not lake.is_relative_to(args.lean_root.resolve()):
            raise RuntimeError("Python/Lake must belong to their pinned external roots")
        if args.python_base.resolve() == args.python_environment.resolve():
            raise RuntimeError("use a separate pinned external virtual environment")
        runtime.update(status="PINNED_FOR_REVIEW", pythonExecutable=str(python), lakeExecutable=str(lake),
                       sitePaths=sorted({str(p.resolve()) for p in args.python_environment.rglob("site-packages") if p.is_dir()}))
        probe_cache = output / "empty-probe-cache"
        probe_cache.mkdir()
        command = [str(python), "-I", "-S", "-B", "-X", f"pycache_prefix={probe_cache}", "-c",
                   "import json,sys; print(json.dumps({'basePrefix':sys.base_prefix,'executable':sys.executable,'version':sys.version}))"]
        probe = subprocess.run(command, env=launcher.clean_environment(python), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", timeout=30)
        binding = json.loads(probe.stdout)
        if Path(binding["basePrefix"]).resolve() != args.python_base.resolve() or Path(binding["executable"]).resolve() != python:
            raise RuntimeError("actual Python base/executable does not match the proposed pinned roots")
        runtime["binding"] = binding
    config = {"schemaVersion": "delivery-governance/trusted-runner/0.3", "status": "PROPOSED",
              "adoptedBy": None, "testOnly": False, "launcherSha256": launcher.sha(output / "trusted_launcher.py"),
              "timeouts": {"mutationSeconds": args.mutation_timeout_seconds,
                           "verificationSeconds": args.verification_timeout_seconds},
              "runnerEntry": {"path": str(output / "runner_entry.py"), "sha256": launcher.sha(output / "runner_entry.py")},
              "baseline": {"path": str(output / "spec-baseline.proposed.json"), "sha256": launcher.sha(output / "spec-baseline.proposed.json")},
              "runtime": runtime, "runDirectory": str(output / "runs")}
    launcher.write_json(output / "trust-config.proposed.json", config)
    bootstrap = f"""REVIEW MATERIAL ONLY — NO BASELINE OR RUNNER ADOPTION HAS OCCURRED.

1. Independently review the external launcher, runner entry, baseline, and runtime pins.
2. Configure an external Python environment and Lean toolchain if UNCONFIGURED.
3. The authorized adopting process creates external ADOPTED baseline/config records.
   It updates the baseline digest in the config and independently fixes the FINAL config digest.
4. Store the command below and its literal hashes in trusted CI/operator configuration.
   Do not read expected hashes from candidate-controlled files at execution time.

The bootstrap Python installation and PowerShell/OS are part of the deployment TCB.
This text is a proposal, not a self-authenticating trust root. The operator must review
and fix the command itself before use. External runtime/config/snapshot permissions
must prevent candidate writers from changing them during execution.

Proposed execution deadlines: mutation={args.mutation_timeout_seconds}s,
whole verification={args.verification_timeout_seconds}s. These are part of the pinned
config. A timeout is still a failure; no case, stage, or adoption requirement is waived.

PowerShell 7 bootstrap command to review and fix:
$launcher = '{output / 'trusted_launcher.py'}'
$config = '<INDEPENDENTLY_ADOPTED_EXTERNAL_CONFIG_PATH>'
$expectedLauncher = '{config['launcherSha256']}'
$expectedConfig = '<INDEPENDENTLY_FIXED_FINAL_CONFIG_SHA256>'
$python = '<TRUSTED_EXTERNAL_BOOTSTRAP_PYTHON>'
$expectedPython = '<INDEPENDENTLY_FIXED_BOOTSTRAP_PYTHON_EXECUTABLE_SHA256>'
if ((Get-FileHash -LiteralPath $python -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedPython) {{ throw 'Bootstrap Python changed' }}
if ((Get-FileHash -LiteralPath $launcher -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedLauncher) {{ throw 'Launcher changed' }}
if ((Get-FileHash -LiteralPath $config -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedConfig) {{ throw 'Trust config changed' }}
& $python -I -S $launcher --candidate '<CANDIDATE_PATH>' --trust-config $config --trust-config-sha256 $expectedConfig

Only the externally written receipt can issue READY_FOR_REVIEW. Candidate self-check
reports remain NOT_READY even if every check passes. Each execution copies and hashes
the verified source into a fresh external workspace; candidate .lake/.venv/__pycache__
are never copied. Reports and source snapshots remain available for inspection.
"""
    (output / "BOOTSTRAP.txt").write_text(bootstrap, encoding="utf-8")
    manifest = {"status": "PROPOSED", "runtimeStatus": runtime["status"],
                "timeouts": config["timeouts"],
                "baselineStatus": baseline.get("status"),
                "files": {p.name: launcher.sha(p) for p in sorted(output.iterdir()) if p.is_file()}}
    launcher.write_json(output / "bundle-manifest.json", manifest)
    print(json.dumps({"status": "PROPOSED", "bundle": str(output), "launcherSha256": config["launcherSha256"],
                      "configProposalSha256": launcher.sha(output / "trust-config.proposed.json"),
                      "timeouts": config["timeouts"],
                      "runtimeStatus": runtime["status"]}))


if __name__ == "__main__":
    main()
