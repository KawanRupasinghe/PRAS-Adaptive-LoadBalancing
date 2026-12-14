"""Check that PRAS CSV decision snapshots agree with the implemented PRS rule.

Checks internal consistency, NOT whether choices were optimal or counterfactual
rankings were correct. Run after a post-patch PRAS load generator experiment.
"""
import argparse
import json
from pathlib import Path
import math

import pandas as pd


def main(path):
    df=pd.read_csv(path)
    required=['success','policy','worker_idx','candidate_predictions_json',
              'candidate_error_allowances_json','preference_gap_ms','prs_ms','abstained',
              'predicted_preferred_worker','selected_prediction_abs_error_ms',
              'worker_latency_ms','predicted_latency_ms']
    missing=[c for c in required if c not in df]
    if missing:
        raise SystemExit(f'Missing new instrumentation columns: {missing}. Apply the patch and record NEW CSVs.')
    df=df[(pd.to_numeric(df.success,errors='coerce')==1)&(df.policy=='pras')]
    if df.empty:
        raise SystemExit('No successful PRAS decisions in this file.')
    issues=[]
    for index,row in df.iterrows():
        try:
            preds=json.loads(row.candidate_predictions_json)
            errs=json.loads(row.candidate_error_allowances_json)
            if not isinstance(preds,list) or len(preds)!=3 or not isinstance(errs,list) or len(errs)!=3:
                raise ValueError('Need three predictions and three allowances')
            ordered=sorted(range(3),key=lambda i:(float(preds[i]),i))
            a,b=ordered[:2]
            gap=float(preds[b])-float(preds[a])
            prs=gap-float(errs[a])-float(errs[b])
            abstained=bool(int(row.abstained))
            chosen=int(row.worker_idx)
            if int(row.predicted_preferred_worker)!=a: issues.append((index,'predicted-best mismatch'))
            if abs(float(row.preference_gap_ms)-gap)>.03: issues.append((index,'preference gap mismatch'))
            if abs(float(row.prs_ms)-prs)>.03: issues.append((index,'PRS arithmetic mismatch'))
            if abstained!=(prs<=0):
                # Within 0.03 ms of zero, roundoff could account for changed sign.
                if abs(prs)>.03: issues.append((index,'abstention decision mismatch'))
            if chosen not in (a,b): issues.append((index,'chosen worker not among top two'))
            if not abstained and chosen!=a: issues.append((index,'trusted choice not top-ranked'))
            observed_error=abs(float(row.worker_latency_ms)-float(row.predicted_latency_ms))
            if abs(float(row.selected_prediction_abs_error_ms)-observed_error)>.03:
                issues.append((index,'selected-worker error mismatch'))
        except (ValueError,TypeError,KeyError,IndexError,json.JSONDecodeError) as exc:
            issues.append((index,f'unreadable decision: {exc}'))
    print(f'Checked {len(df)} successful PRAS decisions; detected {len(issues)} inconsistencies.')
    for issue in issues[:20]:print('  row:',issue)
    if issues:
        raise SystemExit(1)
    print('Internal PRS arithmetic and recorded decision flags are consistent.')
    print('CAUTION: this does not establish preference correctness or improve-vs-baseline performance.')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv_path',type=Path)
    main(p.parse_args().csv_path)
