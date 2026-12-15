"""Randomized, blocked multi-policy experiments for the existing PRAS load generator.

Do not mix training/calibration data with these evaluation runs.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import random
import subprocess
import sys
import time

FIELDS = ['block_id','execution_order','started_utc','finished_utc','status',
          'policy','monitoring_ms','rate','seed','requests','poisson','output_file',
          'model_sha256','duration_seconds','error_excerpt']


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def model_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else 'missing'


def planned(args):
    for monitor in args.monitoring_ms:
        for rate in args.rates:
            for seed in args.seeds:
                block=f'm{monitor}_r{rate:g}_s{seed}'
                policies=list(args.policies)
                random.Random(9103+monitor*31+seed*101+int(rate*100)).shuffle(policies)
                for idx,policy in enumerate(policies,1):
                    yield block,idx,monitor,rate,seed,policy


def append_manifest(path, record):
    path.parent.mkdir(parents=True,exist_ok=True)
    exists=path.exists()
    with path.open('a',encoding='utf-8',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=FIELDS)
        if not exists:
            wr.writeheader()
        wr.writerow(record)


def main(args):
    if args.requests<25 or any(r<=0 for r in args.rates):
        raise SystemExit('Use at least 25 requests per run and strictly positive rates.')
    if args.cooldown_s<0:
        raise SystemExit('Cooldown must be >= 0.')
    if not Path('scripts/loadgen.py').exists():
        raise SystemExit('Run from the repository root: scripts/loadgen.py is missing.')
    out=Path(args.outdir)
    out.mkdir(parents=True,exist_ok=True)
    jobs=list(planned(args))
    print(f'Planned runs: {len(jobs)}. Policy order is randomized independently within each block.')
    print('Identical seed + request distribution per block, but laptop timing/thermals can still confound outcomes.')
    manifest=Path('results/experiment_manifest.csv')
    for number,(block,index,monitor,rate,seed,policy) in enumerate(jobs,1):
        run_id=f'{block}_{policy}'
        filename=out/f'{run_id}.csv'
        cmd=[sys.executable,'scripts/loadgen.py',
             '--policy',policy,'--monitoring-ms',str(monitor),
             '--requests',str(args.requests),'--rate',str(rate),
             '--seed',str(seed),'--run-id',run_id,'--warmup-s',str(args.warmup_s),
             '--output',str(filename)]
        if args.poisson: cmd.append('--poisson')
        print(f'[{number}/{len(jobs)}] {block} : {policy} -> {filename}',flush=True)
        if args.dry_run:
            print('  ',' '.join(cmd))
            continue
        if filename.exists() and not args.overwrite:
            print(f'Existing file: {filename}. Use --overwrite deliberately or choose a new seed.')
            raise SystemExit(2)
        start=stamp()
        t0=time.perf_counter()
        finished=subprocess.run(cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        print(finished.stdout[-1500:])
        rec={'block_id':block,'execution_order':index,'started_utc':start,
             'finished_utc':stamp(),'status':'ok' if finished.returncode==0 else f'failed:{finished.returncode}',
             'policy':policy,'monitoring_ms':monitor,'rate':rate,'seed':seed,
             'requests':args.requests,'poisson':bool(args.poisson),
             'output_file':str(filename),'model_sha256':model_hash(Path(args.model_path)),
             'duration_seconds':round(time.perf_counter()-t0,3),
             'error_excerpt':finished.stdout[-500:] if finished.returncode else ''}
        append_manifest(manifest,rec)
        if finished.returncode and not args.continue_on_error:
            raise SystemExit(f'Run failed; stopping to protect experimental validity. See {manifest}.')
        if number<len(jobs):time.sleep(args.cooldown_s)
    if not args.dry_run:
        print('Finished experiment batch. Run: streamlit run dashboard.py')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--policies',nargs='+',choices=['rr','wrr','lor','catboost','fixed_margin','pras'],
                   default=['wrr','lor','catboost','fixed_margin','pras'])
    p.add_argument('--monitoring-ms',nargs='+',type=int,default=[100])
    p.add_argument('--rates',nargs='+',type=float,default=[40])
    p.add_argument('--seeds',nargs='+',type=int,default=[501,502])
    p.add_argument('--requests',type=int,default=300)
    p.add_argument('--warmup-s',type=float,default=1.0)
    p.add_argument('--cooldown-s',type=float,default=2.0)
    arrivals=p.add_mutually_exclusive_group()
    arrivals.add_argument('--poisson',action='store_true',default=True)
    arrivals.add_argument('--fixed-spacing',dest='poisson',action='store_false')
    p.add_argument('--outdir',default='results/policy_comparison')
    p.add_argument('--model-path',default='models/catboost.cbm')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--overwrite',action='store_true')
    p.add_argument('--continue-on-error',action='store_true')
    main(p.parse_args())
