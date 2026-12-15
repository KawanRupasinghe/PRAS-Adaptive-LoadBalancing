# Running the PRAS testbed

Complete the [environment setup](README.md#setup-and-execution) first. Run the following commands from the repository root with the virtual environment active. Use fresh output paths when retaining earlier trials. Each invocation of `scripts/report.py` replaces `results/run_summary.csv`.

## Check the services

```bash
docker compose ps
curl -fsS http://localhost:8000/state
```

The scheduler exposes worker reports, local outstanding counts and capacity weights at `/state`. The three baseline policies (`rr`, `wrr` and `lor`) can run before model training. If the scheduler is still starting, inspect `docker compose logs --tail=60 scheduler`.

## Prepare a pilot model

If `/health` already reports `"model_loaded": true`, the predictive policies can run with the existing model. Training below replaces the local model and calibration files in `models/`.

```bash
python scripts/loadgen.py --policy rr --requests 500 --rate 10 --seed 101 --output results/example/rr_training.csv
python scripts/train.py results/example/rr_training.csv
curl -fsS -X POST http://localhost:8000/reload-model
```

The trainer requires at least 100 usable round-robin records. It uses the first 75% for fitting and the remaining 25% for validation and error calibration. This example checks the workflow. Its holdout cannot serve as an independent final evaluation.

## Run a predictive trial

Confirm that the reload response reports `"model_loaded": true`. The following commands collect a PRAS trial, summarize client latency and check the recorded decisions against the scoring rule.

```bash
python scripts/loadgen.py --policy pras --requests 150 --rate 10 --monitoring-ms 100 --seed 2 --output results/example/pras.csv
python scripts/report.py results/example/pras.csv
python scripts/check_decisions.py results/example/pras.csv
```

For a comparison, use the [randomized experiment protocol](docs/INSTRUMENTATION_AND_EXPERIMENT_GUIDE.md). The [RQ2 protocol](docs/RQ2_PILOT_INSTRUCTIONS.md) requires idle workers and a separate run.

## Inspect results

```bash
python -m pip install -r requirements-dashboard.txt
python -m streamlit run dashboard.py
```

The dashboard reads request CSVs under `results/`. It can also query the running scheduler's health and state.
