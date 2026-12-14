# Research Implementation, Experimental Evidence and Decision Log

**Research title:** Preference-Reliability-Aware Scheduling with Adaptive Abstention under Stale Worker-State Information  
**Project ID:** J26-COM-032  
**Student:** P W K W Rupasinghe (IT23283312)  
**Supervisor:** Prof. Nuwan Kodagoda  
**Report date:** 13 December 2026  
**Implementation log period:** 13 December 2026 (initial testbed through 20/30/40 req/s congestion tests)  
**Repository:** [KawanRupasinghe/PRAS-Adaptive-LoadBalancing](https://github.com/KawanRupasinghe/PRAS-Adaptive-LoadBalancing)  
**Supervisor document deadline:** 16 December 2026  
**Progress presentation:** 19 December 2026, 4:00–4:45 PM, 7th Floor Board Room

> **Evidence policy:** All numerical results below come from Terminal outputs supplied by the student. They are actual observations from local pilot runs, **not final, replicated research findings**. The code has been inspected against the GitHub repository; the student's local CSV files and Docker runtime have not been independently accessed here. Do not claim statistical significance, causal attribution to stale reports, or PRAS superiority on the basis of these pilots.

## 1. Executive progress overview

The project has progressed from a signed experimental plan to a **working local HTTP scheduling prototype**, with three heterogeneous Docker workers, a central scheduler, conventional scheduling policies, a trained preliminary CatBoost predictor, an implemented two-mode PRAS rule, and recorded pilot data. The final experimental evaluation remains incomplete.

**Completed and supported by student evidence:** Docker/Compose setup; four running containers; HTTP routing; cyclic Round Robin sanity check; initial RR/WRR/LOR workload runs; sequential capacity estimates; CatBoost training on 500 RR-generated requests; preliminary CatBoost and PRAS routing runs; analysis of PRAS score/abstention; successful congestion generation at 60 req/s; and a three-rate comparison at 20, 30 and 40 req/s.

**Observed but not established:** PRAS had lower P95 than corrected CatBoost by about 4.3% in one low-load pilot, but it **abstained 100%** of the time. This is **not evidence of effective adaptive behaviour or superior scheduling**. At higher arrival rates, worker queues and tail latency increased, but the role of stale reports has **not** been isolated.

**Not completed:** Independently calibrated sustained capacities and 60%/85% offered-load conditions; full fixed-margin comparator trials; robust mixed-load CatBoost training; meaningful positive-PRS online cases; RQ2 matched replay validation; fair model/policy benchmarking across all conditions and seeds; confidence intervals; and final dissertation-grade analysis.

### 1.1 Evidence status key

| Status | Meaning |
|---|---|
| **Verified by supplied output** | Student provided Terminal results or screenshot establishing the action/outcome on their Mac. |
| **Code present / inspected** | Implementation is visible in the repository, but not all behaviours have been demonstrated locally. |
| **Preliminary measurement** | A real pilot observation, often a single run; informative for debugging and planning only. |
| **Pending** | Required further validation, a verified runtime check, a code correction or more data. |

### 1.2 Current scientific goal

The study asks whether, when a CatBoost-based scheduler ranks three HTTP workers using periodically monitored server information, **an error-aware trust/abstention rule** can improve scheduling outcomes beyond straightforward alternatives. It first corrects an engineering issue by tracking assigned/completed requests immediately at the scheduler. It then tests whether a preference-reliability score adds benefit **after this correction**.

The four approved questions are: **RQ1** where corrected CatBoost is worse than WRR across report ages and offered loads; **RQ2** whether PRAS flags unreliable top choices; **RQ3** whether PRAS improves latency against comparative policies; **RQ4** how much additional computation PRAS adds and whether it is practical.

## 2. Actual system being built

The system is a **real HTTP testbed with controlled, synthetic CPU workloads**. It is not a discrete-event simulator: real HTTP messages and CPU work run inside Docker, and latency is measured. The environment is nevertheless artificial: three worker containers share one physical MacBook Air M2 (16 GB RAM) and Docker's Linux virtual machine.

**Request path:** workload generator (`scripts/loadgen.py`) → central FastAPI scheduler (`scheduler/app.py`, port 8000) → one FastAPI worker (`workers/app.py`) → HTTP response → recorded CSV. Workers A, B and C expose ports 8101, 8102 and 8103 on the host and have different Docker CPU limits (1.00, 0.70 and 0.40 CPU respectively). Worker code performs CPU-intensive PBKDF2 work and uses a processing lock, intentionally creating a simple single-serving queue per worker.

**Immediately known state:** the scheduler increments its `local_outstanding` count as soon as it chooses a worker and decrements it upon completion. **Periodically monitored state:** the scheduler polls `/stats` and stores `reported_outstanding` and the age of the report. Different values or old reports are not automatically evidence of performance harm; their effect requires a controlled comparison.

**Features used by the current CatBoost model:** `worker_idx`, calibrated capacity weight, request `units`, local outstanding count, periodically reported outstanding count, and report age in milliseconds. **Predicted target:** `worker_latency_ms`, the scheduler-measured duration of the selected worker HTTP request (not the full client-to-scheduler round trip). The final research's primary metric is **client-side P95 HTTP latency**.

**PRAS rule:** order the three predicted latencies from smallest to largest; call the best and second-best A and B. Let `gap = predicted_latency_B - predicted_latency_A`. Let `E_A` and `E_B` be per-worker 80th-percentile **absolute** prediction-error allowances from up to the last 50 completed requests, seeded by calibration when insufficient history is available.

`PRS = gap - (E_A + E_B)`

If **PRS > 0**, route to predicted-best worker A. Otherwise **abstain from committing exclusively to A** and use capacity-weighted WRR between A and B. Abstention does **not** mean dropping or delaying the request. This simple rule is a heuristic, not a probability or guaranteed 80% confidence bound. The third worker can still be selected at other times when it belongs to the current top two.

## 3. Chronological implementation and results (13 December 2026)

### Milestone 1 — Development environment and container startup

**Status:** Verified by student output.

**What was done:** Confirmed Docker 28.0.4, Docker Compose v2.34.0-desktop.1 and Python 3.13.14; created a Python virtual environment; installed project requirements; ran `docker compose up -d --build`.

**Evidence:** `docker compose ps` showed `scheduler`, `worker_a`, `worker_b`, and `worker_c` all running. The scheduler mapped host port 8000; worker containers mapped 8101, 8102 and 8103.

**Why:** All subsequent model and scheduling tests depend on a functioning HTTP environment. Starting four containers is infrastructure verification, not proof that load balancing is correct.

**Research rationale / risk:** Use reproducible CPU quotas to study heterogeneous workers while acknowledging shared-host scheduling, Docker VM contention, environmental noise and MacBook thermal behaviour.

### Milestone 2 — GitHub repository and traceable research record

**Status:** Verified repository contents and log file.

**What was done:** Established the [PRAS-Adaptive-LoadBalancing repository](https://github.com/KawanRupasinghe/PRAS-Adaptive-LoadBalancing); committed the starter source, Compose configuration, scripts and tests; created `docs/RESEARCH_PROGRESS_LOG.md` as the cumulative decision log.

**Why:** Git history preserves code versions and supports reproducibility, supervisor inspection and documentation of when specific decisions were made.

**Evidence limits:** The repository was public when checked; do not commit secrets, private documents or personal data. The `.gitignore` excludes `.venv`, training model files and generated `results/*.csv`. Raw experiment results must still be retained and backed up locally or archived separately.

### Milestone 3 — First real HTTP routing and RR correctness sanity check

**Status:** Verified by student-provided six-response output.

**Command:**

```bash
for i in {1..6}; do
  curl -sS -X POST http://localhost:8000/route \
    -H "Content-Type: application/json" \
    -d '{"units":2}'
  echo
done
```

**Observed worker order:** B → C → A → B → C → A. The sequence began at B because a prior request had already advanced the cyclic RR counter.

| Request | Worker | Measured worker latency (ms) |
|---:|---|---:|
| 1 | B_medium | 33.814 |
| 2 | C_slow | 28.195 |
| 3 | A_fast | 22.439 |
| 4 | B_medium | 21.183 |
| 5 | C_slow | 19.553 |
| 6 | A_fast | 18.925 |

**Why:** Verify end-to-end request dispatch, response reception, worker identification, real response-time measurement and correct RR cycling before producing performance charts.

**Additional observation:** Selected-server report ages varied from approximately 17 to 101 ms. One request showed `reported_outstanding = 1` while `local_outstanding = 0`. This confirms that the two state representations can differ; **it does not identify the cause of the discrepancy or demonstrate a latency penalty from staleness**.

### Milestone 4 — Conventional policy pilots: RR, WRR and LOR

**Status:** Three successful **single-run** preliminary experiments, 100 requests each.

**Commands:**

```bash
python scripts/loadgen.py --policy rr --requests 100 --rate 8 --seed 1 --output results/rr_demo.csv
python scripts/loadgen.py --policy wrr --requests 100 --rate 8 --seed 1 --output results/wrr_demo.csv
python scripts/loadgen.py --policy lor --requests 100 --rate 8 --seed 1 --output results/lor_demo.csv
python scripts/report.py results/rr_demo.csv results/wrr_demo.csv results/lor_demo.csv
```

| Policy | Successful | Mean client latency (ms) | P95 client latency (ms) | Mean decision time (ms) | Mean report age (ms) |
|---|---:|---:|---:|---:|---:|
| RR | 100/100 | 36.73 | 54.47 | 0.0203 | 54.06 |
| WRR | 100/100 | 48.91 | 110.72 | 0.0406 | 56.95 |
| LOR | 100/100 | 35.38 | 55.50 | 0.0283 | 58.34 |

**Why:** Establish standard baselines, exercise the request generator and CSV/report pipeline, and provide reference methods for later RQ1/RQ3 comparisons. RR distributes equally. WRR distributes according to worker capacity. LOR uses the scheduler's immediately counted outstanding requests, avoiding ML.

**Interpretation:** RR had the lowest *observed P95*, while LOR had the lowest *observed mean*, in these specific runs. WRR was slower in this pilot, **not proven inferior**. Each policy ran only once, so the standard deviation of independent run-level P95 was correctly reported as `NaN`. The weights at this stage were the uncalibrated demo `3:2:1`.

**Critical audit note:** Current source code breaks LOR ties by **higher capacity**, while the approved proposal specifies **rotating ties**. At such low load, ties were probably common. This must be aligned with the proposal and the LOR comparison rerun before calling it a fair final baseline.

### Milestone 5 — Isolated server-capacity estimation

**Status:** Sequential calibration measured; configuration file change verified in GitHub; running container's `/state` was not explicitly supplied for independent verification.

**Command:**

```bash
python scripts/calibrate_capacity.py --repeats 30 --units 3
```

| Worker | Median isolated latency (ms) | Estimated sequential throughput (req/s) | Capacity ratio to C |
|---|---:|---:|---:|
| A_fast | 28.35 | 35.21 | 2.79 |
| B_medium | 29.29 | 24.42 | 1.94 |
| C_slow | 89.75 | 12.61 | 1.00 |

**Decision:** Replace initial illustrative `CAPACITY_WEIGHTS: "3,2,1"` with **`"2.79,1.94,1"`**, preserving a measured basis for both whole-cluster WRR and the two-worker PRAS fallback. GitHub's `compose.yaml` shows the updated value. The implied shares for all-worker WRR are approximately **48.7% A, 33.9% B and 17.5% C**.

**Why:** Capacity-sensitive routing should not derive its weights from guesses. The same fixed weights should be applied consistently across policies that use WRR.

**Limitations:** These are short **sequential** throughput estimates, not stable maximum concurrent throughput. The workers share host CPU resources; weights may shift with contention and workload size. Final experiments require sustained, independent calibration. There is also no definitive proof in the shared runtime output that the scheduler container was recreated after editing Compose; verify `/state` when resuming.

**Verification command:**

```bash
docker compose up -d --no-deps --force-recreate scheduler
curl http://localhost:8000/state
# Confirm "weights": [2.79, 1.94, 1.0]
```

### Milestone 6 — Collection of RR training records and first CatBoost model

**Status:** Training completed; student supplied training output.

**Commands:**

```bash
python scripts/loadgen.py --policy rr --requests 500 --rate 10 --seed 101 --output results/rr_training.csv
python scripts/train.py results/rr_training.csv
curl -sS -X POST http://localhost:8000/reload-model
```

**Why train on RR data?** The initial RR data-collection policy samples all workers, rather than selecting only the worker favored by a previously trained model. This provides an initial supervised dataset with six observed features and the actual request outcome. It does **not** automatically remove biases caused by workload coverage or collection policy.

**How training works:** The script uses a CatBoost regressor to estimate the numerical `worker_latency_ms` target, training on a chronological initial segment and checking later records. A single trained model predicts candidate latency for each of the three workers; there is no separate CatBoost model per worker. The model is saved to `models/catboost.cbm` and initial error-allowance settings to `models/calibration.json`.

| Training observation | Result |
|---|---:|
| Total collected RR records | 500 |
| Model-fitting records (75%) | 375 |
| Later chronological holdout records (25%) | 125 |
| Holdout mean absolute error (MAE) | **3.11 ms** |
| Initial 80th-percentile absolute error allowance, A | 3.961 ms |
| Initial 80th-percentile absolute error allowance, B | 5.309 ms |
| Initial 80th-percentile absolute error allowance, C | 3.663 ms |

**Why absolute errors?** They quantify how far predictions deviate from outcomes without positive and negative errors cancelling. PRAS compares the top-two predicted gap with recent absolute-error allowances. The holdout error allowances seed PRAS until enough completed online requests are available.

**Limitations:** `10 req/s` is a lightly loaded setting. A reported **3.11 ms MAE** means only that the model did well on this *particular nearby holdout*, not that it can predict congested response times. The script also uses the holdout in early stopping and error calibration, so it is **not a completely untouched final test set**. Final research requires distinct collection, calibration, validation and test periods.

### Milestone 7 — First corrected CatBoost and PRAS pilot comparison

**Status:** Both algorithms processed 150 of 150 requests; student provided one summary run per policy.

**Commands:**

```bash
python scripts/loadgen.py --policy catboost --requests 150 --rate 10 --seed 2 --output results/catboost_demo.csv
python scripts/loadgen.py --policy pras --requests 150 --rate 10 --seed 2 --output results/pras_demo.csv
python scripts/report.py results/catboost_demo.csv results/pras_demo.csv
```

| Metric | Corrected CatBoost | PRAS |
|---|---:|---:|
| Successful / attempted requests | 150/150 | 150/150 |
| Mean client latency (ms) | 33.08 | 31.90 |
| P95 client latency (ms) | 56.86 | 54.43 |
| Mean scheduler decision time (ms) | 0.7781 | 0.7783 |
| Mean monitored report age (ms) | 57.47 | 56.55 |
| Abstention rate | 0% (no abstention policy) | **100%** |

**What the arithmetic says:** PRAS P95 was **2.43 ms** below corrected CatBoost P95, an approximately **4.3% difference** in this one pilot, at 10 req/s. This does **not** meet the proposal's prospective >=5% criterion even as a point estimate, and the criterion applies to a **different primary condition** (100 ms monitoring / ~85% capacity) with repetitions. It is inappropriate to declare an improvement from this pilot. These 150-request, 10 req/s runs are also **not directly comparable** to the earlier 100-request, 8 req/s RR/WRR/LOR runs.

**Major finding:** PRAS **abstained for all 150 requests**. Therefore its pilot was effectively **top-two capacity-WRR**, not evidence of effective switching between its trust and abstention decisions. Seeing a slightly better P95 does not show that error feedback helped.

**Overhead limitation:** Current `decision_overhead_ms` includes shared CatBoost inference, so the difference between ~0.7781 and ~0.7783 ms does **not** isolate the incremental PRAS score/fallback computation. Before RQ4 measurement, separately time model inference and the extra PRAS step; do not infer the incremental cost from these aggregate values.

### Milestone 8 — Diagnose 100% abstention using saved PRS values

**Status:** Analysis completed from student-provided CSV summary.

**Command:**

```bash
python - <<'PY'
import pandas as pd
x = pd.read_csv('results/pras_demo.csv')
print(x['prs_ms'].describe().round(3))
print(x['worker_name'].value_counts())
print('Abstention:', 100*x['abstained'].mean(), '%')
```

| PRS statistic | Observed value (ms) |
|---|---:|
| Count | 150 |
| Mean | **-7.702** |
| Standard deviation | 1.172 |
| Minimum | -10.587 |
| 25th percentile | -8.494 |
| Median | -7.728 |
| 75th percentile | -7.136 |
| Maximum | **-4.486** |

**Selected workers during PRAS run:** A_fast = 78; B_medium = 41; C_slow = 31. **Abstention:** 100%.

**Interpretation:** Every observed PRS was negative. The predicted top-two gap never exceeded the sum of relevant recent error allowances. The fact that all three workers were selected does not contradict top-two fallback: the identity of the current top two can change between decisions.

**Why diagnose instead of altering thresholds?** Arbitrarily lowering error margins to force positive PRS values would bias the study toward a desired result. The correct next step is to inspect the prediction-gap distribution and error histories under realistic queueing conditions, and show whether both decisions naturally occur. Only a separate, preregistered sensitivity analysis should vary the rule's parameters.

### Milestone 9 — Diagnose low-load training/test conditions

**Status:** Completed from student-executed CSV checks.

**Observed at 10 req/s:**

| Dataset | Requests | Requests with local outstanding > 0 | Max local outstanding | Max queue wait (ms) |
|---|---:|---:|---:|---:|
| `rr_training.csv` | 500 | **0** | 0 | 0.067 |
| `pras_demo.csv` | 150 | **0** | 0 | 0.025 |

**Why this matters:** In these runs, no incoming request was assigned to a worker that the scheduler already knew to have an in-flight request. The model had almost no examples of queue buildup. At roughly 10 requests per second, mean interarrival spacing is 100 ms, often longer than an individual service time. This helps explain why the training data lacked important high-load features. It does **not** by itself prove why every PRS was negative.

**Decision:** Do not retrain on more identical low-load samples. First demonstrate meaningful queueing and identify reasonable workload ranges.

### Milestone 10 — Heavy-load stress test at 60 req/s

**Status:** 600 successful requests; student supplied diagnostic results.

**Command:**

```bash
python scripts/loadgen.py --policy rr --requests 600 --rate 60 --poisson --units 3 --seed 201 --output results/rr_concurrent_60.csv
```

| Metric | Observed result |
|---|---:|
| Successful requests | 600/600 |
| Requests with `local_outstanding > 0` on chosen worker | **383/600 (63.8%)** |
| Maximum local outstanding requests on selected worker at dispatch | **67** |
| Maximum worker queue wait | **5,119.52 ms** |
| Mean client latency | **871.37 ms** |
| P95 client latency | **4,180.07 ms** |

**Why:** Test whether the real Docker workers and scheduler can exhibit overlapping requests, queues and latency degradation — a necessary operating condition for research into load-state-dependent decisions.

**Interpretation:** Strong congestion was observed. These results are consistent with service queues building faster than they can drain under the tested arrivals and shared-host conditions; exact bottleneck attribution requires more logging. At this load, P95 exceeds four seconds and the run may be unsuitable for stable, moderate/heavy conditions until sustained capacity and hardware interference are characterized.

**Important caveats:** `--rate 60` means **offered requests per second**, not the `60%` offered-load condition in the proposal. This run used 600 requests and seed 201, whereas later 20/30/40 runs used 300 and seed 202; it is a separate stress demonstration rather than a matched rate comparison. No causal claim about stale telemetry is justified by overload alone.

### Milestone 11 — Traffic-intensity sweep at 20, 30 and 40 req/s

**Status:** Three successful single-run pilots; 300 requests per rate.

**Commands:**

```bash
python scripts/loadgen.py --policy rr --requests 300 --rate 20 --poisson --units 3 --seed 202 --output results/rr_20rps.csv
python scripts/loadgen.py --policy rr --requests 300 --rate 30 --poisson --units 3 --seed 202 --output results/rr_30rps.csv
python scripts/loadgen.py --policy rr --requests 300 --rate 40 --poisson --units 3 --seed 202 --output results/rr_40rps.csv
```

| Rate (req/s) | Success | Requests with local outstanding > 0 | Maximum local outstanding | Mean client latency (ms) | P95 client latency (ms) | Max queue wait (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| **20** | 300/300 | 13 (4.3%) | 1 | 36.68 | 51.57 | 28.19 |
| **30** | 300/300 | 45 (15.0%) | 3 | 43.91 | 113.99 | 111.81 |
| **40** | 300/300 | 91 (30.3%) | 4 | 63.37 | 218.02 | 252.18 |

**Why:** Find a manageable traffic range in which there are both idle-worker and queued-worker situations. This produces more informative training and pilot conditions than 10 req/s, without the severe queue buildup of the 60 req/s stress run.

**Observation:** In these individual RR runs, the fraction of requests encountering outstanding work rose from **4.3% to 15.0% to 30.3%**, alongside an increase in observed P95 from **51.57 ms to 113.99 ms to 218.02 ms**. The maximum recorded wait also rose.

**What this supports:** The testbed is responsive to workload intensity, and **30–40 req/s is a promising preliminary region for studying changing load**. The exact useful range and the proposal's 60%/85% conditions cannot be selected rigorously until independent sustained-throughput calibration and repeated trials.

**What this does not support:** No demonstration that stale information caused the latency increase; no head-to-head PRAS advantage; no statistically established rate-response curve. Each rate has only one seeded run, and the total run durations differ when request counts are fixed and arrival rates change.

## 4. Key decisions and their scientific reasons

| Decision made | Why it was made | Status / evidence |
|---|---|---|
| Use three real Docker HTTP workers with different CPU quotas | Recreate a controllable, heterogeneous routing setting without purchasing servers. | Implemented; four containers verified. |
| Begin with RR/WRR/LOR rather than PRAS | Verify routing, measurements, queue behaviour and strong simple alternatives before interpreting ML. | Pilots completed; LOR tie behaviour needs correction. |
| Keep immediate local dispatch/completion counts alongside periodic reports | Avoid confusing basic untracked dispatches with stale telemetry; test PRAS beyond a corrected baseline. | Present in source; differences observed. |
| Calibrate WRR weights | Avoid arbitrary routing shares when comparing weighted methods. | Sequential 2.79:1.94:1 estimate; sustained calibration pending. |
| Train one CatBoost regressor from RR request traces | Build an initial supervised latency predictor with cross-worker coverage. | Model built, MAE 3.11 ms on low-load holdout. |
| Use recent absolute errors to judge the top-two gap | Prevent overtrusting a small predicted advantage relative to observed errors. | PRAS logic implemented, but only fallback observed in pilot. |
| Diagnose 100% abstention instead of reducing the threshold | Prevent tuning merely to manufacture adaptive behaviour. | PRS distribution measured: all negative. |
| Increase offered rate and use Poisson arrivals | Create actual concurrent outstanding work and realistic variability in arrival spacing. | 60 req/s stress and 20/30/40 sweep completed. |
| Keep 60 req/s as a stress pilot, not the main workload | Severe queueing can dominate results and mask interpretable policy differences. | 4,180.07 ms P95 at 60 req/s. |
| Retain both positive and negative findings | Scientific validity depends on fair tests, not necessarily a PRAS win. | Explicit methodological commitment; final testing pending. |

## 5. Code and methodology audit: issues to resolve before final comparisons

The following are **code-review observations and planned fixes**, not reasons to discard the pilot logs.

1. **LOR tie-breaking mismatch (priority high).** In `scheduler/algorithm.py`, the current tie key prefers higher-capacity workers: `min(..., key=(local_counts[i], -weights[i], i))`. The proposal states that LOR rotates ties. Align the algorithm with the declared policy or document and formally justify an amendment; rerun LOR after correction.
2. **Unnecessary prediction for conventional policies (priority high).** In `scheduler/app.py`, when CatBoost has been loaded, predictions are computed for every request even under RR, WRR and LOR. This can add unnecessary overhead and affect fair policy comparisons. Run inference only for policies that need it, and distinguish prediction time from policy-decision time.
3. **Insufficient feature and decision logging for rigorous PRAS validation (priority high).** Existing CSV logs include the selected worker's features and predicted latency, along with PRS and top-two identifiers. The final RQ2/abstention analysis should capture **all three predictions**, top-two gap, both error allowances, complete candidate state and actual report age at every decision without fabricating outcomes for unselected servers.
4. **Low-load training distribution (priority high).** The initial data contained zero outstanding requests at dispatch, so it cannot establish prediction quality under congestion. Gather a balanced training dataset over varied request sizes, arrival rates, and measured state ages; keep later calibration and final testing separate.
5. **Capacity weights are provisional (priority high).** The initial calibration is sequential. Measure stable throughput in isolated representative runs under controlled concurrent demand; freeze weights *before* final comparisons and apply them consistently.
6. **No independent test of PRS flag correctness (priority high).** An abstention rate is not the same as detecting wrong preferences. RQ2 needs matched, independently replayed probes comparing actual server outcomes under controlled situations, including clear/wrong/ambiguous labels as specified in the proposal.
7. **Fairness and uncertainty (priority high).** The final five primary policies are three-server WRR, LOR, corrected CatBoost, fixed-margin top-two fallback and PRAS. Compare them across 20/100/250 ms monitoring intervals and about 60%/85% measured capacity; use at least eight independent seeded repetitions per condition (minimum 240 main runs). Randomize policy order, record host contention/temperature proxies when available, and compute trial-level intervals.
8. **Target and timing consistency (priority medium).** Separate scheduler-side worker latency, client-to-scheduler latency, CatBoost inference, and PRAS-only overhead. Avoid calling the worker-side value end-to-end client latency. Watch for telemetry sampling timestamp/clock-skew issues in Docker.
9. **Out-of-distribution, feedback and selection bias (priority medium).** A model trained under RR may behave differently under CatBoost/PRAS allocation. Keep training/serving features identically defined and perform the limited on-policy retraining check described in the proposal; record error histories for servers rarely selected.
10. **Reproducibility and proof (priority medium).** Record Git commit SHA, Docker resource settings, request generator parameters, model file metadata, scripts, seeds, warm-up and failure counts. A successful code demonstration and 100% success rates are not proof of scientific benefit.

## 6. Mapping current evidence to the four research questions

| Research question | Progress so far | What remains before it can be answered |
|---|---|---|
| **RQ1: measured report ages / loads where corrected CatBoost has higher P95 than WRR** | Report age logging implemented; load-dependent queueing demonstrated; a low-load CatBoost pilot exists. | Matched corrected-CatBoost-versus-WRR comparisons at controlled loads and telemetry ages, with replicated P95 comparisons. |
| **RQ2: can PRAS identify unreliable predicted preferences?** | PRS and abstention implemented; the initial run flags 100% of cases. | Independently replayed, matched candidate comparisons; error-detection and false-alert rates, plus ambiguous-case counts. |
| **RQ3: does PRAS outperform existing methods?** | RR, WRR, LOR, CatBoost and PRAS have been exercised; a fixed-margin policy exists in source. | Fair same-condition experiments against five approved main policies; 100% fallback must be addressed; no positive claim yet. |
| **RQ4: what extra computation does PRAS add?** | Total decision time is logged; ~0.778 ms mean in the two predictive pilots. | Isolate common inference from PRAS-only scoring/bookkeeping/fallback overhead; measure median/P95 across repeated runs. |

## 7. Results inventory and evidence traceability

| File / evidence | Origin and meaning |
|---|---|
| `results/rr_demo.csv`, `wrr_demo.csv`, `lor_demo.csv` | Three 100-request baseline pilots at 8 req/s, seed 1. |
| `results/rr_training.csv` | Initial 500-request RR CatBoost training collection at 10 req/s, seed 101. |
| `models/catboost.cbm`, `models/calibration.json` | Preliminary trained model, low-load holdout MAE and initial error allowances; do not treat as final research artifacts. |
| `results/catboost_demo.csv`, `pras_demo.csv` | 150-request model/policy pilots at 10 req/s, seed 2. |
| `results/rr_concurrent_60.csv` | Separate 600-request Poisson stress experiment at 60 req/s, seed 201, units 3. |
| `results/rr_20rps.csv`, `rr_30rps.csv`, `rr_40rps.csv` | Three 300-request Poisson rate sweeps, seed 202, units 3. |
| `results/run_summary.csv` | Most recently generated trial summary; the reporting script overwrites this file on subsequent use, so preserve dated copies if needed. |
| GitHub project and `docs/RESEARCH_PROGRESS_LOG.md` | Code and evolving methodology/progress log; Git history documents changes, while run CSVs are presently local. |

**Evidence completeness note:** All numbers above were transcribed from the student's shared Terminal outputs, not recovered from the user's private local data folder. Preserve original CSV files with their generation commands. Save model metadata and the exact code version used for each experiment.

## 8. Next work plan before the two December deadlines

**Before the 16 December supervisor update:** Verify active scheduler weights; preserve the current CSV outputs; patch LOR tie rotation and remove model inference from non-predictive policies; collect more representative RR data under **multiple moderate traffic rates** (initial candidates 20/30/40 req/s, not automatically final loads); train and inspect a new CatBoost model using proper data separation; test PRAS under nontrivial outstanding counts and log whether both branches occur; run fixed-margin pilot; update this log with actual new outputs. Do not promise all corrections or final experimental results are completed.

**For the 19 December physical presentation:** Prepare a brief architecture slide, evidence of four running containers, an example RR routing trace, the baseline/capacity tables, CatBoost holdout results with limitations, PRAS formula and 100% abstention diagnostic, the congestion rate-sweep results, key audit corrections and a clear plan for full evaluation. If demonstrating live, keep a small known-good run and screenshots/CSV backups.

**After the progress meeting:** Perform robust sustained-capacity calibration and verify offered-load targets, freeze predictor/weights/threshold settings, complete the five-policy × six-condition × eight-seed primary design, execute independent RQ2 matched-replay probes, isolate PRAS overhead and analyse run-level P95 differences with confidence intervals. Negative or inconclusive findings remain valid if measured transparently.

## 9. Glossary for supervisor discussion

- **HTTP request:** A message from a client asking a server to perform work and return a response.
- **Worker:** One of the three Docker-hosted HTTP server processes that executes CPU-intensive tasks.
- **Load balancer / scheduler:** The central service choosing which worker receives each request.
- **Round Robin (RR):** Cycles through workers equally without using current performance estimates.
- **Weighted Round Robin (WRR):** Cycles while giving larger shares to higher-capacity workers.
- **Least Outstanding Requests (LOR):** Chooses a worker with the fewest currently in-flight assigned requests.
- **CatBoost regression:** An existing gradient-boosted decision-tree algorithm used here to predict worker HTTP latency in milliseconds.
- **Local outstanding:** Requests the scheduler has assigned to a worker that have not yet completed.
- **Reported outstanding:** Worker-state measurement obtained through periodic telemetry; it may be old by decision time.
- **Report age:** Time elapsed since the monitored worker-state sample was taken.
- **Prediction error:** Observed latency minus predicted latency; **absolute error** ignores the sign and records magnitude.
- **Error allowance:** A recent high-quantile summary of completed absolute errors for one worker, used as a simple uncertainty heuristic.
- **PRS:** Predicted top-two latency gap minus the two workers' current error allowances.
- **Adaptive abstention:** Route to the predicted best when PRS is positive; otherwise use weighted WRR among the two best predicted workers.
- **P95 client latency:** A value at or below which approximately 95% of client-observed request latencies lie in one run; captures tail delay.
- **Offered rate vs offered load:** `--rate 30` means 30 attempted arrivals per second; it is **not** 30% or 60% of server capacity without calibration.
- **Pilot vs validated experiment:** A pilot checks that the system works and reveals issues; a validated experiment controls confounders and uses independent repetitions to support conclusions.

## 10. References and source basis

1. **Approved proposal:** P W K W Rupasinghe, *Preference-Reliability-Aware Scheduling with Adaptive Abstention under Stale Worker-State Information*, SLIIT research proposal, November 2026, project J26-COM-032. Section 3 specifies the single-CatBoost, top-two PRAS rule and the planned comparisons; section 5 sets the research work plan.
2. **Principal benchmark cited in the proposal:** E. Rahimov and T. Aghayev, “Predictive Load Balancing in Distributed Systems: A Comparative Study of Round Robin, Weighted Round Robin, and a Machine Learning Approach,” *Engineering Proceedings*, 122(1), article 26, 2026, DOI [10.3390/engproc2026122026](https://doi.org/10.3390/engproc2026122026). The paper motivates the question but does not establish that stale information alone caused its results.
3. **Prototype source and reproducibility:** [GitHub — PRAS-Adaptive-LoadBalancing](https://github.com/KawanRupasinghe/PRAS-Adaptive-LoadBalancing), files `compose.yaml`, `workers/app.py`, `scheduler/app.py`, `scheduler/algorithm.py`, `scripts/loadgen.py`, `scripts/train.py`, `scripts/calibrate_capacity.py` and `scripts/report.py`.
4. **Measurements:** Student-provided Terminal outputs and screenshots dated 13 December 2026. Numbers in this log were not invented or simulated by the report author.

## 11. Template for future dated entries

```text
### YYYY-MM-DD — Milestone name
Status: Planned / implemented / verified / preliminary
Goal and scientific reason:
Code changed and Git commit:
Experiment commands and parameters:
Observed results and file paths:
Interpretation without overclaiming:
Threats to validity / follow-up checks:
Next decision:
```

## 12. Implementation updates

### 2026-12-13 — LOR rotation and policy-specific inference

Implemented and verified locally. This entry supersedes the first two implementation findings above for tie-breaking and inference. Separate timing instrumentation remains open.

LOR previously favored higher capacity at equal outstanding counts. This could concentrate low-load traffic on one worker and diverged from the approved rotating baseline. Loading a model also made RR, WRR and LOR pay inference costs and accumulate prediction errors for decisions that used no predictions. These behaviors could distort policy comparisons.

- In `scheduler/algorithm.py`, LOR ranks workers by local outstanding count and then cyclic distance from its cursor. In `scheduler/app.py`, the cursor starts at zero, moves to the worker after each LOR selection and resets with decision state. This skips workers outside the current minimum and keeps RR independent.
- Only CatBoost, fixed margin and PRAS call the loaded model. Only PRAS computes error allowances. Its score and abstention threshold are unchanged. Baselines return null predicted latency, so the existing history guard skips them. Feature order, immediate local counting, response fields and CSV logging are unchanged.
- Added route and decision tests in `tests/test_algorithm.py`, package import support and the scheduler's FastAPI dependency in `requirements-local.txt`.

Verification on 2026-12-13

- `python -m pytest -q` in the project virtual environment passed all 15 tests with four FastAPI lifecycle deprecation warnings. Coverage includes changing ties, model calls, local counts, history updates and positive, zero and negative PRS decisions.
- An isolated Docker run used the existing scheduler image with edited source and trained model mounted read-only. After correcting a nested mount error, three sequential route calls per policy passed (18 total). LOR selected 0, 1, 2. Only predictive requests returned predictions and nine error samples accumulated. Local counts returned to zero.

Worker responses were simulated. This did not test live telemetry, concurrent load or CSV output end to end. The running services and previous results were left intact. Rebuild the scheduler and rerun affected comparisons before interpreting performance. No training or workload settings changed.
\n\n---\n\n## 13. Continued implementation and empirical findings (13–14 December 2026)

**Record update:** 14 December 2026  
**Scope:** Continuation of the 13 December log above. Entries below are supported by student-provided Terminal outputs and are **exploratory observations, not final or statistically confirmed research findings**. Preserved data files remain on the local machine; this Markdown log is not a replacement for the original CSVs and slowdown event logs.

### 13 December (later) — Fairness correction, mixed-load training and six-policy pilot

**Code:** In the `fix/scheduling-fairness-and-inference` branch, modified LOR to rotate ties among workers with equal local outstanding counts. Restricted CatBoost inference to predictive policies (CatBoost, fixed-margin and PRAS), removing it from RR/WRR/LOR. The earlier code audit's LOR/inference concerns are therefore **resolved in the tested branch**, though independent overhead timing remains pending.

**More representative training collection:** Three RR Poisson datasets with 500 requests each at 20, 30 and 40 req/s (`results/train_rr_20.csv`, `train_rr_30.csv`, `train_rr_40.csv`). One preliminary CatBoost model fitted 1,125 records and used 375 later records for early stopping/error calibration; holdout MAE **13.52 ms**. Per-worker seeded 80th-percentile absolute-error allowances: A **4.200 ms**, B **3.964 ms**, C **59.709 ms**. The calibration/holdout set is not an untouched final test set; the worker-C allowance merits diagnostic analysis.

**Six-policy single-run pilot:** Each policy was evaluated on 300 seeded Poisson requests at 40 req/s. Results are client-side P95 in milliseconds; **one run per policy**, no statistical comparison is justified.

| Policy | RR | WRR | LOR | CatBoost | Fixed margin | PRAS |
|---|---:|---:|---:|---:|---:|---:|
| P95 client latency (ms) | 130.69 | 86.27 | 69.81 | 61.25 | 58.44 | 71.08 |

PRAS abstained **96.67%** of the time in this pilot and underperformed both corrected CatBoost and fixed margin. A separate 300-request PRAS diagnostic (seed 404) saw **96.00%** abstention; 12 decisions trusted the predicted best. These results show the algorithm implements both decision branches but do not show that its uncertainty judgments are useful.

### 14 December — Code instrumentation, validation and dashboard

Applied the `scripts/apply_instrumentation.py` patch to `scheduler/app.py` and `scripts/loadgen.py` for richer per-decision observability and comparison diagnostics. **19 automated tests passed** (`python -m pytest -q`), with four nonfatal FastAPI lifecycle deprecation warnings. Validated PRAS decision flags/PRS arithmetic for **300** batch decisions and **600** slowdown decisions; both checks found **zero inconsistencies**. This verifies internal rule consistency, not preference correctness.

Added a Streamlit dashboard reading local `results/*.csv`, offering policy/monitoring/rate/seed filters, comparison plots and diagnostics. A Plotly `numpy.bool` to Python `bool` issue occurred in `dashboard.py`; a code correction was supplied. Do not claim all dashboard panels successfully render until verified in the local browser after the fix.

### 14 December — Thirty randomized-order policy pilot runs

**Experiment design:** WRR, LOR, corrected CatBoost, fixed-margin and PRAS; monitored update intervals **20/100/250 ms**; offered rate **40 req/s**; random seeds **501/502**; **300 requests per run**. The script randomized policy order within each block. All **30 runs completed successfully** (9,000/9,000 requests, no reported failures), with outputs in `results/batch_dec14/` and the experiment manifest.

| Policy | 20 ms: mean run-P95 | 100 ms: mean run-P95 | 250 ms: mean run-P95 |
|---|---:|---:|---:|
| WRR | 141.44 | 57.25 | 58.24 |
| LOR | 80.39 | 78.59 | 70.82 |
| CatBoost | 77.00 | 58.69 | 54.51 |
| Fixed margin | 52.17 | 63.59 | 65.30 |
| PRAS | 57.39 | 60.12 | 63.43 |

*Units: milliseconds. Each cell averages the two separate run-level P95 values, not individual request P95 values pooled across runs.* One WRR run at 20 ms (seed 502) recorded P95 **229.23 ms**, illustrating volatility. Neither consistent PRAS superiority nor a causal monitoring-age trend is established with only two seeds and one physical machine.

### 14 December — Worker B CPU-throttling experiments, four seeds

**Manipulation:** Within test runs, temporarily reduced Worker B CPU quota **0.70 -> 0.20 CPU** for **5 seconds**, beginning **2 seconds** into the trial; controls were run without throttling. Two policies (CatBoost and PRAS), two conditions (control and slowdown), four seeds (**701–704**), **600 requests per run** = **16 runs**, 9,600 requests. Control/slowdown run CSVs and timestamped `.events.json` files are stored in `results/slowdown/`.

**Full-run P95 (ms):**

| Seed | CatBoost control | PRAS control | CatBoost slowdown | PRAS slowdown |
|---|---:|---:|---:|---:|
| 701 | 63.57 | 51.78 | 98.58 | 79.35 |
| 702 | 53.68 | 60.51 | 89.54 | 104.19 |
| 703 | 64.24 | 67.09 | 106.66 | 188.95 |
| 704 | 55.69 | 61.25 | 99.76 | 110.67 |
| Mean | **59.30** | **60.16** | **98.63** | **120.79** |
| SD across runs | 5.40 | 6.31 | 7.03 | 47.40 |

**Finding:** In the slowdown condition PRAS had a **22.5% higher mean run-level P95** than corrected CatBoost, with greater variability. The favorable seed 701 result was not replicated in seeds 702, 703 or 704. This observation does **not** support a PRAS improvement claim.

**Requests started during the actual CPU-throttling window (P95 ms):**

| Seed | CatBoost | PRAS | CatBoost % assigned to B | PRAS % assigned to B | PRAS full-run abstention |
|---|---:|---:|---:|---:|---:|
| 701 | 184.33 | 175.70 | 22.3% | 23.3% | 90.3% |
| 702 | 172.29 | 255.56 | 20.6% | 16.6% | 91.2% |
| 703 | 204.69 | 236.37 | 17.6% | 19.6% | 91.3% |
| 704 | 172.93 | 204.80 | 20.6% | 18.2% | 92.7% |

Queue wait was higher under PRAS in three of the four slowdown-window comparisons. The allocation share to slowed Worker B was similar between methods and does not alone explain the latency difference. These experiments do not identify the true counterfactual fastest worker for each routing decision.

### 14 December — Offline telemetry-feature ablation

Three 500-request RR datasets were evaluated with chronological partitions: **900 train / 300 validation / 300 test**. The test segment has a heavier offered workload than the training segment; treat this as a **distribution-shift stress diagnostic**, not a controlled causal test of information age.

| Model | Test MAE (ms) | Test RMSE (ms) |
|---|---:|---:|
| CatBoost using local features only | **26.2548** | **64.4491** |
| CatBoost using local features plus reported outstanding and report age | 26.6330 | 65.0622 |

In this evaluation, telemetry features increased MAE by **0.3782 ms (~1.44%)**, so added predictive value was **not demonstrated**. Results saved to `results/ablation/ablation_results.json`. The models had the same train/validation/test record partitions but each model selected its own best training iteration. This comparison alone cannot show that stale telemetry is harmful or redundant in all workloads.

**Per-worker test MAE, local-only model:** A 4.0215 ms, B 3.8957 ms, **C 70.8471 ms**. Worker C showed the strongest training-to-testing shift:

| Worker C phase | Mean latency (ms) | P95 latency (ms) | Mean queue wait (ms) | Mean local outstanding |
|---|---:|---:|---:|---:|
| Training | 29.39 | 60.67 | 0.44 | 0.04 |
| Validation | 53.32 | 172.56 | 17.44 | 0.47 |
| Test | 107.71 | 319.00 | 53.74 | 1.21 |

A large shift in queueing and congestion is a plausible explanation for Worker C's large prediction errors. Stale worker reports have **not** been identified as the cause.

### Summary of current research position and actions

- **Working:** Three CPU-processing Docker workers; central scheduler; six baseline/proposed policies; CatBoost model; PRAS reliability rule; seeded experiment generator; richer logging and a Streamlit dashboard; 19/19 tests passed, 900 PRAS internal decision checks with zero inconsistencies.
- **Current negative or inconclusive evidence:** PRAS did not consistently outperform corrected CatBoost or fixed-margin fallback; at the four-seed slowdown comparison it underperformed CatBoost on mean run-level P95. Local+telemetry features did not improve offline MAE in the tested distribution shift.
- **Unresolved scientific risk:** The scheduler already knows its own dispatched-but-unfinished request counts. The research must prove any additional decision-reliability problem remains meaningful beyond this local correction; otherwise the intended PRAS contribution is weak.
- **Required next work:** Sustainably calibrate system capacity for the approved ~60%/~85% conditions; collect independent training/calibration/validation/test periods; validate PRAS flags via matched replay probes (wrong/correct/ambiguous preferences); establish false-alert rates; isolate PRAS-only overhead; run enough independent seeds and assess uncertainty. Document any scope adjustment with supervisor approval.
- **Evidence:** Keep original CSVs, seeds, manifests, slowdown event timestamps, model/calibration files, source revisions and Terminal outputs. Screenshots are supplemental evidence, not replacements for reproducible raw records.

**Research integrity note:** All reported numerical values here are from student-provided Terminal outputs. They have not been re-computed from direct access to the local raw experiment CSV files. Avoid claims of statistically significant improvement, a causal staleness effect or PRAS superiority from these exploratory trials.

---

## 14. RQ2 idle-state matched-probe feasibility pilot (14 December 2026)

**Status: Completed exploratory pilot, not definitive RQ2 validation.** The pilot tested whether PRAS abstention coincided with independently measured worker preference correctness under intentionally *idle* conditions, with an optional Worker B CPU slowdown. The code and 7 RQ2-specific tests were added under `scripts/rq2_idle_matched_probes.py`, `tests/test_rq2_idle_matched_probes.py` and `docs/RQ2_PILOT_INSTRUCTIONS.md`.

**Procedure:** Monitoring intervals of 20, 100 and 250 ms; 20 situations per interval (10 normal and 10 slowed); three direct measurements of each of three workers for each situation; 60 reference decisions and 540 direct worker probes in total. Requests used `units` 1–4. Worker B's quota changed from 0.70 to 0.20 CPU for slowed cases and was restored to 0.70 CPU; the result JSON explicitly reports `cpu_restoration_confirmed: true`. The three direct measurements for each worker were summarized with their median and a 10% tolerance for classifying whether the predicted preferred worker was clearly correct, clearly incorrect or ambiguous.

**Command used:**

```bash
python scripts/rq2_idle_matched_probes.py \
  --monitoring-ms 20 100 250 \
  --situations 20 \
  --repeats 3 \
  --seed 901 \
  --output-dir results/rq2/rq2_idle_pilot_s901
```

**Results (student-supplied Terminal output and `summary.json`):**

| Outcome of CatBoost's preferred worker | Number of situations | PRAS abstained |
|---|---:|---:|
| Clearly incorrect | 7 | 7 |
| Clearly correct | 4 | 4 |
| Ambiguous (within tolerance) | 49 | 49 |
| **Total** | **60** | **60 (100%)** |

By monitoring interval/context, the incorrect/correct/ambiguous counts were: 20 ms normal 1/0/9, 20 ms slow 2/1/7, 100 ms normal 0/0/10, 100 ms slow 1/0/9, 250 ms normal 2/0/8, and 250 ms slow 1/3/6.

**Interpretation:** Sensitivity on the *seven clearly incorrect cases* was 7/7 (100%), but the *four clearly correct cases* were also all flagged (4/4, 100% false-alert rate on this tiny labelled subset). Since **all 60 cases were flagged**, the mechanism demonstrated **no discrimination** between correct and incorrect preferences in this pilot. The large ambiguous group (49/60) and small labelled denominators sharply limit inference. In particular, the 100% sensitivity is a trivial consequence of always abstaining, not evidence of useful detection.

**Validity limits:** These were sequential idle-state direct probes, not true simultaneous outcomes of all candidate choices for the same queued production request. There was no background traffic or meaningful queue build-up; direct-probe medians are only approximate counterfactual labels. Results do **not** establish preference reliability under congestion, true stale-telemetry effects, or a causal latency improvement.

**Preserved artifacts:** `results/rq2/rq2_idle_pilot_s901/summary.json`, `reference_decisions.csv` and `direct_probe_measurements.csv`. An earlier smoke-run folder (`results/rq2/smoke_s900/`) also appears in the results inventory; its full run outcome is not independently documented in this log.

## 15. Prototype V1 repository and evidence checkpoint (14 December 2026)

**Git checkpoint:** The feature branch `fix/scheduling-fairness-and-inference` was merged and pushed to `main`. Recorded main merge SHA: `cb21e1f` (full commit view: https://github.com/KawanRupasinghe/PRAS-Adaptive-LoadBalancing/commit/cb21e1f72eee931ec16c2cc30410bfc26d104083). The merge includes the scheduler fairness/inference corrections, instrumentation, the results dashboard, experiment scripts, RQ2 probe scripts, tests and documentation. **Prototype V1** means a preserved implementation checkpoint, not a validated or completed research result.

**Latest automated verification:** On 14 December, `python -m pytest -q` returned **26 passed, 4 warnings in 1.14 s**. The four warnings concern deprecated FastAPI startup/shutdown event registration, not failed tests. An accompanying `docker compose ps` record shows four running containers (`scheduler`, `worker_a`, `worker_b`, `worker_c`). This validates checked behaviors, not all research hypotheses.

**Local results inventory audit:** `ALL_SAVED_RESULTS.txt` lists **87** entries under `results/`: **74 CSVs**, **11 JSON files** (including 8 slowdown event logs), and **2 CatBoost `.cbm` files** from ablation. The saved files cover early demos, three RR training datasets, mixed-load pilots, 30 comparative runs, 16 control/slowdown runs, ablation and the RQ2 smoke/main pilot. `GIT_HISTORY.txt`, `DOCKER_STATUS.txt`, and `TEST_RESULTS.txt` were also saved. These inventories demonstrate paths recorded on the student's machine; they do **not** prove each file's bytes are intact in the independently created compressed backup. Verify the local `.tar.gz` archive separately and keep an off-device copy. Unrecorded original Terminal sessions cannot be reconstructed from CSV results.

**Current research decision:** Freeze this checkpoint and preserve negative results. Do not present PRAS as better than corrected CatBoost: in four-seed worker-B slowdowns, its mean run-level P95 was 120.79 ms versus 98.63 ms for CatBoost; the idle RQ2 pilot abstained 60/60 times. The next scientific decision should be made with the supervisor: independently study the error-allowance mechanism and then, only if justified, predefine a calibrated reliability rule and an improved local-load fallback, evaluating each change separately on held-out experiments. No new improvement or grade outcome is claimed here.

**Outstanding before a final paper:** independent preference-correctness testing under concurrent background load; pre-specified model/calibration/validation/test separation; measured sustained capacity and proposal load settings; enough independent trials for uncertainty bounds; accurate comparative overhead analysis; and an explicit answer to whether stale telemetry has material value beyond immediately available local counts.

**Evidence status:** Numeric results are derived from the student's provided Terminal outputs and saved-result inventories. Local experiment CSV bytes and the compressed backup have not been independently audited in this report. Subsequent research changes should use a new dated entry rather than silently revise or remove earlier negative findings.
