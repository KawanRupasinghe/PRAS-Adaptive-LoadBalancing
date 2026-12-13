"""Measure isolated worker throughput to suggest demo capacity weights."""
import argparse
import asyncio
import statistics
import time
import httpx

async def measure(url, repeats, units):
    async with httpx.AsyncClient(timeout=30.0) as client:
        await client.get(url+'/health')
        latencies=[]
        for i in range(repeats+2):
            start=time.perf_counter()
            r=await client.post(url+'/work',json={'units':units,'request_id':f'cal-{i}'})
            r.raise_for_status()
            latency=time.perf_counter()-start
            if i>=2:
                latencies.append(latency)
        return statistics.median(latencies), repeats/sum(latencies)

async def main(args):
    estimates=[]
    print('Run this ONLY while no other workload generator or experiment is active.')
    for i,url in enumerate(args.workers):
        median, throughput=await measure(url,args.repeats,args.units)
        estimates.append(throughput)
        print(f'Worker {i+1}: median {median*1000:.2f}ms; isolated sequential throughput {throughput:.2f} req/s')
    minimum=min(estimates)
    raw=[round(x/minimum,2) for x in estimates]
    print('\nSuggested capacity ratio (NOT yet a complete sustained-load calibration):', ':'.join(map(str,raw)))
    print('Change the CAPACITY_WEIGHTS environment variable in compose.yaml and restart scheduler.')
    print('For final experiments, also assess stable throughput under representative concurrent load.')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--workers',nargs=3,default=['http://localhost:8101','http://localhost:8102','http://localhost:8103'])
    p.add_argument('--repeats',type=int,default=15)
    p.add_argument('--units',type=int,default=3)
    asyncio.run(main(p.parse_args()))
