# RQ2 pilot: matched direct-worker probes (14 December 2026)

## What this tests

For a PRAS decision made when all workers are idle, the tool records which worker CatBoost predicts will be fastest and whether PRAS abstains. It then *independently* sends the same request size directly to **each** worker, holding each worker’s CPU quota fixed within a context, repeated multiple times. Probe requests bypass the scheduler and do not affect PRAS error updates. The median observed worker HTTP latency for each candidate defines a provisional reference preference, using the signed proposal's **10% tolerance**.

The tool separates **clearly incorrect**, **clearly correct**, and **ambiguous** reference preferences. Detection rate = flagged incorrect / all clearly incorrect; false-alert rate = flagged correct / all clearly correct. Missing denominators are marked **N/A**, not zero. Report age varies naturally but is not reproduced exactly. Direct probes travel from the host to the workers, whereas the model target was measured from the scheduler container to its selected worker; comparisons of relative worker medians are an imperfect proxy, not identical timing paths.

**Limitation:** This is an **idle-state feasibility pilot**, not the signed proposal's complete RQ2 method. It does **not** replay the background-arrival schedule or nonzero queue state. It cannot establish preference correctness during congestion, cannot give live counterfactual latencies, and is not a reason to tune PRAS thresholds. CPU quota perturbation adds a contrasting static context; it is not equivalent to the unexpected mid-run slowdown previously tested.

## Running the probes

Follow [Getting started](../GETTING_STARTED.md) to load a model. Run from the repository root with the virtual environment active and no competing workload. The script temporarily changes Worker B’s CPU quota and requires Docker access. Each output directory must be new.

```bash
python -m pytest -q tests/test_rq2_idle_matched_probes.py
curl -sS http://localhost:8000/health
```

Confirm that the health response reports `"model_loaded": true`. A diagnostic smoke run creates 4 situations for each of two monitoring intervals:

```bash
python scripts/rq2_idle_matched_probes.py --monitoring-ms 20 100 --situations 4 --repeats 2 --seed 900 --output-dir results/example/rq2/smoke_s900
```

If it succeeds, run the 20 situations × 3 intervals × 3 direct repeats per worker pilot:

```bash
python scripts/rq2_idle_matched_probes.py --monitoring-ms 20 100 250 --situations 20 --repeats 3 --seed 901 --output-dir results/example/rq2/rq2_idle_pilot_s901
```

Print summary:

```bash
python -m json.tool results/example/rq2/rq2_idle_pilot_s901/summary.json
```

Ensure Worker B's CPU allocation is restored:

```bash
docker inspect --format '{{.HostConfig.NanoCpus}}' "$(docker compose ps -q worker_b)"
```

Expected normally **700000000** for Worker B (`0.70 CPUs`). If not:

```bash
docker compose up -d --force-recreate worker_b
```

Store both CSVs and `summary.json` as evidence. In a subsequent full RQ2 study, recreate seeded background schedules, compare predicted and observed *under matched non-idle states*, sample at least 20 situations per interval and repeat the comparison enough to report denominators and uncertainty.
