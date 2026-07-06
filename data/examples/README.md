# Example Scenario Inputs

This directory stores scenario inputs for demo, integration, and evaluation
runs.

## Files

`scenario_matrix_v2.json` is the current recommended scenario matrix. It expands
the baseline coverage while keeping compatibility notes for the existing
scenario evaluator.

`scenario_matrix.json` is the legacy baseline matrix. Keep it for comparison,
regression checks, and historical result interpretation.

## Usage

Default scenario evaluation now uses:

```text
data/examples/scenario_matrix_v2.json
```

To run against the legacy baseline explicitly:

```powershell
python scripts/evaluation/01_run_scenario_matrix.py --dataset data/examples/scenario_matrix.json
```

Scenario files are stable demo/evaluation inputs. Runtime logs and generated
evaluation outputs should not be added here.

