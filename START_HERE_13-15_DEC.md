# Your three-day implementation sprint — 13, 14 and 15 December 2026

## The simplest explanation

A program receives HTTP requests and chooses one of **three servers** to process each one. The servers are deliberately different in capacity. Every request gets a response time. We will compare conventional selection rules with your PRAS rule.

**Do not start by training CatBoost.** First make one request reach one worker, then three workers, then the load balancer. The mathematics comes after you have seen requests move.

## 13 December — GET THE SYSTEM RUNNING (priority: mandatory)

| Order | What you do | What you should be able to prove |
|---|---|---|
| 1 | Install Docker Desktop (Apple Silicon), Python 3.11/3.12; create virtual environment | `docker compose version` and `python --version` work |
| 2 | `docker compose up -d --build` | Three worker containers + scheduler running |
| 3 | Open `http://localhost:8000/docs` in browser | You see the scheduler's API |
| 4 | `curl http://localhost:8000/state` | Scheduler displays three workers and local counts |
| 5 | Send one request (`curl ...`) | Response identifies chosen worker and latency |
| 6 | Run RR, WRR and LOR test batches using README commands | At least three CSV files with successful requests |
| 7 | Run `python scripts/report.py results/*.csv` | P95, average latency, errors displayed |

**Do not leave Day 1 until you can explain:** an HTTP request, a worker, a load balancer, and why reported state can become stale.

## 14 December — GET CATBOOST AND PRAS WORKING (priority: high)

| Order | What you do | What you should be able to prove |
|---|---|---|
| 1 | Capture RR training data and check the CSV columns | A real dataset created by your workers |
| 2 | Run `python scripts/train.py results/rr_training.csv` | Model and error-calibration JSON appear in `models/` |
| 3 | Reload scheduler model with `/reload-model` | `model_loaded: true` |
| 4 | Run corrected CatBoost policy | It predicts latency for all three servers |
| 5 | Run PRAS | CSV contains `prs_ms` and `abstained` |
| 6 | Test one clearly positive and one negative PRS example with unit tests | You understand both scheduling decisions |

**Important:** A pilot model trained on a short RR run can be badly calibrated and PRAS may abstain nearly always. Record this as a preliminary observation; don't claim a scheduling improvement.

## 15 December — COMPARISON AND EVIDENCE (priority: high)

| Order | What you do | What you should be able to prove |
|---|---|---|
| 1 | Compare five scheduling policies at a low offered request rate | Five measured CSV trials |
| 2 | Try 20 ms versus 250 ms telemetry intervals | Recorded report ages differ |
| 3 | Repeat a small selection with 2–3 different seeds | Show you understand repeatability |
| 4 | Calculate P95, mean latency and overhead for each run | First preliminary result table |
| 5 | Prepare 1 architecture image, 1 demonstration screenshot and 1 results table for Prof. Nuwan | Evidence of real implementation, not only literature |
| 6 | Draft truthful progress summary for 16 December | Clearly separate finished work, pilot observations and planned work |

**Optional if ahead of schedule:** run `python scripts/calibrate_capacity.py` with no other load running, then replace the placeholder `3:2:1` capacity weights. This makes the WRR baseline more meaningful. Higher priority than producing many plots.

## Your 19 December presentation should show

1. A running three-worker system and live routing request.
2. Code for WRR/LOR and the scheduler's immediate in-flight counters.
3. CatBoost model file and a sample prediction.
4. PRAS decision: positive score = predicted best; nonpositive score = weighted WRR among top two.
5. **Preliminary** CSV measurements, plus remaining research work.

## Honest progress claim

If all three days succeed, you can claim **working experimental infrastructure, baseline policies, preliminary CatBoost integration and an initial PRAS implementation**. You **cannot** claim the full six-condition × eight-seed evaluation, validated RQ2 error detection or conclusive evidence of improved latency.

## First terminal commands

```bash
cd ~/Downloads/PRAS_Three_Day_Prototype
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-local.txt
docker compose up -d --build
curl http://localhost:8000/health
```

If the first `curl` fails after Docker is built, check `docker compose ps` and `docker compose logs --tail=60 scheduler`. The scheduler can need time to install/import CatBoost on first build.
