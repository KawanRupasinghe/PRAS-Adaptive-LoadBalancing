"""Train one CatBoost model on real, previously completed RR requests only."""
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

FEATURES = ["worker_idx_feature","capacity_weight","units","local_outstanding","reported_outstanding","report_age_ms_feature"]

def main(args):
    frames = [pd.read_csv(p) for p in args.data]
    df = pd.concat(frames,ignore_index=True)
    if "policy" in df and not (df["policy"] == "rr").all():
        raise ValueError("Training in this demo must use only RR-generated data; avoid mixing outcomes from evaluated policies.")
    df = df[(df.success==1)].dropna(subset=FEATURES+["worker_latency_ms"]).copy()
    if len(df) < 100:
        raise ValueError("Collect at least 100 successful RR request records")
    df[FEATURES] = df[FEATURES].astype(float)
    # Chronological holdout: no records from this holdout are used to fit CatBoost.
    split = int(len(df)*0.75)
    training, validation = df.iloc[:split],df.iloc[split:]
    model = CatBoostRegressor(iterations=args.iterations,depth=5,learning_rate=0.08,
                              loss_function="RMSE",verbose=False,thread_count=2,random_seed=args.seed)
    model.fit(training[FEATURES],training["worker_latency_ms"],
              eval_set=(validation[FEATURES],validation["worker_latency_ms"]),early_stopping_rounds=30)
    predicted = np.asarray(model.predict(validation[FEATURES]),dtype=float)
    labels = validation["worker_latency_ms"].to_numpy(dtype=float)
    abs_error = np.abs(labels-predicted)
    allowances=[]
    pooled=float(np.quantile(abs_error,.8))
    for worker in range(3):
        arr = abs_error[validation.worker_idx_feature.to_numpy()==worker]
        allowances.append(round(float(np.quantile(arr,.8)) if len(arr)>=5 else pooled,3))
    out = Path(args.out)
    out.mkdir(parents=True,exist_ok=True)
    model.save_model(str(out/"catboost.cbm"))
    calibration = {"error_allowances_ms":allowances,
                   "fixed_margin_ms":float(args.demo_fixed_margin_ms),
                   "fixed_margin_is_preliminary":True,
                   "note":"Illustrative fixed margin; select from a separate validation RUN before final research evaluation.",
                   "feature_names_in_order":["worker_idx","capacity_weight","units","local_outstanding","reported_outstanding","report_age_ms"],
                   "training_rows":len(training),"holdout_rows":len(validation),"holdout_mae_ms":round(float(abs_error.mean()),3)}
    (out/"calibration.json").write_text(json.dumps(calibration,indent=2))
    print(f"Saved CatBoost: {out/'catboost.cbm'}")
    print(f"RR training={len(training)}, chronological holdout={len(validation)}, MAE={abs_error.mean():.2f}ms")
    print(f"Absolute-error 80th percentiles (ms): {allowances}")
    print("NOTE: This is a demonstration model, not an independently verified benchmark replication.")

if __name__ == "__main__":
    p=argparse.ArgumentParser()
    p.add_argument("data",nargs="+",help="One or more RR run CSVs")
    p.add_argument("--out",default="models")
    p.add_argument("--iterations",type=int,default=160)
    p.add_argument("--seed",type=int,default=42)
    p.add_argument("--demo-fixed-margin-ms",type=float,default=12.0)
    main(p.parse_args())
