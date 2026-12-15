# PRAS — Instrumentation and experiment guide

Run these examples from the repository root after [setting up the services and loading a model](../GETTING_STARTED.md). Use new output paths for repeated trials. The commands below illustrate the protocol. The [research log](RESEARCH_PROGRESS_LOG.md) records the original pilot paths and findings.

## Verify instrumentation

```bash
python -m pytest -q tests/test_experiment_tools.py
curl -fsS http://localhost:8000/health
```

## 1. Check a PRAS run

```bash
python scripts/loadgen.py --policy pras --requests 200 --rate 35 --monitoring-ms 100 --seed 500 --poisson --output results/example/pras_m100_r35_s500.csv
python scripts/report.py results/example/pras_m100_r35_s500.csv
python scripts/check_decisions.py results/example/pras_m100_r35_s500.csv
```

The integrity checker verifies PRS arithmetic, preferred-worker identity, abstention flags and selected-worker errors; it does **not** establish counterfactual ranking correctness.

Recorded fields: `candidate_predictions_json`, `candidate_error_allowances_json`, `candidate_features_json`, `predicted_preferred_worker`, `preference_gap_ms`, `model_inference_ms`, `selection_only_ms`, `selected_prediction_abs_error_ms`.

The timing fields separate model inference from worker selection. Only successful predictions with observed outcomes contribute to the rolling error history.

The observed chosen-worker error is only known **after** the request finishes. It cannot be used as a decision-time input. Counterfactual preferences for other workers are still unobserved.

## 2. Launch the dashboard

```bash
python -m pip install -r requirements-dashboard.txt
python -m streamlit run dashboard.py
```

The dashboard reads actual `results/**/*.csv` and allows uploading CSVs. It shows per-run P95, mean latency, worker allocations, PRS distribution, abstention, predicted versus observed latency, report age versus chosen-worker error, worker queue waiting, individual decision snapshots, and optional on-demand scheduler `/health` and `/state`. Each run is an experimental replicate.

For grouped filters, `scripts/experiment_runner.py` writes `results/experiment_manifest.csv` with actual seed/rate/monitoring/policy and the model file SHA-256.

## 3. Run a small randomized pilot

Inspect first:

```bash
python scripts/experiment_runner.py --dry-run --policies wrr lor catboost fixed_margin pras --monitoring-ms 20 100 250 --rates 40 --seeds 501 502 --requests 300
```

Execute the same command **without** `--dry-run`. This is 3 intervals × 1 rate × 2 seeds × 5 policies = **30 runs**, randomized in blocks and all with matched request units and Poisson-arrival seed within each block. The run generator records its outcomes in `results/policy_comparison/` and the manifest. Don't run training at the same time. Keep laptop power/thermal conditions as stable as practical.

Two seeds are **exploratory only**, not the eight independent replications per condition in the approved main study. Expand to independent seeds and representative 60%/85% sustained loads after capacity calibration.

**Important:** `--rate 40` is a chosen offered rate, not a measured percentage of system capacity. Current Docker weights are preliminary. No claim of general superiority is justified.

## 4. Compare control and slowdown trials

First use a *no slowdown* control with the same policy/seed:

```bash
python scripts/loadgen.py --policy catboost --requests 600 --rate 40 --seed 701 --monitoring-ms 100 --poisson --output results/example/slowdown/catboost_control_s701.csv
python scripts/loadgen.py --policy pras --requests 600 --rate 40 --seed 701 --monitoring-ms 100 --poisson --output results/example/slowdown/pras_control_s701.csv
```

Run the corresponding slowdown trials with permission to update Docker CPU quotas:

```bash
python scripts/slowdown_trial.py --policy catboost --worker worker_b --cpu-limit 0.20 --onset-s 2 --duration-s 5 --requests 600 --rate 40 --seed 701 --output results/example/slowdown/catboost_slow_s701.csv
python scripts/slowdown_trial.py --policy pras --worker worker_b --cpu-limit 0.20 --onset-s 2 --duration-s 5 --requests 600 --rate 40 --seed 701 --output results/example/slowdown/pras_slow_s701.csv
```

The script inspects the **actual initial CPU quota**, throttles a worker and attempts restoration in `finally` even after errors, and logs UTC event timestamps to `.events.json`. Confirm restoration with:

```bash
docker inspect --format '{{.HostConfig.NanoCpus}}' "$(docker compose ps -q worker_b)"
```

For Worker B with `cpus: 0.70` this should normally be 700000000. If restoration fails, `docker compose up -d --force-recreate worker_b` restores the Compose configuration. Use different seeds and alternate policy run order for credible conclusions: changing CPU quota can also create shared-host interference.

This is an **external capacity change**, not the same as stale active-request counts. Evaluate both stale reporting *and* unexpected slowdown explicitly, and distinguish their effects.

## 5. Offline telemetry ablation

Use at least 300 valid round-robin records. The example uses the training CSV from [Getting started](../GETTING_STARTED.md). When supplying several files, list them in chronological order.

```bash
python scripts/ablation.py results/example/rr_training.csv --output-dir results/example/ablation
```

The script uses the same 60% training, 20% validation and 20% test partitions for both models. The baseline uses worker identity, capacity weight, request size and local outstanding count. The second model adds reported outstanding count and report age. The output directory contains separate models and `ablation_results.json`. This comparison measures predictive error on round-robin data. It cannot isolate the causal effect of stale reports on routing.

## Interpretation

The [idle-state probes](RQ2_PILOT_INSTRUCTIONS.md) provide provisional preference labels. Matched trials under background load remain necessary. See the [research limitations](../README.md#limitations-and-remaining-work) for the remaining validation steps.

## Troubleshooting

Check `docker compose ps` and `docker compose logs --tail=80 scheduler`. Predictive policies require `"model_loaded": true` from `/health`. After a slowdown trial, verify the CPU quota as described above.

## Historical baseline

The previous six-policy 300-request pilot on Dec 13 yielded one-run P95 values: RR 130.69 ms; WRR 86.27 ms; LOR 69.81 ms; CatBoost 61.25 ms; fixed-margin 58.44 ms; PRAS 71.08 ms. **These were single-run pilot readings, not independently reproduced scientific results.**
