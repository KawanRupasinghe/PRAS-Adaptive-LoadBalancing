# Research Implementation and Decision Log

**Research title:** Preference-Reliability-Aware Scheduling with Adaptive Abstention under Stale Worker-State Information  
**Project ID:** J26-COM-032  
**Supervisor:** Prof. Nuwan Kodagoda  
**Repository:** https://github.com/KawanRupasinghe/PRAS-Adaptive-LoadBalancing  
**Log started:** 13 December 2026  
**Next milestones:** Progress document submission — 16 December 2026; progress presentation — 19 December 2026.

> **Evidence rule:** Distinguish implemented functionality from measured pilot observations and validated research findings. Do not claim algorithm superiority from a single run. Record code changes, commands, measured outputs, limitations, and scientific reasons.

## 1. Environment and local experimental testbed — 13 December 2026

**Status:** Completed; Docker services confirmed running on user's MacBook Air.

**Actions:**
- Verified Docker Engine 28.0.4, Docker Compose v2.34.0-desktop.1 and Python 3.13.14.
- Created and activated Python virtual environment and installed local dependencies.
- Started services using `docker compose up -d --build`.
- Verified `docker compose ps`: `worker_a`, `worker_b`, `worker_c` and `scheduler` running. Scheduler exposed at port 8000; workers exposed at host ports 8101, 8102 and 8103.

**Reason:** Establish a working HTTP testbed with three heterogeneous worker containers and a central scheduler before attempting machine-learning predictions or PRAS evaluation.

**Important limitation:** These are actual Docker-container HTTP services but all share one physical MacBook and Docker's Linux VM; CPU quotas control their nominal relative capacity. They are not independent production cloud machines.

## 2. Version control — 13 December 2026

**Status:** Completed; project files pushed to GitHub.

**Action:** Created `KawanRupasinghe/PRAS-Adaptive-LoadBalancing` and pushed prototype source, Docker Compose setup, tests, scripts and README.

**Reason:** Version history, reproducibility, supervisor inspection and trustworthy milestone tracking.

**Note:** The repository was visible as public when checked. Do not upload confidential documents, secrets or personal data. Locally generated experiment CSVs and model files are ignored by the present `.gitignore` and should be retained locally for analysis or deposited separately when appropriate.

## 3. Round Robin end-to-end routing check — 13 December 2026

**Status:** Completed; six successful requests.

**Command:**

```bash
for i in {1..6}; do
  curl -sS -X POST http://localhost:8000/route \
    -H "Content-Type: application/json" \
    -d '{"units":2}'
  echo
done
```

**Actual routing order:** B → C → A → B → C → A, showing cyclic Round Robin (the sequence began at B because the scheduler had already received requests).

**Recorded worker latency (ms):** 33.814, 28.195, 22.439, 21.183, 19.553, 18.925.

**Reason:** Check that a client request passes through the scheduler, reaches one actual worker and produces a recorded response; verify cycling before interpreting performance.

**Stale-state observation:** Measured `report_age_ms` varied approximately 17–101 ms. One response had `reported_outstanding=1` while `local_outstanding=0`. This illustrates that periodically reported worker state can differ from the scheduler's immediate local state; it does **not** prove that staleness caused worse scheduling.

## 4. First baseline pilot: RR, WRR, LOR — 13 December 2026

**Status:** Completed; three *single-run* preliminary batches, 100 requests each. All 300 requests succeeded.

**Commands:**

```bash
python scripts/loadgen.py --policy rr --requests 100 --rate 8 --seed 1 --output results/rr_demo.csv
python scripts/loadgen.py --policy wrr --requests 100 --rate 8 --seed 1 --output results/wrr_demo.csv
python scripts/loadgen.py --policy lor --requests 100 --rate 8 --seed 1 --output results/lor_demo.csv
python scripts/report.py results/rr_demo.csv results/wrr_demo.csv results/lor_demo.csv
```

| Algorithm | Successful requests | Mean client latency | P95 client latency |
|---|---:|---:|---:|
| Round Robin (RR) | 100/100 | 36.73 ms | 54.47 ms |
| Weighted Round Robin (WRR) | 100/100 | 48.91 ms | 110.72 ms |
| Least Outstanding Requests (LOR) | 100/100 | 35.38 ms | 55.50 ms |

**Reason:** Establish conventional baseline policies and verify the workload generator, CSV logging and P95 reporting pipeline. LOR uses local in-flight counts; WRR uses relative capacities.

**Correct interpretation:** RR had the lowest P95 in this small sample; LOR had the lowest mean. WRR had a higher observed P95. **No general performance ranking is established.** Just one run per policy; results can be affected by CPU contention, execution order, warmed state and temporary host conditions. The workload rate of 8 requests/s is an offered arrival rate, not yet confirmed to represent 60% or 85% of aggregate capacity.

**Scientific link:** Initial infrastructure for comparing predictive routing against non-predictive baselines (research questions RQ1/RQ3). The findings do not yet answer these questions.

## 5. Preliminary sequential capacity calibration — 13 December 2026

**Status:** Completed; suggested ratios measured. **Application of the new weights is not yet verified.**

**Command:**

```bash
python scripts/calibrate_capacity.py --repeats 30 --units 3
```

| Worker | Median isolated latency | Estimated sequential throughput | Relative capacity |
|---|---:|---:|---:|
| A | 28.35 ms | 35.21 requests/s | 2.79 |
| B | 29.29 ms | 24.42 requests/s | 1.94 |
| C | 89.75 ms | 12.61 requests/s | 1.00 |

**Reason:** WRR and PRAS's top-two weighted fallback should use **measured capacity estimates**, not arbitrary weights. Previous demo weights were `3:2:1`; calibration suggests `2.79:1.94:1`, corresponding to approximately 49%, 34%, 17% of requests for a three-server WRR policy.

**Limitation:** The script estimates throughput from isolated, sequential requests, **not** sustained concurrent-load capacity. This is a preliminary ratio; final experiment weights require stronger capacity calibration using a representative workload. Even the median latencies and reciprocal throughput figures need not line up exactly because the script uses separate summary statistics.

**Pending verification:** In `compose.yaml`, update `CAPACITY_WEIGHTS` from `"3,2,1"` to `"2.79,1.94,1"`; recreate scheduler; confirm `/state` shows new weights; commit that change. Do not mark the step completed before the terminal output confirms it.

## 6. What is implemented versus what remains unproven

**Implemented in starter source, but not yet all exercised on the user's Mac:** Scheduler selection policies `rr`, `wrr`, `lor`, `catboost`, `fixed_margin`, `pras`; request generator; CatBoost training script; rolling prediction-error handling; simple reporting scripts and tests. The user's verified runs so far cover RR routing and preliminary RR/WRR/LOR baselines only.

**Next implementation tasks:**
1. Verify application of calibrated capacity weights using `curl http://localhost:8000/state`.
2. Collect a larger RR-generated training set and inspect feature fields.
3. Train CatBoost, check validation/held-out prediction error, reload model and test corrected predictive scheduling.
4. Test PRAS's **two possible actions**: positive preference score picks predicted-best worker; nonpositive score chooses capacity-weighted WRR among top two.
5. Compare all five approved policies in small *clearly labelled* pilot runs; vary monitoring intervals and report actual observation age.
6. Summarize genuine progress, screenshots, limitations and next steps for 16 and 19 December.

**Full research still required:** Fair independent training/calibration/validation/test periods; representative offered-load calibration; at least 8 seeded repeats × 6 conditions × 5 main policies (240 main runs); separate matched-replay preference correctness diagnostic (RQ2); trial-level confidence intervals; robust overhead measurement; unbiased final interpretation (including negative results).

## 7. Core research rationale to defend

- **Problem:** A predictive load balancer can overtrust an apparently best server when worker-state information or predictions are unreliable.
- **Engineering correction:** Update scheduler-local outstanding-request counts immediately whenever a request is assigned or completed.
- **Prediction:** A single CatBoost model predicts latency for each of three workers using permitted features.
- **PRAS decision:** `PRS = (predicted_B - predicted_A) - (E_A + E_B)` where `E_i` is the 80th percentile of the last 50 completed absolute prediction errors for worker i.
- **Policy:** `PRS > 0` chooses A; otherwise apply capacity-weighted WRR among `{A, B}`. Abstention means refusing to rely exclusively on A, **not** dropping or delaying a request.
- **Evaluation:** Compare against all-worker WRR, LOR, corrected CatBoost and a fixed-margin top-two fallback; use P95 client HTTP latency as the main result. Separately evaluate whether PRAS flags demonstrably incorrect preferences and record decision overhead.
- **Integrity:** A pilot demonstration establishes that the system runs; it does not prove any scientific hypothesis or that PRAS beats conventional load balancing.

## Future entry template

### YYYY-MM-DD — Milestone name

**Status:** Planned / Implemented / Independently verified.  
**What changed (files/commit):**  
**Commands and experimental settings:**  
**Why this action matters scientifically:**  
**Actual results / evidence file names:**  
**Limitations and unresolved questions:**  
**Next step:**
