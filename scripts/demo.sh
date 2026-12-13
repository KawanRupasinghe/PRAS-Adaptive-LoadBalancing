#!/usr/bin/env bash
set -euo pipefail
mkdir -p results models
# On Mac: use Docker Desktop with the compose.yaml stack. Run this script after docker compose up -d --build.
python scripts/loadgen.py --policy rr --requests 500 --rate 10 --seed 101 --output results/rr_training.csv
python scripts/train.py results/rr_training.csv
curl -sS -X POST http://localhost:8000/reload-model
printf '\n'
for policy in wrr lor catboost fixed_margin pras; do
  python scripts/loadgen.py --policy "$policy" --requests 160 --rate 10 --seed 202 --output "results/${policy}_demo.csv"
done
python scripts/report.py results/{wrr,lor,catboost,fixed_margin,pras}_demo.csv
