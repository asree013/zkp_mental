"""Nargo witness plus Barretenberg proof and verification pipeline."""
import asyncio,json,os,re,shutil,time
from pathlib import Path
import pandas as pd
from app.models.schemas import StudentFeatures,ZKMLResult,RuleBasedZKResult,ZKComparisonResult
from app.models.ml_model import load_model_weights,encode_student_features,DEFAULT_CSV
ROOT=Path(__file__).resolve().parents[2]; CIRCUIT=ROOT/'circuit'; TARGET=CIRCUIT/'target'; BB_DIR=TARGET/'bb'
_RUN_LOCK=asyncio.Lock()
def get_nargo_bin(): return shutil.which('nargo') or str(Path.home()/'.nargo/bin/nargo')
def get_bb_bin(): return shutil.which('bb') or str(Path.home()/'.bb/bb')
async def _run(*args,cwd=CIRCUIT):
    start=time.perf_counter(); p=await asyncio.create_subprocess_exec(*map(str,args),cwd=str(cwd),stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE); out,err=await p.communicate(); return p.returncode,(time.perf_counter()-start)*1000,out.decode(errors='replace'),err.decode(errors='replace')
async def _execute(row,rule=False):
    async with _RUN_LOCK:
        model=load_model_weights(); x=encode_student_features(row,model); weights=model['quantized_weights']
        if rule:
            weights=[0]*26; weights[2]=model['scaling_factor']; weights[3]=model['scaling_factor']; bias=0; threshold=10*model['scaling_factor']
        else: bias=model['quantized_bias']; threshold=model['quantized_threshold']
        expected=int(sum(a*b for a,b in zip(x,weights))+bias>=threshold)
        (CIRCUIT/'Prover.toml').write_text('features = '+json.dumps(x)+'\nweights = '+json.dumps(weights)+f'\nbias = {bias}\nthreshold = {threshold}\nexpected_risk_class = {expected}\n')
        rc,wt,_,err=await _run(get_nargo_bin(),'execute','witness')
        if rc: return expected,False,{'witness_time_ms':round(wt,2)},err
        bytecode=TARGET/'circuit.json'; witness=TARGET/'witness.gz'; vk_dir=BB_DIR/'vk'; vk=vk_dir/'vk'; proof_dir=BB_DIR/'proof'; proof=proof_dir/'proof'; pub=proof_dir/'public_inputs'
        BB_DIR.mkdir(parents=True,exist_ok=True)
        if not vk.exists() or vk.stat().st_mtime < bytecode.stat().st_mtime:
            vk_dir.mkdir(parents=True,exist_ok=True); rc,_,out,err=await _run(get_bb_bin(),'write_vk','-b',bytecode,'-o',vk_dir)
            if rc:return expected,False,{'witness_time_ms':round(wt,2)},err or out
        if proof_dir.exists(): shutil.rmtree(proof_dir)
        proof_dir.mkdir(parents=True)
        timer=['/usr/bin/time','-l',get_bb_bin(),'prove','-b',bytecode,'-w',witness,'-k',vk,'-o',proof_dir]
        rc,pt,out,err=await _run(*timer)
        if rc:return expected,False,{'witness_time_ms':round(wt,2),'prove_time_ms':round(pt,2)},err or out
        rss_match=re.search(r'(\d+)\s+maximum resident set size',err+'\n'+out); ram=round(int(rss_match.group(1))/1024/1024,3) if rss_match else None
        rc,vt,out,err=await _run(get_bb_bin(),'verify','-p',proof,'-i',pub,'-k',vk)
        metrics={'witness_time_ms':round(wt,2),'prove_time_ms':round(pt,2),'verify_time_ms':round(vt,2),'proof_size_bytes':proof.stat().st_size,'vk_size_bytes':vk.stat().st_size,'peak_prover_ram_mb':ram}
        combined=out+'\n'+err
        return expected,rc==0 and 'Proof verified successfully' in combined,metrics,combined
async def execute_zkml_inference(features,student_index=None):
    row=features.model_dump() if hasattr(features,'model_dump') else dict(features); cls,ok,m,detail=await _execute(row)
    return ZKMLResult(student_index=student_index,verification_status='Pass' if ok else 'Not Pass',risk_class=cls,risk_label='Academic Risk (CGPA < 3.0)' if cls else 'Normal (CGPA >= 3.0)',proving_time_ms=round(sum(m.get(k,0) for k in ('witness_time_ms','prove_time_ms','verify_time_ms')),2),message='nargo witness, bb prove, and bb verify succeeded' if ok else detail,**m)
async def execute_rule_based_zk(features):
    row=features.model_dump() if hasattr(features,'model_dump') else dict(features); cls,ok,m,detail=await _execute(row,True)
    return RuleBasedZKResult(verification_status='Pass' if ok else 'Not Pass',risk_class=cls,risk_label='Rule positive' if cls else 'Rule negative',proving_time_ms=round(sum(m.get(k,0) for k in ('witness_time_ms','prove_time_ms','verify_time_ms')),2),message='nargo witness, bb prove, and bb verify succeeded' if ok else detail,**{k:v for k,v in m.items() if k!='proof_size_bytes' and k!='vk_size_bytes'})
async def execute_zk_comparison(features):
    a=await execute_rule_based_zk(features); b=await execute_zkml_inference(features)
    return ZKComparisonResult(plain_zk=a,zk_ml=b,scientific_discussion={'is_decision_match':a.risk_class==b.risk_class,'note':'Both sides include real bb proof generation and verification'})
async def get_student_sample_zk(count=1):
    df=pd.read_csv(DEFAULT_CSV).dropna(subset=['cgpa']); out=[]
    for i,(_,row) in enumerate(df.head(count).iterrows()):
        cls,ok,m,detail=await _execute(row.to_dict()); out.append(ZKMLResult(student_index=i+1,verification_status='Pass' if ok else 'Not Pass',risk_class=cls,risk_label='Academic Risk' if cls else 'Normal',proving_time_ms=round(sum(m.get(k,0) for k in ('witness_time_ms','prove_time_ms','verify_time_ms')),2),message='nargo witness, bb prove, and bb verify succeeded' if ok else detail,**m))
    return out
