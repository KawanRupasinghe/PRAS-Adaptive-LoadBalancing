"""Generate HTTP arrivals, record observed outcomes and candidate features."""
import argparse
import asyncio
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import statistics
import time
import uuid

import httpx
import numpy as np

FIELDS = ["run_id", "request_id", "start_utc", "success", "error", "policy", "worker_idx", "worker_name", "units",
          "client_latency_ms", "worker_latency_ms", "decision_overhead_ms", "report_age_ms", "abstained", "prs_ms",
          "predicted_latency_ms", "top_two", "worker_idx_feature", "capacity_weight", "local_outstanding",
          "reported_outstanding", "report_age_ms_feature", "queue_wait_ms", "service_ms",
          "candidate_predictions_json", "candidate_error_allowances_json", "candidate_features_json",
          "predicted_preferred_worker", "preference_gap_ms", "model_inference_ms",
          "selection_only_ms", "selected_prediction_abs_error_ms"]

async def main(args):
    random.seed(args.seed)
    np.random.seed(args.seed)
    run_id = args.run_id or f"{args.policy}_{int(time.time())}"
    url = args.url.rstrip("/")
    async with httpx.AsyncClient(timeout=httpx.Timeout(90), limits=httpx.Limits(max_connections=250)) as client:
        if args.policy:
            r = await client.post(url+"/config", json={"policy":args.policy,"monitoring_ms":args.monitoring_ms}, timeout=10)
            r.raise_for_status()
        await asyncio.sleep(args.warmup_s)
        gate = asyncio.Semaphore(args.max_concurrent)
        async def send(i):
            units = random.Random(args.seed * 1000003 + i).choice(args.units)
            rid = f"{run_id}-{i:06d}"
            async with gate:
                t0 = time.perf_counter()
                stamp = datetime.now(timezone.utc).isoformat()
                try:
                    res = await client.post(url+"/route",json={"request_id":rid,"units":units})
                    res.raise_for_status()
                    body = res.json()
                    d = body.get("chosen_features") or {}
                    return dict(run_id=run_id,request_id=rid,start_utc=stamp,success=1,error="",
                                policy=body.get("policy"),worker_idx=body.get("worker_idx"),worker_name=body.get("worker_name"),
                                units=units,client_latency_ms=round((time.perf_counter()-t0)*1000,4),
                                worker_latency_ms=body.get("worker_latency_ms"),decision_overhead_ms=body.get("decision_overhead_ms"),
                                report_age_ms=body.get("report_age_ms"),abstained=int(bool(body.get("abstained"))),
                                prs_ms=body.get("prs_ms"),predicted_latency_ms=body.get("predicted_latency_ms"),
                                top_two=json.dumps(body.get("top_two")),worker_idx_feature=d.get("worker_idx"),
                                capacity_weight=d.get("capacity_weight"),local_outstanding=d.get("local_outstanding"),
                                reported_outstanding=d.get("reported_outstanding"),report_age_ms_feature=d.get("report_age_ms"),
                                queue_wait_ms=body.get("queue_wait_ms"),service_ms=body.get("service_ms"),
                                candidate_predictions_json=json.dumps(body.get("candidate_predictions_ms")),
                                candidate_error_allowances_json=json.dumps(body.get("candidate_error_allowances_ms")),
                                candidate_features_json=json.dumps(body.get("candidate_features_snapshot")),
                                predicted_preferred_worker=body.get("predicted_preferred_worker"),
                                preference_gap_ms=body.get("preference_gap_ms"),
                                model_inference_ms=body.get("model_inference_ms"),
                                selection_only_ms=body.get("selection_only_ms"),
                                selected_prediction_abs_error_ms=body.get("selected_prediction_abs_error_ms"))
                except (httpx.HTTPError,ValueError) as exc:
                    return dict(run_id=run_id,request_id=rid,start_utc=stamp,success=0,error=str(exc),
                                policy=args.policy,worker_idx="",worker_name="",units=units,
                                client_latency_ms=round((time.perf_counter()-t0)*1000,4))
        # Schedule arrivals by a seeded Poisson process or fixed-spacing process.
        tasks = []
        launch = time.perf_counter()
        next_at = 0.0
        rng = random.Random(args.seed)
        for i in range(args.requests):
            wait_s = max(0.0, launch + next_at - time.perf_counter())
            if wait_s:
                await asyncio.sleep(wait_s)
            tasks.append(asyncio.create_task(send(i)))
            next_at += rng.expovariate(args.rate) if args.poisson else 1.0/args.rate
        rows = await asyncio.gather(*tasks)
        await asyncio.sleep(0.2)
    output = Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("w",newline="",encoding="utf-8") as f:
        writer = csv.DictWriter(f,fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    completed = [float(row["client_latency_ms"]) for row in rows if row["success"]]
    print(f"Policy={args.policy} | successful={len(completed)}/{args.requests} | saved={output}")
    if completed:
        print(f"Mean={statistics.mean(completed):.2f}ms | P95={np.percentile(completed,95):.2f}ms")
    else:
        raise SystemExit("No successful requests. Check Docker Compose logs and scheduler /health.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url",default="http://127.0.0.1:8000")
    parser.add_argument("--policy",choices=["rr","wrr","lor","catboost","fixed_margin","pras"],default="rr")
    parser.add_argument("--requests",type=int,default=200)
    parser.add_argument("--rate",type=float,default=8.0,help="Offered requests per second; tune after throughput measurement")
    parser.add_argument("--monitoring-ms",type=int,default=100)
    parser.add_argument("--warmup-s",type=float,default=1.0)
    parser.add_argument("--max-concurrent",type=int,default=200)
    parser.add_argument("--units",type=int,nargs="+",default=[1,2,3,4])
    parser.add_argument("--poisson",action="store_true",help="Use seeded exponential inter-arrivals")
    parser.add_argument("--seed",type=int,default=1)
    parser.add_argument("--run-id",default="")
    parser.add_argument("--output",default="results/demo.csv")
    asyncio.run(main(parser.parse_args()))
