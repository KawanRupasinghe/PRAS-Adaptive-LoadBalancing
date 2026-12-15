# PRAS — 14 December engineering update

**Scope:** Measurement instrumentation, real CPU-quota slowdown control, randomized policy experiments, offline telemetry-feature ablation, and an interactive Streamlit dashboard. This update is **not** a completed scientific validation.

## Source branch and safety

The live repository's `main` branch still contains the old LOR tie-breaking and model-inference behavior. Apply this update **only** to `fix/scheduling-fairness-and-inference` (or to a branch already containing those fixes).

GitHub's connected integration did not permit writing to this repository, so the update is supplied as a local overlay ZIP. It has **only new files**; an explicit patch script updates two existing source files after checking that known markers match. `scripts/apply_instrumentation.py` backs up the originals as `.bak.dec14`. If source differs from the inspected branch, it stops rather than guessing.

### Install from repository root

```bash
git checkout fix/scheduling-fairness-and-inference
git pull origin fix/scheduling-fairness-and-inference
# Extract the downloadable ZIP into this repository root, preserving paths.
python scripts/apply_instrumentation.py
python -m pip install -r requirements-dashboard.txt
pytest -q tests/test_experiment_tools.py
pytest -q

docker compose up -d --build scheduler
curl -sS http://localhost:8000/health
```

**Note:** The two files modified by the patch are `scheduler/app.py` and `scripts/loadgen.py`. The original branch remains available in GitHub, and the local backups are retained. Run `git diff` before committing.

## 1. Validate instrumentation (first actual measured run)

```bash
python scripts/loadgen.py --policy pras --requests 200 --rate 35 --monitoring-ms 100 --seed 500 --poisson --output results/pras_m100_r35_s500.csv
python scripts/report.py results/pras_m100_r35_s500.csv
python scripts/check_decisions.py results/pras_m100_r35_s500.csv
```

The integrity checker verifies PRS arithmetic, preferred-worker identity, abstention flags and selected-worker errors; it does **not** establish counterfactual ranking correctness.

Expected **new CSV fields**: `candidate_predictions_json`, `candidate_error_allowances_json`, `candidate_features_json`, `predicted_preferred_worker`, `preference_gap_ms`, `model_inference_ms`, `selection_only_ms`, `selected_prediction_abs_error_ms`.

Why: explain why PRAS abstains, distinguish model inference from algorithm selection cost, and compare report ages to *chosen-worker* prediction errors. Successful requests alone update per-worker rolling errors; a failed worker call no longer contaminates the error history.

The observed chosen-worker error is only known **after** the request finishes. It cannot be used as a decision-time input. Counterfactual preferences for other workers are still unobserved.

## 2. Launch the dashboard

```bash
streamlit run dashboard.py
```

The dashboard reads actual `results/**/*.csv` and allows uploading CSVs. It shows per-run P95, mean latency, worker allocations, PRS distribution, abstention, predicted versus observed latency, report age versus chosen-worker error, worker queue waiting, individual decision snapshots, and optional on-demand scheduler `/health` and `/state`. It never fabricates data. The **run**, not a request, is the experimental replicate.

For grouped filters, `scripts/experiment_runner.py` writes `results/experiment_manifest.csv` with actual seed/rate/monitoring/policy and the model file SHA-256.

## 3. Run a small randomized pilot

Inspect first:

```bash
python scripts/experiment_runner.py --dry-run --policies wrr lor catboost fixed_margin pras --monitoring-ms 20 100 250 --rates 40 --seeds 501 502 --requests 300
```

Execute the same command **without** `--dry-run`. This is 3 intervals × 1 rate × 2 seeds × 5 policies = **30 runs**, randomized in blocks and all with matched request units and Poisson-arrival seed within each block. The run generator records its outcomes in `results/batch_dec14/` and the manifest. Don't run training at the same time. Keep laptop power/thermal conditions as stable as practical.

Two seeds are **exploratory only**, not the eight independent replications per condition in the approved main study. Expand to independent seeds and representative 60%/85% sustained loads after capacity calibration.

**Important:** `--rate 40` is a chosen offered rate, not a measured percentage of system capacity. Current Docker weights are preliminary. No claim of general superiority is justified.

## 4. Test an actual unexpected slowdown

First use a *no slowdown* control with the same policy/seed:

```bash
python scripts/loadgen.py --policy catboost --requests 600 --rate 40 --seed 701 --monitoring-ms 100 --poisson --output results/slowdown/catboost_control_s701.csv
python scripts/loadgen.py --policy pras --requests 600 --rate 40 --seed 701 --monitoring-ms 100 --poisson --output results/slowdown/pras_control_s701.csv
```

Then actual Docker CPU throttling (requires the same Docker containers and your permission to alter their running CPU quotas):

```bash
python scripts/slowdown_trial.py --policy catboost --worker worker_b --cpu-limit 0.20 --onset-s 2 --duration-s 5 --requests 600 --rate 40 --seed 701 --output results/slowdown/catboost_slow_s701.csv
python scripts/slowdown_trial.py --policy pras --worker worker_b --cpu-limit 0.20 --onset-s 2 --duration-s 5 --requests 600 --rate 40 --seed 701 --output results/slowdown/pras_slow_s701.csv
```

The script inspects the **actual initial CPU quota**, throttles a worker and attempts restoration in `finally` even after errors, and logs UTC event timestamps to `.events.json`. Confirm restoration with:

```bash
docker inspect --format '{{.HostConfig.NanoCpus}}' "$(docker compose ps -q worker_b)"
```

For Worker B with `cpus: 0.70` this should normally be 700000000. If restoration fails, `docker compose up -d --force-recreate worker_b` restores the Compose configuration. Use different seeds and alternate policy run order for credible conclusions: changing CPU quota can also create shared-host interference.

This is an **external capacity change**, not the same as stale active-request counts. Evaluate both stale reporting *and* unexpected slowdown explicitly, and distinguish their effects.

## 5. Offline telemetry ablation (optional but informative)

From the RR-generated training CSVs previously collected:

```bash
python scripts/ablation.py results/rr_train_20.csv results/rr_train_30.csv results/rr_train_40.csv
```

Replace filenames with the **real** RR training CSVs. This holds the records and temporal 60%/20%/20% split constant and compares CatBoost predicting from `local_outstanding` and static features versus the same features plus `reported_outstanding` and `report_age_ms`. Outputs `results/ablation/ablation_results.json` and *separate* models. It never replaces your live `models/catboost.cbm`.

**Caution:** This is an **offline predictive-feature diagnostic**, not a causal demonstration that stale worker reports worsened scheduling. It also uses RR-generated data, while CatBoost and PRAS will generate different routing distributions.

## What remains for the actual research

- Independent training, calibration, validation and *untouched final test* datasets; the current model's holdout was also used for error calibration.
- Sustained throughput calibration (rather than inferring load percentages from rate alone) and validated worker-capacity weights.
- Eight or more independent replicates, suitable test matrix, repeated randomized blocks and uncertainty-aware comparisons.
- RQ2 matched preference-replay probes to estimate correct/incorrect preferred-worker rankings; **do not interpret chosen-worker error alone as ranking accuracy**.
- Potentially compare the original-style uncorrected CatBoost baseline against corrected CatBoost under matched workloads; do not claim the published algorithm has been beaten based on unmatched P95 versus mean values.
- Peer-reviewed justification of any changes to proposed novelty or scope with the supervisor.

## If a command fails

1. Check current branch with `git branch --show-current`.
2. Run `docker compose ps` and `docker compose logs --tail=80 scheduler`.
3. Verify `curl -sS http://localhost:8000/health` reports `model_loaded: true` for predictive policies.
4. Run `git diff` to inspect changes. The patch retains `.bak.dec14` copies of the two original files.
5. For CPU quota incidents, inspect Docker and restore the original Compose limit.

The previous six-policy 300-request pilot on Dec 13 yielded one-run P95 values: RR 130.69 ms; WRR 86.27 ms; LOR 69.81 ms; CatBoost 61.25 ms; fixed-margin 58.44 ms; PRAS 71.08 ms. **These were single-run pilot readings, not independently reproduced scientific results.** This update does not silently inject those aggregate values as fake request CSVs.
