# Recovery drill

This drill demonstrates that an interrupted paid run can resume without losing
completed work or silently changing its configuration.

## Setup

Use a validated 10-case pilot and a dedicated empty log directory. Record the
dataset fingerprint printed by `openrca-validate`, the current git revision,
model ID, and command before launch.

```bash
uv run inspect eval-set inspect_rca_eval/openrca_rca \
  --id bank-recovery-drill-v1 \
  --model provider/model-name \
  -T dataset=openrca \
  -T data_root=/absolute/path/to/OpenRCA \
  -T system=Bank \
  -T limit=10 \
  --log-dir logs/bank-recovery-drill-v1 \
  --max-samples 1 \
  --retry-attempts 3
```

## Interrupt and resume

After at least two samples complete, terminate the foreground command once with
Ctrl-C. Relaunch the exact same command. Inspect's eval-set ledger should retain
successful samples and schedule only incomplete or failed work.

Do not change the task code, lockfile, model, arguments, or dataset between the
two launches. A changed configuration is a new experiment, not a recovery.

## Acceptance checks

- The resumed set reaches a completed state with ten unique sample IDs.
- Previously successful samples were not billed or executed again.
- No sample has two successful final records for the same epoch.
- Every sample log has the expected dataset fingerprint, task version, prompt
  version, scorer version, evidence mode, and model ID.
- The final report contains ten samples and zero unexplained sample errors.

```bash
uv run openrca-report logs/bank-recovery-drill-v1 --format json
```

Archive the command, initial and resumed timestamps, one screenshot or control
log showing the interruption, final summary, and any observed limitation. This
drill is pending until a real-corpus pilot is available.
