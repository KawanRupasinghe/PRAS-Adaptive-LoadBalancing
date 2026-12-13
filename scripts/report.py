"""Summarize independent experiment runs. Never treat requests as independent trial replicates."""
import argparse
from pathlib import Path
import pandas as pd
import numpy as np


def main(paths):
    all_records=[]
    per_run=[]
    for p in paths:
        file=Path(p)
        df=pd.read_csv(file)
        success=df[df.success==1].copy()
        if success.empty:
            print(f"WARN: {file.name} has no successful requests")
            continue
        per_run.append({"file":file.name,"policy":success.policy.iloc[0],"n":len(success),
                        "p95_client_ms":round(float(np.percentile(success.client_latency_ms,95)),2),
                        "mean_client_ms":round(float(np.mean(success.client_latency_ms)),2),
                        "abstention_pct":round(float(success.abstained.mean())*100,2),
                        "mean_overhead_ms":round(float(success.decision_overhead_ms.mean()),4),
                        "mean_report_age_ms":round(float(success.report_age_ms.mean()),2),
                        "failures":int(len(df)-len(success))})
        all_records.append(success)
    if not per_run:
        raise SystemExit("No successful rows")
    runs=pd.DataFrame(per_run)
    print("\nPER INDEPENDENT RUN (each CSV is one replicate)")
    print(runs.to_string(index=False))
    if len(runs)>1:
        print("\nSUMMARY BY POLICY — descriptive only if fewer than eight independent seeds")
        print(runs.groupby("policy").agg(runs=("file","size"),mean_run_p95_ms=("p95_client_ms","mean"),
                                          sd_run_p95_ms=("p95_client_ms","std"),
                                          mean_overhead_ms=("mean_overhead_ms","mean")).round(2).to_string())
    out=Path("results/run_summary.csv")
    out.parent.mkdir(exist_ok=True)
    runs.to_csv(out,index=False)
    print(f"\nSaved: {out}")

if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("files",nargs="+")
    args=parser.parse_args()
    main(args.files)
