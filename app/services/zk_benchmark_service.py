"""Measured Noir + Barretenberg proof benchmark (Level A)."""
import asyncio,json,subprocess,time
from pathlib import Path
import numpy as np,pandas as pd
from app.services.zk_service import _execute,get_bb_bin
from app.models.ml_model import DEFAULT_CSV
ROOT=Path(__file__).resolve().parents[2]
def get_circuit_opcode_info():
 p=subprocess.run([str(Path.home()/'.nargo/bin/nargo'),'info','--json'],cwd=ROOT/'circuit',capture_output=True,text=True,check=True); j=json.loads(p.stdout); pr=j['programs'][0]
 return {'package_name':pr['package_name'],'acir_opcodes':pr['functions'][0].get('opcodes'),'brillig_opcodes':sum(x.get('opcodes',0) for x in pr.get('unconstrained_functions',[])),'status':'measured'}
async def run_cryptographic_benchmark(iterations=10,force_refresh=True):
 data=pd.read_csv(DEFAULT_CSV).dropna(subset=['cgpa']).head(iterations); vals=[]; classes=[]
 for _,r in data.iterrows():
  start=time.perf_counter(); cls,ok,m,detail=await _execute(r.to_dict()); total=(time.perf_counter()-start)*1000; vals.append((ok,m,total)); classes.append(cls)
 info=get_circuit_opcode_info(); end=np.array([x[2] for x in vals]); witness=np.array([x[1].get('witness_time_ms',0) for x in vals]); prove=np.array([x[1].get('prove_time_ms',0) for x in vals]); verify=np.array([x[1].get('verify_time_ms',0) for x in vals]); mlast=vals[-1][1] if vals else {}; oks=[x[0] for x in vals]
 stats=lambda a:{'mean':round(float(np.mean(a)),2) if len(a) else None,'median':round(float(np.median(a)),2) if len(a) else None,'p95':round(float(np.percentile(a,95)),2) if len(a) else None}
 summary={**info,'iterations':len(vals),'witness_time_ms':stats(witness),'prove_time_ms':stats(prove),'verify_time_ms':stats(verify),'mean_latency_ms':round(float(np.mean(end)),2) if len(end) else None,'p95_latency_ms':round(float(np.percentile(end,95)),2) if len(end) else None,'std_jitter_ms':round(float(np.std(end)),2) if len(end) else None,'theoretical_throughput_rps':round(1000/float(np.mean(end)),2) if len(end) and np.mean(end)>0 else None,'proof_size_bytes':mlast.get('proof_size_bytes'),'vk_size_bytes':mlast.get('vk_size_bytes'),'peak_prover_ram_mb':mlast.get('peak_prover_ram_mb'),'pass_rate_pct':round(sum(oks)/len(oks)*100,1) if oks else None,'verify_pass_rate_pct':round(sum(oks)/len(oks)*100,1) if oks else None,'python_noir_witness_parity':all(oks),'bb_metrics_status':'measured (Level A - Barretenberg)','bb_version':subprocess.run([get_bb_bin(),'--version'],capture_output=True,text=True).stdout.strip()}
 return {'summary':summary,'circuit_breakdown':[],'scaling_data':[{'features_count':26,'acir_opcodes':info['acir_opcodes'],'proving_latency_ms':summary['mean_latency_ms'],'is_current':True,'complexity_order':'Measured current circuit'}],'iteration_series':end.round(2).tolist(),'iteration_labels':[f'Run #{i+1}' for i in range(len(end))],'scaling_chart':{'labels':['26 features (measured)'],'opcodes':[info['acir_opcodes']],'latencies':[summary['mean_latency_ms']]},'snapshot_info':{'is_cached':False,'dataset_source':'MindBridge 2023 synthetic CSV'}}
