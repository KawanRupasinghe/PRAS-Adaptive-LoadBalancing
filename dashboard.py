"""PRAS experimental dashboard. Displays measured CSVs; no fabricated examples.

Run: streamlit run dashboard.py
"""
from __future__ import annotations

import json
from pathlib import Path
import re
from urllib.request import urlopen

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title='PRAS | Research Dashboard', page_icon='📊', layout='wide')
st.title('PRAS · Research Experiment Dashboard')
st.caption('J26-COM-032 | Experiment-level evidence, not a claim of algorithmic superiority')

RESULTS = Path('results')
EXCLUDE = {'run_summary.csv', 'experiment_manifest.csv', 'dashboard_summary.csv', 'ablation_results.csv'}
NUMERIC = ['client_latency_ms','worker_latency_ms','decision_overhead_ms','report_age_ms','abstained',
           'prs_ms','predicted_latency_ms','worker_idx','units','local_outstanding',
           'reported_outstanding','queue_wait_ms','service_ms','preference_gap_ms',
           'model_inference_ms','selection_only_ms','selected_prediction_abs_error_ms']


def infer_tags(filename):
    tags = {}
    for field, pattern in [('rate',r'(?:^|_)r(\d+(?:\.\d+)?)(?:_|\.)'),
                           ('monitoring_ms',r'(?:^|_)m(\d+)(?:_|\.)'),
                           ('seed',r'(?:^|_)s(\d+)(?:_|\.)')]:
        match = re.search(pattern, filename)
        tags[field] = float(match.group(1)) if match else np.nan
    return tags


def load_one(file_like, file_name):
    try:
        df = pd.read_csv(file_like)
    except Exception as exc:
        st.warning(f'Cannot read {file_name}: {exc}')
        return None
    mandatory = {'success','policy','client_latency_ms'}
    if not mandatory.issubset(set(df.columns)):
        st.warning(f'Skipping {file_name}: requires {sorted(mandatory)}')
        return None
    df = df.copy()
    df['success'] = pd.to_numeric(df['success'],errors='coerce').fillna(0).astype(int)
    for key in NUMERIC:
        if key in df:
            df[key] = pd.to_numeric(df[key],errors='coerce')
    df['source_file'] = file_name
    if 'run_id' not in df:
        df['run_id'] = file_name
    df['run_id'] = df['run_id'].fillna(file_name).astype(str)
    tags = infer_tags(file_name)
    for key, value in tags.items():
        df[key] = value
    return df


@st.cache_data(show_spinner=False)
def load_local(path_and_mtime):
    frames=[]
    for path, _ in path_and_mtime:
        d = pd.read_csv(path)
        if {'success','policy','client_latency_ms'}.issubset(d.columns):
            d['success'] = pd.to_numeric(d.success, errors='coerce').fillna(0).astype(int)
            for key in NUMERIC:
                if key in d:
                    d[key] = pd.to_numeric(d[key],errors='coerce')
            d['source_file'] = Path(path).name
            if 'run_id' not in d:
                d['run_id'] = Path(path).name
            d['run_id'] = d['run_id'].fillna(Path(path).name).astype(str)
            for key, value in infer_tags(Path(path).name).items():
                d[key] = value
            frames.append(d)
    return pd.concat(frames,ignore_index=True) if frames else pd.DataFrame()


st.sidebar.header('Data source')
mode = st.sidebar.radio('Load data from', ['Repository results/*.csv', 'Upload CSV files'], index=0)
if mode.startswith('Repository'):
    files=sorted(p for p in RESULTS.rglob('*.csv') if p.name not in EXCLUDE and '.bak.' not in p.name)
    df=load_local(tuple((str(p),p.stat().st_mtime_ns) for p in files))
    st.sidebar.caption(f'{len(files)} CSV files discovered in results/')
else:
    uploaded = st.sidebar.file_uploader('Select request-level experiment CSVs', type='csv', accept_multiple_files=True)
    frames = [load_one(f,f.name) for f in uploaded] if uploaded else []
    df = pd.concat([f for f in frames if f is not None],ignore_index=True) if any(f is not None for f in frames) else pd.DataFrame()

if df.empty:
    st.info('No experiment data loaded. Run scripts/loadgen.py or scripts/experiment_runner.py, then refresh; alternatively upload existing CSV files.')
    st.code('python scripts/loadgen.py --policy pras --requests 300 --rate 40 --seed 405 --poisson --output results/pras_demo.csv')
    st.stop()

manifest_path = RESULTS/'experiment_manifest.csv'
if manifest_path.exists() and mode.startswith('Repository'):
    try:
        manifest = pd.read_csv(manifest_path)
        if 'output_file' in manifest:
            manifest['source_file'] = manifest['output_file'].astype(str).map(lambda x:Path(x).name)
            # The request CSV's run_id and source_file form the most robust join.
            join_cols = [c for c in ['rate','monitoring_ms','seed','status','block_id','slowdown_worker','slowdown_cpus'] if c in manifest]
            reference = manifest.drop_duplicates('source_file',keep='last')[['source_file']+join_cols]
            df = df.drop(columns=[c for c in ['rate','monitoring_ms','seed'] if c in df])
            df = df.merge(reference,on='source_file',how='left')
            only_batch = st.sidebar.checkbox('Only batch experiment runs (recommended)', value=True)
            if only_batch:
                df = df[df.source_file.isin(reference.source_file)].copy()
    except Exception as exc:
        st.sidebar.warning(f'Manifest ignored: {exc}')

all_policies=sorted(df.policy.dropna().unique().tolist())
selected=st.sidebar.multiselect('Algorithms',all_policies,default=all_policies)
df=df[df.policy.isin(selected)].copy()
for key, label in [('monitoring_ms','Monitoring interval (ms)'),('rate','Offered rate (req/s)'),('seed','Random seed')]:
    if key in df and df[key].notna().any():
        values = sorted(df[key].dropna().unique().tolist())
        default_values = ([100] if key == 'monitoring_ms' and 100 in values
                          else [values[0]]) if key in ('monitoring_ms', 'rate') else values
        opts = st.sidebar.multiselect(label,values,default=default_values)
        if key in ('monitoring_ms','rate') and len(opts) != 1:
            st.sidebar.warning('Choose one monitoring interval and one request rate for fair comparisons.')
        df=df[df[key].isna()|df[key].isin(opts)]

if df.empty:
    st.warning('No requests match those filters.')
    st.stop()

success=df[(df.success==1)&df.client_latency_ms.notna()].copy()
if success.empty:
    st.error('All loaded requests failed. See raw CSV errors.')
    st.dataframe(df[['source_file','run_id','error']].head(30))
    st.stop()

keys=['source_file','run_id','policy']
runs=[]
for (filename,run_id,policy), g in df.groupby(keys,dropna=False,sort=False):
    ok=g[(g.success==1)&g.client_latency_ms.notna()]
    if ok.empty:
        continue
    row={
        'file':filename,'run_id':run_id,'policy':policy,'requests':len(g),'successes':len(ok),
        'failures':len(g)-len(ok),'p95_ms':float(np.percentile(ok.client_latency_ms,95)),
        'mean_ms':float(ok.client_latency_ms.mean()),
        'p99_ms':float(np.percentile(ok.client_latency_ms,99)),
        'abstention_pct':float(ok.abstained.mean()*100) if 'abstained' in ok else np.nan,
        'decision_ms':float(ok.decision_overhead_ms.mean()) if 'decision_overhead_ms' in ok else np.nan,
        'age_ms':float(ok.report_age_ms.mean()) if 'report_age_ms' in ok else np.nan,
    }
    for field in ['monitoring_ms','rate','seed','block_id']:
        if field in ok: row[field]=ok[field].iloc[0]
    runs.append(row)
runs=pd.DataFrame(runs)

c1,c2,c3,c4=st.columns(4)
c1.metric('Independent run files',len(runs))
c2.metric('Successful HTTP requests',f'{len(success):,}')
c3.metric('Failures',int((df.success!=1).sum()))
c4.metric('Algorithms compared',len(success.policy.unique()))
if runs.groupby('policy').size().min()<8:
    st.warning('Preliminary evidence only: some algorithms have fewer than 8 independent runs. Do not claim statistically validated superiority.')

st.header('1 · Policy comparison')
summary=(runs.groupby('policy').agg(runs=('run_id','count'),mean_run_p95=('p95_ms','mean'),
                                    std_run_p95=('p95_ms','std'),mean_run_latency=('mean_ms','mean'),
                                    abstention_pct=('abstention_pct','mean'),mean_decision_ms=('decision_ms','mean'))
           .reset_index().sort_values('mean_run_p95'))
fig=go.Figure()
fig.add_bar(x=summary.policy,y=summary.mean_run_p95,
            error_y={'type':'data','array':summary.std_run_p95.fillna(0).values,'visible':bool((summary.runs>1).any())},
            text=[f'{x:.1f}' for x in summary.mean_run_p95],textposition='outside',
            customdata=summary.runs,hovertemplate='%{x}: %{y:.2f} ms<br>Runs: %{customdata}<extra></extra>')
fig.update_layout(yaxis_title='Mean of per-run P95 (ms) — lower is better',xaxis_title='',height=350)
st.plotly_chart(fig,use_container_width=True)
st.caption('Bars summarize per-run P95; they do NOT pool requests across runs. Error bars are descriptive standard deviations when multiple runs exist.')
st.dataframe(summary.round(3),use_container_width=True,hide_index=True)

left,right=st.columns(2)
with left:
    st.header('2 · Worker allocation')
    if 'worker_name' in success:
        alloc=success.groupby(['policy','worker_name']).size().reset_index(name='requests')
        st.plotly_chart(px.bar(alloc,x='policy',y='requests',color='worker_name',barmode='group',height=350),use_container_width=True)
    else:
        st.info('Worker identity was not logged.')
with right:
    st.header('3 · PRAS abstention')
    if 'abstained' in success:
        a=success[success.policy.isin(['pras','fixed_margin'])]
        if not a.empty:
            agg=a.groupby('policy').abstained.agg(['mean','size']).reset_index()
            agg['percentage']=agg['mean']*100
            st.plotly_chart(px.bar(agg,x='policy',y='percentage',text=agg.percentage.round(1),height=350,
                                   labels={'percentage':'Abstention (%)'}),use_container_width=True)
        else: st.info('No PRAS or fixed-margin runs in current selection.')
    else: st.info('No abstention data in selected CSVs.')

st.header('4 · Reliability and prediction diagnostics')
left,right=st.columns(2)
with left:
    if 'prs_ms' in success and success.prs_ms.notna().any():
        prs=success[(success.policy=='pras')&success.prs_ms.notna()].copy()
        fig=px.histogram(prs,x='prs_ms',nbins=40,title='PRAS scores',height=340)
        fig.add_vline(x=0,line_dash='dash',annotation_text='Trust / abstain boundary')
        st.plotly_chart(fig,use_container_width=True)
    else: st.info('No PRS scores present.')
with right:
    if {'predicted_latency_ms','worker_latency_ms'}.issubset(success.columns):
        pred=success.dropna(subset=['predicted_latency_ms','worker_latency_ms']).copy()
        if not pred.empty:
            fig=px.scatter(pred,x='predicted_latency_ms',y='worker_latency_ms',color='policy',
                           opacity=.55,hover_data=['source_file'],height=340,
                           labels={'predicted_latency_ms':'Predicted worker latency (ms)','worker_latency_ms':'Observed worker latency (ms)'})
            max_axis=float(max(pred.predicted_latency_ms.max(),pred.worker_latency_ms.max()))
            fig.add_shape(type='line',x0=0,y0=0,x1=max_axis,y1=max_axis,line={'dash':'dash','color':'grey'})
            st.plotly_chart(fig,use_container_width=True)
        else: st.info('Prediction values not available.')
    else: st.info('Predicted and actual latency columns are required.')

left,right=st.columns(2)
with left:
    if {'report_age_ms','selected_prediction_abs_error_ms'}.issubset(success.columns):
        sample=success.dropna(subset=['report_age_ms','selected_prediction_abs_error_ms']).copy()
        if not sample.empty:
            st.plotly_chart(px.scatter(sample,x='report_age_ms',y='selected_prediction_abs_error_ms',
                                       color='policy',opacity=.45,height=340,
                                       labels={'report_age_ms':'Age of selected-worker report (ms)',
                                               'selected_prediction_abs_error_ms':'Absolute prediction error (ms)'}),use_container_width=True)
        else: st.info('Detailed error logging is available for new runs after applying the instrumentation patch.')
    else: st.info('Detailed error logging is available after applying the instrumentation patch.')
with right:
    if {'queue_wait_ms','policy'}.issubset(success.columns):
        wait=success.dropna(subset=['queue_wait_ms']).copy()
        if not wait.empty:
            st.plotly_chart(px.box(wait,x='policy',y='queue_wait_ms',points=False,height=340,
                                   labels={'queue_wait_ms':'Worker queue waiting (ms)'}),use_container_width=True)
        else: st.info('Queue-wait data missing.')
    else: st.info('Queue-wait data missing.')

st.header('5 · Individual runs and decision inspection')
st.dataframe(runs.sort_values(['policy','file']).round(3),use_container_width=True,hide_index=True)
if {'candidate_predictions_json','candidate_error_allowances_json','preference_gap_ms'}.issubset(success.columns):
    decision_rows=success[(success.policy=='pras')&success.candidate_predictions_json.notna()]
    if not decision_rows.empty:
        file_choice=st.selectbox('Inspect PRAS run',decision_rows.source_file.unique())
        requests=decision_rows[decision_rows.source_file==file_choice]
        index=st.number_input('Request index (within selected run)',0,len(requests)-1,0)
        rec=requests.iloc[index]
        fields=['request_id','worker_name','predicted_preferred_worker','preference_gap_ms','prs_ms',
                'abstained','predicted_latency_ms','worker_latency_ms','selected_prediction_abs_error_ms',
                'model_inference_ms','selection_only_ms','candidate_predictions_json',
                'candidate_error_allowances_json','candidate_features_json']
        detail={}
        for key in fields:
            if key not in requests.columns:
                continue
            value=rec[key]
            if pd.isna(value):
                value=None
            elif isinstance(value,np.generic):
                value=value.item()
            if key.endswith('_json') and isinstance(value,str):
                try: value=json.loads(value)
                except ValueError: pass
            detail[key]=value
        st.json(detail)
else:
    st.caption('Decision snapshots become available after applying scripts/apply_instrumentation.py and recording new runs.')

st.header('6 · Optional live scheduler status')
show_live=st.checkbox('Query local scheduler /health and /state (on demand)')
if show_live:
    url=st.text_input('Scheduler URL',value='http://localhost:8000')
    if st.button('Refresh status'):
        try:
            with urlopen(url.rstrip('/')+'/health',timeout=2) as response:
                health=json.load(response)
            with urlopen(url.rstrip('/')+'/state',timeout=2) as response:
                state=json.load(response)
            st.json({'health':health,'state':state})
        except Exception as exc:
            st.error(f'Scheduler is not reachable: {exc}')

st.download_button('Download run-level summary',data=runs.to_csv(index=False),
                   file_name='dashboard_summary.csv',mime='text/csv')
st.caption('Interpretation: each CSV is a run. A low P95 under one workload does not establish general superiority or causal effects of staleness.')
