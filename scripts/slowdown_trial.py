"""Change one worker's real Docker CPU quota during a measured load test.

Runs only on a machine with Docker Compose, and restores the original quota
in a finally block. Uses real CPU throttling, not synthetic metric falsification.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


def run(*command):
    return subprocess.check_output(command,text=True,stderr=subprocess.STDOUT).strip()


def main(args):
    if args.rate <= 0 or args.requests <= 0:
        raise SystemExit('--rate and --requests must be positive.')
    if args.cpu_limit <= 0 or args.cpu_limit > 4:
        raise SystemExit('--cpu-limit must be greater than 0 and at most 4 CPUs')
    if args.onset_s < 0 or args.duration_s <= 0:
        raise SystemExit('Slowdown onset >= 0 and duration > 0 are required')
    if args.onset_s + args.duration_s >= args.requests/args.rate:
        print('WARNING: slowdown may last longer than the request-arrival window. Extend the run if needed.')
    if not Path('scripts/loadgen.py').exists():
        raise SystemExit('Run from repository root.')
    cid=run('docker','compose','ps','-q',args.worker)
    if not cid:
        raise SystemExit(f'Worker {args.worker} is not running. docker compose up -d --build')
    nano=int(run('docker','inspect','--format','{{.HostConfig.NanoCpus}}',cid))
    quota=int(run('docker','inspect','--format','{{.HostConfig.CpuQuota}}',cid))
    period=int(run('docker','inspect','--format','{{.HostConfig.CpuPeriod}}',cid))
    if nano>0:
        original_cpus=nano/1e9
    elif quota>0 and period>0:
        original_cpus=quota/period
    else:
        original_cpus=0.0  # unlimited, restore with --cpus 0
    out=Path(args.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    if out.exists() and not args.overwrite:
        raise SystemExit(f'{out} exists. Pick a new filename or pass --overwrite.')
    cmd=[sys.executable,'scripts/loadgen.py','--policy',args.policy,
         '--requests',str(args.requests),'--rate',str(args.rate),
         '--seed',str(args.seed),'--monitoring-ms',str(args.monitoring_ms),
         '--warmup-s',str(args.warmup_s),
         '--run-id',f'slow_{args.worker}_{args.policy}_s{args.seed}',
         '--output',str(out),'--poisson']
    event_file=out.with_suffix('.events.json')
    events={'trial':'controlled_cpu_slowdown','worker':args.worker,'container_id':cid,
            'original_cpus':original_cpus,'slowdown_cpus':args.cpu_limit,
            'onset_s':args.onset_s,'duration_s':args.duration_s,
            'policy':args.policy,'rate':args.rate,'seed':args.seed,
            'monitoring_ms':args.monitoring_ms,'requests':args.requests,
            'start_utc':now_utc(),'commands':cmd,'events':[]}
    started=None
    print('Initial CPU quota:',original_cpus,'-> temporary quota:',args.cpu_limit)
    try:
        started=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        time.sleep(args.warmup_s+args.onset_s)
        if started.poll() is not None:
            raise RuntimeError('Load generator exited before slowdown began.')
        run('docker','update','--cpus',str(args.cpu_limit),cid)
        events['events'].append({'type':'slowdown_on','utc':now_utc(),'cpus':args.cpu_limit})
        print('Throttled worker:',args.worker)
        time.sleep(args.duration_s)
    finally:
        try:
            run('docker','update','--cpus',str(original_cpus),cid)
            events['events'].append({'type':'slowdown_off','utc':now_utc(),'cpus':original_cpus})
            print('Restored original CPU quota:',original_cpus)
        except Exception as exc:
            print('CRITICAL: Automatic CPU restoration failed:',exc,file=sys.stderr)
            print('Restore manually using: docker compose up -d --force-recreate '+args.worker,file=sys.stderr)
            events['restoration_error']=str(exc)
        events['finish_utc']=now_utc()
        event_file.write_text(json.dumps(events,indent=2),encoding='utf-8')
    if started is None:
        raise SystemExit('Load generator did not start.')
    try:
        output,_=started.communicate(timeout=max(30,args.requests/args.rate*5))
        print(output[-2000:])
    except subprocess.TimeoutExpired:
        started.kill()
        raise SystemExit('Load generator timed out. Inspect worker metrics and CSV.')
    if started.returncode:
        raise SystemExit(f'Load generator failed: {started.returncode}')
    print('Saved measured requests:',out)
    print('Saved actual slowdown event timestamps:',event_file)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--policy',choices=['rr','wrr','lor','catboost','fixed_margin','pras'],default='pras')
    p.add_argument('--worker',choices=['worker_a','worker_b','worker_c'],default='worker_b')
    p.add_argument('--cpu-limit',type=float,default=.20)
    p.add_argument('--onset-s',type=float,default=2.0)
    p.add_argument('--duration-s',type=float,default=5.0)
    p.add_argument('--warmup-s',type=float,default=1.0)
    p.add_argument('--monitoring-ms',type=int,default=100)
    p.add_argument('--requests',type=int,default=600)
    p.add_argument('--rate',type=float,default=40)
    p.add_argument('--seed',type=int,default=701)
    p.add_argument('--output',default='results/slowdown/pras_worker_b_s701.csv')
    p.add_argument('--overwrite',action='store_true')
    main(p.parse_args())
