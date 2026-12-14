"""Diagnostic: does worker telemetry add predictive value beyond scheduler-local data?

Uses an RR dataset with chronological train/validation/test partitions.
Does NOT replace the live scheduling model or establish causal impact on routing.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

BASE=['worker_idx_feature','capacity_weight','units','local_outstanding']
TELEMETRY=['reported_outstanding','report_age_ms_feature']
TARGET='worker_latency_ms'


def main(args):
    source=pd.concat([pd.read_csv(p) for p in args.data],ignore_index=True)
    if not (source.policy=='rr').all():
        raise SystemExit('Collect all data using RR only; evaluated policies cannot train this diagnostic.')
    source=source[(pd.to_numeric(source.success,errors='coerce')==1)].dropna(subset=BASE+TELEMETRY+[TARGET]).copy()
    if len(source)<300:
        raise SystemExit('Need at least 300 valid RR observations for the exploratory ablation.')
    source[BASE+TELEMETRY+[TARGET]]=source[BASE+TELEMETRY+[TARGET]].astype(float)
    n=len(source);cut1=int(.60*n);cut2=int(.80*n)
    tr,va,te=source.iloc[:cut1],source.iloc[cut1:cut2],source.iloc[cut2:]
    out=Path(args.output_dir)
    out.mkdir(parents=True,exist_ok=True)
    results={}
    for name,cols in [('local_only',BASE),('local_plus_telemetry',BASE+TELEMETRY)]:
        model=CatBoostRegressor(iterations=250,depth=5,learning_rate=.08,
                                random_seed=42,loss_function='RMSE',
                                thread_count=2,verbose=False)
        model.fit(tr[cols],tr[TARGET],eval_set=(va[cols],va[TARGET]),early_stopping_rounds=30)
        pred=model.predict(te[cols])
        y=te[TARGET].to_numpy()
        errors=np.abs(y-pred)
        rec={'features':cols,'train_n':len(tr),'validation_n':len(va),'test_n':len(te),
             'test_mae_ms':round(float(errors.mean()),4),
             'test_rmse_ms':round(float(np.sqrt(np.mean((y-pred)**2))),4),
             'best_iteration':int(model.best_iteration_),
             'per_worker_test_mae_ms':{}}
        workers=te.worker_idx_feature.to_numpy()
        for worker in sorted(set(workers)):
            rec['per_worker_test_mae_ms'][str(int(worker))]=round(float(errors[workers==worker].mean()),4)
        results[name]=rec
        model.save_model(str(out/f'{name}.cbm'))
    (out/'ablation_results.json').write_text(json.dumps(results,indent=2))
    print(json.dumps(results,indent=2))
    print('This measures OFFLINE predictive value, not whether stale telemetry CAUSES scheduling degradation.')
    print('Models saved under',out,'; live models/catboost.cbm is unchanged.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',nargs='+')
    p.add_argument('--output-dir',default='results/ablation')
    main(p.parse_args())
