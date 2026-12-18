# Contributing

A useful bug report starts with the smallest history that reproduces the issue. Include the Lean version, command, expected decision, actual JSON output and exit code. Use synthetic actor IDs, commit IDs and evidence references. Keep private logs, credentials and real approval records outside this repository.

## Working on the model

1. Describe a specific delivery history and the rule it should exercise. Distinguish a new policy choice from a bug in an existing rule.
2. For a behavior change, compare the declarative [Step relation](DeliveryGovernance/Core/Step.lean) with the [executable reducer](DeliveryGovernance/Runtime/Apply.lean). Update the corresponding proofs, examples and contract tests.
3. Edit [the fixture generator](scripts/generate_contracts.py) for generated inputs. Run `python -B scripts/generate_contracts.py` and inspect the resulting diff. Expected decisions are reviewable assertions. Deriving them from the current CLI would hide regressions.
4. Follow the [verification guide](docs/verification.md) to build, check proofs and run the tests. Report skipped checks and known limitations in your pull request.

## Changing the skill

Keep the skill useful without a particular vendor, cloud service or terminal plugin. Exercise it against both a valid and an invalid history. A helper failure must stay distinguishable from a Lean decision. Keep the skill's MIT notice in sync with the root license so users can redistribute the folder independently.

## Reviewing a change

Explain which behavior changes, which inputs demonstrate it, and how you tested it. If the protected input set or file content changed, generate a new **proposal** using the verification guide. A reviewer can compare it with the patch. Production adoption, trust configuration and operator credentials belong outside the candidate repository.
