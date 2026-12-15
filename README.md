# Preference-Reliability-Aware Scheduling with Adaptive Abstention under Stale Worker-State Information

**Project ID** J26-COM-032

A load balancer may receive a worker's queue report after the queue has changed. When two predicted response times are close, prediction error can reverse their ranking. This study investigates whether a scheduler can identify unreliable preferences and reduce tail latency by switching to a capacity-weighted decision.

## System architecture

A Python load generator sends HTTP requests to a FastAPI scheduler. The scheduler tracks outstanding requests locally and polls each worker's `/stats` endpoint at a configurable interval. It records the age of each report separately from the polling interval.

Three FastAPI workers process CPU-bound requests one at a time. Docker Compose limits their CPU allocations to 1.00, 0.70 and 0.40 CPUs. The scheduler uses provisional capacity weights of 2.79, 1.94 and 1. The [Compose configuration](compose.yaml) retains the project name `pras_three_day_prototype` for compatibility with existing containers.

## Scheduling policies

The [selection logic](scheduler/algorithm.py) implements six policies.

| Policy | Routing rule |
| --- | --- |
| Round robin (`rr`) | Cycle through all workers. |
| Weighted round robin (`wrr`) | Distribute requests using smooth weighted round robin and the configured capacity weights. |
| Least outstanding requests (`lor`) | Select the smallest local outstanding count and rotate tie priority. |
| CatBoost (`catboost`) | Select the worker with the lowest predicted latency. |
| Fixed margin (`fixed_margin`) | Use weighted round robin between the two leading candidates when their predicted gap is at or below a fixed threshold. Otherwise select the leader. |
| PRAS (`pras`) | Compare the predicted gap with the combined error allowances of the two leading candidates. |

### PRAS methodology

CatBoost estimates scheduler-to-worker latency from worker identity, capacity weight, request size, local and reported outstanding counts, and report age. For the two lowest predictions, ordered so that `t₁ ≤ t₂`, PRAS computes a preference reliability score in milliseconds.

```text
PRS = (t₂ − t₁) − (e₁ + e₂)
```

Each worker's error allowance `e` starts at a calibration value. Once five errors are available, the scheduler uses the 80th percentile of up to 50 recent absolute prediction errors for that worker. Only successful requests with a prediction contribute an error for the selected worker.

A positive score selects the predicted fastest worker. Otherwise, PRAS abstains from the predicted ranking and routes the request by weighted round robin between the two candidates. Abstention still results in a dispatch.

## Experimental infrastructure

The [experiment runner](scripts/experiment_runner.py) randomizes policy order within each combination of polling interval, offered rate and seed. Request logs separate model inference time from selection time and record candidate predictions, allowances and routing decisions. The [Streamlit dashboard](dashboard.py) summarizes latency, allocation and abstention and supports inspection of individual decisions.

The [experiment guide](docs/INSTRUMENTATION_AND_EXPERIMENT_GUIDE.md) covers decision checks, controlled CPU slowdowns and offline telemetry ablation. The [RQ2 feasibility protocol](docs/RQ2_PILOT_INSTRUCTIONS.md) uses repeated direct worker measurements to assess predicted preferences under idle conditions.

## Preliminary findings

The [research log](docs/RESEARCH_PROGRESS_LOG.md) records the following pilots from 14 December 2026. Results were mixed. Latency comparisons use the mean of the individual runs' 95th-percentile client latencies (P95).

- **Randomized comparison.** Across 30 runs at 40 requests per second with two seeds, PRAS had lower mean P95 than CatBoost at a 20 ms polling interval and higher mean P95 at 100 and 250 ms.
- **Worker slowdown.** Across four seeds with Worker B throttled, mean full-run P95 was 120.79 ms for PRAS and 98.63 ms for CatBoost. PRAS also showed greater variation across runs.
- **Telemetry ablation.** Adding reported load and report age did not reduce prediction error on the held-out segment. The workload changed between training and testing, limiting causal interpretation.
- **Idle-state probes.** PRAS abstained in all 60 situations, including all seven clearly incorrect and all four clearly correct preferences. The remaining 49 were ambiguous. Abstention therefore did not distinguish correct from incorrect preferences in this pilot.

Raw experimental results are maintained locally under `results/` and excluded from Git. The log preserves the reported summaries and experiment dates.

## Limitations and remaining work

Validation is incomplete. The single-host pilots and small seed counts do not establish a consistent latency benefit or isolate the effect of stale telemetry. A selected worker's observed error cannot establish how the other workers would have performed under the same queue conditions.

Remaining work includes sustained throughput calibration, independent training and error-calibration data, separate validation and final test sets, and matched preference tests under background load. The planned comparison requires at least eight independent seeds per condition at calibrated loads, with uncertainty estimates across runs.

## Repository structure

| Path | Contents |
| --- | --- |
| [scheduler/](scheduler/) | Routing API, telemetry collection, inference and policy logic |
| [workers/](workers/) | CPU workload and worker statistics API |
| [scripts/](scripts/) | Load generation, training, capacity calibration, experiments and reporting |
| [tests/](tests/) | Automated checks for scheduling, experiment tools and RQ2 probes |
| [docs/](docs/) | Experiment protocols and dated research log |

## Setup and execution

Use Python 3.11 or 3.12 and Docker with Compose. From the repository root, run the tests and start the services.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-local.txt
python -m pytest -q
docker compose up -d --build
```

Once the scheduler is ready, check its status and run a round-robin trial.

```bash
curl -fsS "http://localhost:8000/health"
python scripts/loadgen.py --policy rr --requests 100 --rate 8 --seed 1 --output results/example/rr.csv
python scripts/report.py results/example/rr.csv
```

The baseline policies run without a trained model. See [Getting started](GETTING_STARTED.md) for model training, PRAS execution and dashboard setup.
