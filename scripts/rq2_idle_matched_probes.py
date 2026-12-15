"""RQ2 feasibility pilot: independently replay *idle-state* PRAS preferences.

IMPORTANT scientific scope: a constrained diagnostic, NOT the proposal's full RQ2
matched-background-replay design. Every reference decision is taken with all
workers idle, and repeated direct HTTP probes keep the same request size and
Docker CPU quota. Report age and thermal conditions are not perfectly replayed.
The reference request is actually routed through PRAS, but the independent
replays bypass the scheduler so they never enter its error history.

Results distinguish clearly wrong / clearly correct / ambiguous preference
labels using the proposal's predeclared 10% tolerance; zero denominators are
reported as null, not as zero detection/false-alert rates.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import time
from typing import Any

import httpx

DEFAULT_WORKERS = (
    "http://127.0.0.1:8101",
    "http://127.0.0.1:8102",
    "http://127.0.0.1:8103",
)


def label_preference(medians: list[float], preferred_idx: int, tolerance: float = 0.10) -> str:
    """Apply the predeclared relative separation criterion to *measured medians*."""
    if not (len(medians) == 3 and 0 <= preferred_idx < 3):
        raise ValueError("Three medians and a valid preferred index are required")
    if any(not math.isfinite(x) or x <= 0 for x in medians):
        raise ValueError("Measured median latencies must be positive and finite")
    preferred = medians[preferred_idx]
    others = [value for i, value in enumerate(medians) if i != preferred_idx]
    if all(preferred <= (1 - tolerance) * other for other in others):
        return "clearly_correct"
    if any(other <= (1 - tolerance) * preferred for other in others):
        return "clearly_incorrect"
    return "ambiguous"


def summarize_reference_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups = sorted({(row["monitoring_ms"], row["context"]) for row in rows})
    summary = []
    for monitoring_ms, context in groups:
        subset = [r for r in rows if r["monitoring_ms"] == monitoring_ms and r["context"] == context]
        wrong = [r for r in subset if r["label"] == "clearly_incorrect"]
        correct = [r for r in subset if r["label"] == "clearly_correct"]
        ambiguous = [r for r in subset if r["label"] == "ambiguous"]
        wrong_flagged = sum(int(r["abstained"]) for r in wrong)
        correct_flagged = sum(int(r["abstained"]) for r in correct)
        summary.append({
            "monitoring_ms": monitoring_ms,
            "context": context,
            "situations": len(subset),
            "clearly_incorrect": len(wrong),
            "clearly_correct": len(correct),
            "ambiguous": len(ambiguous),
            "incorrect_flagged": wrong_flagged,
            "correct_flagged": correct_flagged,
            "detection_rate": wrong_flagged / len(wrong) if wrong else None,
            "false_alert_rate": correct_flagged / len(correct) if correct else None,
            "abstention_rate": sum(int(r["abstained"]) for r in subset) / len(subset),
        })
    return summary


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def docker(*args: str) -> str:
    try:
        return subprocess.check_output(["docker", *args], text=True, stderr=subprocess.STDOUT).strip()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Docker command failed: docker {' '.join(args)}: {exc}") from exc


def cpu_quota(cid: str) -> float:
    nano = int(docker("inspect", "--format", "{{.HostConfig.NanoCpus}}", cid))
    if nano > 0:
        return nano / 1e9
    quota = int(docker("inspect", "--format", "{{.HostConfig.CpuQuota}}", cid))
    period = int(docker("inspect", "--format", "{{.HostConfig.CpuPeriod}}", cid))
    return quota / period if quota > 0 and period > 0 else 0.0


def ensure_idle(client: httpx.Client, scheduler_url: str, worker_urls: list[str],
                timeout_seconds: float = 20) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_status = None
    while time.monotonic() < deadline:
        try:
            scheduler = client.get(f"{scheduler_url}/state").json()
            workers = [client.get(f"{w}/stats").json() for w in worker_urls]
            last_status = (scheduler.get("local"), scheduler.get("reported"),
                           [w.get("outstanding") for w in workers])
            if (all(int(n) == 0 for n in scheduler["local"]) and
                all(int(n) == 0 for n in scheduler["reported"]) and
                all(int(w["outstanding"]) == 0 for w in workers)):
                return
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            last_status = repr(exc)
        time.sleep(0.05)
    raise RuntimeError(f"Workers/scheduler not idle within {timeout_seconds}s: {last_status}")


def check_reference(body: dict[str, Any]) -> tuple[int, list[float], bool, list[Any]]:
    preds = body.get("candidate_predictions_ms")
    features = body.get("candidate_features_snapshot")
    pref = body.get("predicted_preferred_worker")
    if body.get("policy") != "pras" or not isinstance(preds, list) or len(preds) != 3:
        raise RuntimeError("Scheduler is missing request diagnostic fields; rebuild scheduler")
    if not isinstance(features, list) or len(features) != 3 or pref is None:
        raise RuntimeError("Missing candidate features or predicted preference; rebuild scheduler")
    if any(int(f.get("local_outstanding", -1)) != 0 or
           int(f.get("reported_outstanding", -1)) != 0 for f in features):
        raise RuntimeError("Reference was not idle. Do not label a non-matched situation.")
    return int(pref), [float(x) for x in preds], bool(body["abstained"]), features


def write_csv(path: Path, rows: list[dict[str, Any]], names: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=names, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run(args: argparse.Namespace) -> None:
    if args.situations < 2 or args.situations % 2:
        raise SystemExit("--situations must be an even number >= 2 (half normal, half slow)")
    if args.repeats < 2:
        raise SystemExit("--repeats must be at least 2 for a matched median estimate")
    if not (0.05 <= args.slow_cpus <= 1.0):
        raise SystemExit("--slow-cpus must be in [0.05,1.0]")
    if args.slow_cpus >= 0.7:
        raise SystemExit("Worker B normally uses 0.7 CPUs; the slow quota must be below 0.7")
    if args.monitoring_ms and any(not (10 <= m <= 5000) for m in args.monitoring_ms):
        raise SystemExit("Monitoring intervals must be between 10 and 5000 ms")

    outdir = Path(args.output_dir)
    if outdir.exists():
        raise SystemExit(f"Output directory already exists: {outdir}. Choose another --output-dir.")
    outdir.mkdir(parents=True)
    worker_urls = [u.rstrip("/") for u in args.workers]
    scheduler_url = args.scheduler.rstrip("/")
    rng = random.Random(args.seed)
    reference: list[dict[str, Any]] = []
    direct: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    runtime_error: Exception | None = None
    recovered = False
    cid = ""
    original_cpus: float | None = None
    current_cpus: float | None = None

    metadata = {
        "study": "RQ2 constrained idle-state matched replay feasibility pilot",
        "not_final_rq2": True,
        "scope": "No background arrivals; workers idle at reference and each direct probe. "
                 "The 10% tolerance uses matched direct-probe median worker HTTP times. "
                 "This is not exact live-request counterfactual and does not validate congestion cases.",
        "seed": args.seed, "situations_per_interval": args.situations,
        "repeats_per_candidate": args.repeats,
        "monitoring_intervals_ms": args.monitoring_ms,
        "worker_urls": worker_urls, "target_worker": "worker_b", "slow_cpus": args.slow_cpus,
        "started_utc": now_iso(), "status": "running",
    }
    try:
        cid = docker("compose", "ps", "-q", "worker_b")
        if not cid:
            raise RuntimeError("worker_b not running; start Docker Compose first")
        original_cpus = cpu_quota(cid)
        if original_cpus <= 0:
            raise RuntimeError("Cannot determine original Worker B CPU quota safely")
        if original_cpus <= args.slow_cpus:
            raise RuntimeError(
                f"Worker B starts at {original_cpus} CPUs, not above the proposed slow quota "
                f"{args.slow_cpus}. Restore its normal Docker Compose CPU limit first.")
        current_cpus = original_cpus
        metadata["worker_b_original_cpus"] = original_cpus
        metadata["worker_b_container_id"] = cid
        try:
            metadata["git_revision"] = subprocess.check_output(
                ["git", "rev-parse", "HEAD"], text=True, stderr=subprocess.DEVNULL).strip()
        except (FileNotFoundError, subprocess.CalledProcessError):
            metadata["git_revision"] = None
        with httpx.Client(timeout=httpx.Timeout(40.0)) as client:
            health = client.get(f"{scheduler_url}/health").json()
            if not health.get("model_loaded"):
                raise RuntimeError("Scheduler has no loaded CatBoost model")
            for url in worker_urls:
                client.get(url + "/health").raise_for_status()
            for monitoring_ms in args.monitoring_ms:
                resp = client.post(f"{scheduler_url}/config", json={
                    "policy": "pras", "monitoring_ms": monitoring_ms,
                    "reset_decision_state": True})
                resp.raise_for_status()
                # Alternate normal/slow block order by seeded random choice.
                contexts = ["normal", "slow"]
                rng.shuffle(contexts)
                for context in contexts:
                    next_cpus = args.slow_cpus if context == "slow" else original_cpus
                    if abs(next_cpus - current_cpus) > 1e-6:
                        docker("update", "--cpus", str(next_cpus), cid)
                        current_cpus = next_cpus
                    events.append({"timestamp": now_iso(), "monitoring_ms": monitoring_ms,
                                   "context": context, "worker_b_cpus": current_cpus})
                    # A quiet interval allows worker and periodic reports to settle.
                    time.sleep(max(0.25, monitoring_ms / 1000 * 2))
                    for local_idx in range(args.situations // 2):
                        situation_id = f"m{monitoring_ms}_{context}_s{local_idx:03d}"
                        units = rng.choice(args.units)
                        ensure_idle(client, scheduler_url, worker_urls)
                        rr = client.post(f"{scheduler_url}/route", json={
                            "units": units, "request_id": "rq2-reference-" + situation_id})
                        rr.raise_for_status()
                        body = rr.json()
                        preferred, predictions, flag, features = check_reference(body)
                        timings_by_worker = {i: [] for i in range(3)}
                        # Randomized probe order mitigates systematic thermal/time drift.
                        probe_order = [(i, r) for i in range(3) for r in range(args.repeats)]
                        rng.shuffle(probe_order)
                        for w_idx, repetition in probe_order:
                            ensure_idle(client, scheduler_url, worker_urls)
                            start = time.perf_counter()
                            probe = client.post(worker_urls[w_idx] + "/work", json={
                                "units": units,
                                "request_id": f"rq2-direct-{situation_id}-w{w_idx}-r{repetition}"})
                            probe.raise_for_status()
                            measured_ms = round((time.perf_counter() - start) * 1000, 4)
                            timings_by_worker[w_idx].append(measured_ms)
                            direct.append({
                                "situation_id": situation_id,
                                "monitoring_ms": monitoring_ms, "context": context,
                                "units": units, "worker_idx": w_idx,
                                "repetition": repetition, "measured_worker_ms": measured_ms,
                                "timestamp_utc": now_iso(),
                            })
                        medians = [float(statistics.median(timings_by_worker[i])) for i in range(3)]
                        label = label_preference(medians, preferred)
                        reference.append({
                            "situation_id": situation_id,
                            "monitoring_ms": monitoring_ms, "context": context,
                            "units": units, "predicted_preferred": preferred,
                            "predictions_json": json.dumps(predictions),
                            "reference_abstained": int(flag),
                            "abstained": int(flag),
                            "prs_ms": body.get("prs_ms"),
                            "gap_ms": body.get("preference_gap_ms"),
                            "reference_candidate_features_json": json.dumps(features),
                            "median_worker_0_ms": round(medians[0], 4),
                            "median_worker_1_ms": round(medians[1], 4),
                            "median_worker_2_ms": round(medians[2], 4),
                            "label": label,
                            "probe_timestamp_utc": now_iso(),
                        })
                        print(f"[{len(reference)}] {situation_id} units={units} "
                              f"preference={preferred}, abstained={flag}, label={label}", flush=True)
    except BaseException as exc:
        runtime_error = exc
        metadata["error"] = repr(exc)
        print(f"ERROR: {exc}", flush=True)
    finally:
        if cid and original_cpus is not None:
            try:
                if current_cpus is None or abs(current_cpus - original_cpus) > 1e-6:
                    docker("update", "--cpus", str(original_cpus), cid)
                restored = cpu_quota(cid)
                recovered = abs(restored - original_cpus) <= 1e-6
                metadata["worker_b_restored_cpus"] = restored
            except Exception as exc:
                metadata["restoration_error"] = repr(exc)
                print("CRITICAL: Worker B quota restoration requires manual check.", flush=True)
        metadata["cpu_restoration_confirmed"] = recovered
        metadata["completed_situations"] = len(reference)
        metadata["completed_direct_probes"] = len(direct)
        metadata["ended_utc"] = now_iso()
        metadata["status"] = "failed" if runtime_error else "complete"
        write_csv(outdir / "reference_decisions.csv", reference, [
            "situation_id", "monitoring_ms", "context", "units",
            "predicted_preferred", "predictions_json", "reference_abstained",
            "abstained", "prs_ms", "gap_ms", "reference_candidate_features_json",
            "median_worker_0_ms", "median_worker_1_ms", "median_worker_2_ms",
            "label", "probe_timestamp_utc",
        ])
        write_csv(outdir / "direct_probe_measurements.csv", direct, [
            "situation_id", "monitoring_ms", "context", "units", "worker_idx",
            "repetition", "measured_worker_ms", "timestamp_utc",
        ])
        metadata["summary"] = summarize_reference_rows(reference)
        metadata["events"] = events
        (outdir / "summary.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        print(f"Evidence saved: {outdir}/summary.json and two CSVs", flush=True)
        for row in metadata["summary"]:
            det = "N/A" if row["detection_rate"] is None else f"{100*row['detection_rate']:.1f}%"
            far = "N/A" if row["false_alert_rate"] is None else f"{100*row['false_alert_rate']:.1f}%"
            print(f"m={row['monitoring_ms']} context={row['context']} "
                  f"incorrect={row['clearly_incorrect']} correct={row['clearly_correct']} "
                  f"ambiguous={row['ambiguous']} detection={det} false-alert={far}")
        if not recovered:
            print("VERIFY CPU restoration: docker inspect --format '{{.HostConfig.NanoCpus}}' "
                  '"$(docker compose ps -q worker_b)"', flush=True)
    if runtime_error:
        raise SystemExit(f"RQ2 pilot stopped: {runtime_error}")
    if not recovered:
        raise SystemExit("CPU quota restoration could not be confirmed; manually restore Worker B")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--scheduler", default="http://127.0.0.1:8000")
    p.add_argument("--workers", nargs=3, default=list(DEFAULT_WORKERS))
    p.add_argument("--monitoring-ms", nargs="+", type=int, default=[20, 100, 250])
    p.add_argument("--situations", type=int, default=20,
                   help="Even number PER monitoring interval, half normal and half slowed")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--units", nargs="+", type=int, default=[1, 2, 3, 4])
    p.add_argument("--slow-cpus", type=float, default=0.20)
    p.add_argument("--seed", type=int, default=901)
    p.add_argument("--output-dir", default="results/rq2/rq2_idle_pilot_s901")
    return p.parse_args()


if __name__ == "__main__":
    run(parse_args())
