# PRAS — Adaptive Load Balancing

**Project:** J26-COM-032  
**Approved study:** Preference-Reliability-Aware Scheduling with Adaptive Abstention under Stale Worker-State Information

This repository contains the experimental implementation of PRAS. The research still requires throughput calibration, distinct training/validation/test runs, at least eight independent seeds per condition, a controlled RQ2 preference-error replay test and a full statistical evaluation.

## What is implemented

- Three genuinely CPU-processing FastAPI worker servers with different Docker CPU quotas.
- One central FastAPI scheduler with **immediate local in-flight request tracking**.
- Periodic stale `/stats` telemetry, configurable reporting interval.
- Policies: **RR, three-server WRR, LOR, corrected CatBoost, fixed-margin top-two WRR and two-mode PRAS**.
- PRAS formula: `PRS = (prediction_B - prediction_A) - (error80_A + error80_B)`.
- Stateful, capacity-weighted top-two WRR fallback (`PRS <= 0`).
- Load generator that records response latency, chosen server, actual reported age, decision time, error and abstention flag in CSV.
- CatBoost training script with chronological holdout and seeded error allowances.
- Trial-level P95 reporting and unit tests.

**Not yet implemented:** research-grade separate calibration and validation studies, measured production capacity weights, rate-calibrated 60%/85% offered-load runs, RQ2 controlled replay comparisons, randomized blocked multi-seed experiment manager, confidence intervals and dissertation-quality graphs. Do not claim any of these are complete.

## On your 16 GB MacBook Air M2

1. Install **Docker Desktop for Apple Silicon** and open it. Under Settings → Resources, allocate approximately 4 CPUs and 6 GB RAM if feasible.
2. Install **Python 3.11 or 3.12** (3.13+ may also work; 3.11/3.12 simplifies compatibility), then open Terminal.
3. Open the directory containing `compose.yaml`. Adjust the example path for your checkout.

The Compose project name stays `pras_three_day_prototype` so Docker can find the existing scheduler and three workers after the folder rename.

```bash
cd "$HOME/Documents/SLIIT/Research/Implementation V2/PRAS_Adaptive_Load_Balancing"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-local.txt
docker compose up -d --build
docker compose ps
curl http://localhost:8000/health
```

You should see three `worker` services and one `scheduler` service running. To send **one real request** and inspect the selected server:

```bash
curl -sS -X POST http://localhost:8000/route -H "Content-Type: application/json" -d '{"units":2}'
```

If an error occurs, run `docker compose logs --tail=50 scheduler` and check Docker Desktop is open.

### First working experiment

```bash
python scripts/loadgen.py --policy rr --requests 100 --rate 8 --seed 1 --output results/rr_demo.csv
python scripts/loadgen.py --policy wrr --requests 100 --rate 8 --seed 1 --output results/wrr_demo.csv
python scripts/loadgen.py --policy lor --requests 100 --rate 8 --seed 1 --output results/lor_demo.csv
python scripts/report.py results/rr_demo.csv results/wrr_demo.csv results/lor_demo.csv
```

These small trial runs show connectivity and the logging pipeline. They are **not enough** to claim which algorithm is superior.

### Add CatBoost and PRAS

```bash
python scripts/loadgen.py --policy rr --requests 500 --rate 10 --seed 101 --output results/rr_training.csv
python scripts/train.py results/rr_training.csv
curl -X POST http://localhost:8000/reload-model
python scripts/loadgen.py --policy catboost --requests 150 --rate 10 --seed 2 --output results/catboost_demo.csv
python scripts/loadgen.py --policy fixed_margin --requests 150 --rate 10 --seed 2 --output results/fixed_demo.csv
python scripts/loadgen.py --policy pras --requests 150 --rate 10 --seed 2 --output results/pras_demo.csv
python scripts/report.py results/catboost_demo.csv results/fixed_demo.csv results/pras_demo.csv
```

**Why the model is only preliminary:** The same host is used throughout, the training data is short, and the error allowances come from a held-out portion of the training run. Before final research, collect independent training, calibration, validation and test runs; never use final test outcomes for model or threshold selection. Capacity weights `3:2:1` are placeholders for demonstrations only; use measured isolated server throughput for your actual experiments.

### Add staleness tests

```bash
python scripts/loadgen.py --policy wrr --monitoring-ms 20 --requests 150 --rate 10 --seed 3 --output results/wrr_20ms.csv
python scripts/loadgen.py --policy catboost --monitoring-ms 20 --requests 150 --rate 10 --seed 3 --output results/catboost_20ms.csv
python scripts/loadgen.py --policy pras --monitoring-ms 20 --requests 150 --rate 10 --seed 3 --output results/pras_20ms.csv
python scripts/loadgen.py --policy wrr --monitoring-ms 250 --requests 150 --rate 10 --seed 3 --output results/wrr_250ms.csv
python scripts/loadgen.py --policy catboost --monitoring-ms 250 --requests 150 --rate 10 --seed 3 --output results/catboost_250ms.csv
python scripts/loadgen.py --policy pras --monitoring-ms 250 --requests 150 --rate 10 --seed 3 --output results/pras_250ms.csv
python scripts/report.py results/{wrr,catboost,pras}_{20ms,250ms}.csv
```

Short-run and low-replicate results are **preliminary engineering results, not valid claims of general superiority**.

## What to explain in the Dec 19 presentation

- Live demo: request → scheduler → chosen worker, show `/state` and `results/*.csv`.
- Baseline evidence: RR/WRR/LOR working and sample measured request latencies.
- CatBoost: trained on a preliminary RR-generated dataset; show holdout MAE and routing decisions.
- PRAS: explain one arithmetic expression and the two actions; show `PRS` and `abstained` fields.
- Show one chart/table comparing small controlled pilot runs; clearly label them **preliminary**.
- Next: isolate capacity weights, collect independent datasets, RQ2 replay probes, full multi-seed 6-condition experimental study.

## Notes / limitations

- Real-world HTTP request latencies vary with OS scheduling, laptop heat, and Docker VM contention.
- `report_age_ms` uses the worker-side sample timestamp and the scheduler clock inside one local Docker VM; verify time synchronization and log possible clock skew before relying on millisecond-level differences.
- Worker processing is serialized intentionally to make queue effects easy to observe; that is a controlled workload model, not every real web server.
- For a fair WRR comparison, calibrate capacities independently: don't treat demo `3:2:1` as a measured fact.
- For the final experiments, do not use this single-run `train.py` split in place of separately recorded training/calibration/validation/test periods.
- Stop containers with `docker compose down`.
