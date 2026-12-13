"""One CPU-intensive HTTP worker. A processing lock creates a simple FIFO queue."""
import asyncio
import hashlib
import os
import time
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="PRAS CPU Worker")
worker_name = os.getenv("WORKER_NAME", "worker")
ITERATIONS_PER_UNIT = int(os.getenv("ITERATIONS_PER_UNIT", "70000"))
processing_lock = asyncio.Lock()
queue_lock = asyncio.Lock()
outstanding = 0
completed = 0

class WorkRequest(BaseModel):
    request_id: str = "task"
    units: int = Field(default=2, ge=1, le=30)


def compute(units: int, request_id: str):
    # PBKDF2 provides reproducible real CPU work; no sleep-based fake latency.
    hashlib.pbkdf2_hmac(
        "sha256", f"{request_id}:{units}".encode(), b"pras-study",
        ITERATIONS_PER_UNIT * units,
    )

@app.get("/health")
async def health():
    return {"ok": True, "worker": worker_name}

@app.get("/stats")
async def stats():
    return {"worker": worker_name, "outstanding": outstanding,
            "completed": completed, "sampled_at_ms": time.time_ns() / 1_000_000}

@app.post("/work")
async def work(request: WorkRequest):
    global outstanding, completed
    arrived = time.perf_counter()
    async with queue_lock:
        outstanding += 1
    try:
        async with processing_lock:
            began = time.perf_counter()
            await asyncio.to_thread(compute, request.units, request.request_id)
            finished = time.perf_counter()
            completed += 1
            return {"worker": worker_name, "request_id": request.request_id,
                    "queue_wait_ms": round((began-arrived)*1000, 4),
                    "service_ms": round((finished-began)*1000, 4)}
    finally:
        async with queue_lock:
            outstanding -= 1
