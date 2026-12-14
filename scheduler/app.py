"""Central load balancer with immediately tracked in-flight requests and stale telemetry."""
import asyncio
from collections import deque
import json
import os
from pathlib import Path
import time
import uuid

import httpx
import numpy as np
from catboost import CatBoostRegressor
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

if __package__:
    from .algorithm import SmoothWRR, choose, error_allowance
else:  # Docker runs app.py as a top-level module.
    from algorithm import SmoothWRR, choose, error_allowance

app = FastAPI(title="PRAS Research Scheduler", version="prototype-0.1")
URLS = os.getenv("WORKERS", "http://127.0.0.1:8101,http://127.0.0.1:8102,http://127.0.0.1:8103").split(",")
WEIGHTS = [float(x) for x in os.getenv("CAPACITY_WEIGHTS", "3,2,1").split(",")]
assert len(URLS) == len(WEIGHTS) == 3, "This proposal's testbed requires exactly three workers"
MODEL_DIR = Path(os.getenv("MODEL_DIR", "models"))
PREDICTIVE_POLICIES = {"catboost", "fixed_margin", "pras"}
FEATURES = ["worker_idx", "capacity_weight", "units", "local_outstanding", "reported_outstanding", "report_age_ms"]

class RouteRequest(BaseModel):
    units: int = Field(default=2, ge=1, le=30)
    request_id: str | None = None

class ConfigRequest(BaseModel):
    policy: str = "rr"
    monitoring_ms: int = Field(default=100, ge=10, le=5000)
    reset_decision_state: bool = True

class Scheduler:
    def __init__(self):
        self.policy = "rr"
        self.monitoring_ms = 100
        self.local = [0,0,0]
        self.reported = [0,0,0]
        self.last_report_mono = [None,None,None]
        self.sampled_at_epoch = [None,None,None]
        self.last_report_receive_epoch = [None,None,None]
        self.errors = [deque(maxlen=50) for _ in range(3)]
        self.calibration = [20.0,20.0,20.0]
        self.fixed_margin = 12.0
        self.wrr = SmoothWRR()
        self.rr_index = 0
        self.lor_index = 0
        self.lock = asyncio.Lock()
        self.model = None
        self.client = None
        self.telemetry_task = None
        self.requests_completed = 0
        self.load_model()

    def load_model(self):
        model_file = MODEL_DIR / "catboost.cbm"
        config_file = MODEL_DIR / "calibration.json"
        if model_file.exists():
            model = CatBoostRegressor()
            model.load_model(str(model_file))
            self.model = model
        else:
            self.model = None
        if config_file.exists():
            c = json.loads(config_file.read_text())
            self.calibration = [float(x) for x in c.get("error_allowances_ms",self.calibration)]
            self.fixed_margin = float(c.get("fixed_margin_ms",self.fixed_margin))

    def features(self, units):
        now = time.monotonic()
        now_epoch = time.time()
        # Containers within one Docker VM normally share its wall clock. The
        # worker timestamp includes report transit time; falling back to time
        # since receipt when no valid source timestamp is available.
        def age_ms(i):
            sampled = self.sampled_at_epoch[i]
            if sampled is not None and 0 <= now_epoch - sampled < 3600:
                return round((now_epoch - sampled)*1000,3)
            if self.last_report_mono[i] is not None:
                return round((now - self.last_report_mono[i])*1000,3)
            return 2000.0
        return [dict(worker_idx=i, capacity_weight=WEIGHTS[i], units=units,
                     local_outstanding=self.local[i], reported_outstanding=self.reported[i],
                     report_age_ms=age_ms(i))
                for i in range(3)]

    async def poll(self):
        async def fetch(i, url):
            try:
                response = await self.client.get(url + "/stats", timeout=2)
                response.raise_for_status()
                payload = response.json()
                self.reported[i] = int(payload["outstanding"])
                self.last_report_mono[i] = time.monotonic()
                self.last_report_receive_epoch[i] = time.time()
                self.sampled_at_epoch[i] = float(payload.get("sampled_at_ms",0))/1000
            except (httpx.HTTPError, ValueError, KeyError):
                pass  # Retain previous report; age keeps growing while unreachable.
        while True:
            await asyncio.gather(*(fetch(i,u) for i,u in enumerate(URLS)))
            await asyncio.sleep(self.monitoring_ms / 1000)

state = Scheduler()

@app.on_event("startup")
async def startup():
    state.client = httpx.AsyncClient(timeout=httpx.Timeout(40.0), limits=httpx.Limits(max_connections=250))
    state.telemetry_task = asyncio.create_task(state.poll())

@app.on_event("shutdown")
async def shutdown():
    if state.telemetry_task:
        state.telemetry_task.cancel()
    if state.client:
        await state.client.aclose()

@app.get("/health")
async def health():
    return {"ok": True, "policy": state.policy, "model_loaded": state.model is not None,
            "workers": len(URLS), "monitoring_ms":state.monitoring_ms}

@app.get("/state")
async def get_state():
    return {"policy":state.policy,"weights":WEIGHTS,"reported":state.reported,
            "local":state.local,"model_loaded":state.model is not None,
            "rolling_error_samples":[len(x) for x in state.errors],
            "calibration_ms": state.calibration}

@app.post("/config")
async def configure(cfg: ConfigRequest):
    if cfg.policy not in {"rr","wrr","lor","catboost","fixed_margin","pras"}:
        raise HTTPException(400, "Unknown policy")
    if cfg.policy in PREDICTIVE_POLICIES and state.model is None:
        raise HTTPException(400, "Train CatBoost first and POST /reload-model")
    async with state.lock:
        if any(state.local):
            raise HTTPException(409, "Wait until outstanding requests finish before changing the policy")
        state.policy = cfg.policy
        state.monitoring_ms = cfg.monitoring_ms
        if cfg.reset_decision_state:
            state.wrr = SmoothWRR()
            state.rr_index = 0
            state.lor_index = 0
            state.errors = [deque(maxlen=50) for _ in range(3)]
    return {"policy":state.policy,"monitoring_ms":state.monitoring_ms,
            "reset_decision_state":cfg.reset_decision_state}

@app.post("/reload-model")
async def reload_model():
    async with state.lock:
        state.load_model()
    return {"model_loaded":state.model is not None,"calibration_ms":state.calibration}

@app.post("/route")
async def route(request: RouteRequest):
    rid = request.request_id or str(uuid.uuid4())
    async with state.lock:
        decision_started = time.perf_counter()
        candidate_features = state.features(request.units)
        model_inference_started = time.perf_counter()
        model_preds = ([float(x) for x in state.model.predict([[r[f] for f in FEATURES] for r in candidate_features])]
                       if state.policy in PREDICTIVE_POLICIES and state.model is not None else None)
        model_inference_ms = ((time.perf_counter() - model_inference_started) * 1000
                              if model_preds is not None else 0.0)
        allowances = None
        if state.policy == "pras":
            allowances = [error_allowance(history,cal) for history,cal in zip(state.errors,state.calibration)]
        cursor = state.lor_index if state.policy == "lor" else state.rr_index
        try:
            selection_started = time.perf_counter()
            choice = choose(state.policy, model_preds, state.local, WEIGHTS, state.wrr,
                            cursor, allowances, state.fixed_margin)
            selection_only_ms = (time.perf_counter() - selection_started) * 1000
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        selected = choice.worker
        if state.policy == "lor":
            state.lor_index = (selected + 1) % len(WEIGHTS)
        state.rr_index += 1
        state.local[selected] += 1  # IMPORTANT: count immediately, before request is sent.
        decision_overhead_ms = (time.perf_counter() - decision_started)*1000
        outgoing_features = candidate_features[selected]
        selected_prediction = model_preds[selected] if model_preds is not None else None
        chosen_age = outgoing_features["report_age_ms"]
        selected_policy = state.policy
        # Snapshot *before* the request runs: these values explain the actual decision.
        candidate_predictions_ms = ([round(v, 4) for v in model_preds]
                                    if model_preds is not None else None)
        candidate_error_allowances_ms = ([round(v, 4) for v in allowances]
                                         if allowances is not None else None)
        candidate_features_snapshot = [dict(features) for features in candidate_features]
        preference_gap_ms = ((model_preds[choice.top_two[1]] - model_preds[choice.top_two[0]])
                             if choice.top_two is not None and model_preds is not None else None)
        predicted_preferred_worker = choice.top_two[0] if choice.top_two is not None else None
    started = time.perf_counter()
    completed_ok = False
    try:
        worker_res = await state.client.post(URLS[selected] + "/work", json={"request_id":rid,"units":request.units})
        worker_res.raise_for_status()
        worker_data = worker_res.json()
        completed_ok = True
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Worker {selected} failed: {exc}") from exc
    finally:
        observed = (time.perf_counter() - started)*1000
        async with state.lock:
            state.local[selected] -= 1
            state.requests_completed += 1
            if completed_ok and selected_prediction is not None:
                state.errors[selected].append(abs(observed - selected_prediction))
    return {"request_id":rid,"policy":selected_policy,"worker_idx":selected,
            "worker_name":worker_data["worker"],"units":request.units,
            "worker_latency_ms":round(observed,3),"decision_overhead_ms":round(decision_overhead_ms,4),
            "report_age_ms":round(chosen_age,3),"abstained":choice.abstained,
            "prs_ms":round(choice.prs_ms,3) if choice.prs_ms is not None else None,
            "top_two":list(choice.top_two) if choice.top_two else None,
            "predicted_latency_ms":round(selected_prediction,3) if selected_prediction is not None else None,
            "chosen_features":outgoing_features,
            "queue_wait_ms":worker_data.get("queue_wait_ms"), "service_ms":worker_data.get("service_ms"),
            "candidate_predictions_ms":candidate_predictions_ms,
            "candidate_error_allowances_ms":candidate_error_allowances_ms,
            "candidate_features_snapshot":candidate_features_snapshot,
            "predicted_preferred_worker":predicted_preferred_worker,
            "preference_gap_ms":round(preference_gap_ms,4) if preference_gap_ms is not None else None,
            "model_inference_ms":round(model_inference_ms,4),
            "selection_only_ms":round(selection_only_ms,4),
            "selected_prediction_abs_error_ms":(round(abs(observed - selected_prediction),4)
                                                if selected_prediction is not None else None)}
