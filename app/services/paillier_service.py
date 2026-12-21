"""Paillier HE baseline: client encrypts, server evaluates ciphertexts, client decrypts."""
import base64,json,os,resource,statistics,subprocess,sys,time
from pathlib import Path
from phe import paillier
import numpy as np,pandas as pd
from sklearn.model_selection import train_test_split
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from app.models.ml_model import DEFAULT_CSV,feature_matrix,preprocess_dataset,load_model_weights,encode_student_features
def serialized_cipher_size(values):
    payload=[{"c":str(v.ciphertext()),"e":v.exponent} for v in values]
    return len(json.dumps(payload,separators=(",",":" )).encode())
def server_homomorphic_dot_product(pk,encrypted_features,quantized_weights,quantized_bias):
    """Server API intentionally has no raw feature or private-key parameter."""
    acc=pk.encrypt(int(quantized_bias))
    for c,w in zip(encrypted_features,quantized_weights): acc += c*int(w)
    return acc
def paillier_inference(row,pk,sk,model):
    x=encode_student_features(row,model)
    t=time.perf_counter(); enc=[pk.encrypt(int(v)) for v in x]; et=(time.perf_counter()-t)*1000
    req=serialized_cipher_size(enc)
    t=time.perf_counter(); enc_score=server_homomorphic_dot_product(pk,enc,model['quantized_weights'],model['quantized_bias']); evalt=(time.perf_counter()-t)*1000
    resp=serialized_cipher_size([enc_score])
    t=time.perf_counter(); score=int(sk.decrypt(enc_score)); dt=(time.perf_counter()-t)*1000
    return {"score":score,"risk_class":int(score>=model['quantized_threshold']),"encrypt_time_ms":et,"eval_time_ms":evalt,"decrypt_time_ms":dt,"request_ciphertext_bytes":req,"response_ciphertext_bytes":resp}
def _worker_ram():
    pk,sk=paillier.generate_paillier_keypair(n_length=2048); model=load_model_weights(); row=preprocess_dataset().iloc[0]
    for _ in range(10): paillier_inference(row,pk,sk,model)
    print(json.dumps({"peak_ram_mb":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/(1024*1024)}))
def run_paillier_benchmark(iterations=10,eval_full_testset=True):
    t=time.perf_counter(); pk,sk=paillier.generate_paillier_keypair(n_length=2048); keygen=(time.perf_counter()-t)*1000
    model=load_model_weights(); df=preprocess_dataset(); idx_tr,idx_te=train_test_split(np.arange(len(df)),test_size=.2,random_state=42,stratify=df.y)
    chosen=idx_te if eval_full_testset else idx_te[:iterations]
    scores=[]; metrics=[]; labels=[]
    for i in chosen:
        row=df.iloc[int(i)]; result=paillier_inference(row,pk,sk,model); expected=int(sum(a*b for a,b in zip(encode_student_features(row,model),model['quantized_weights']))+model['quantized_bias'])
        scores.append(result['score']); labels.append(int(row.y)); metrics.append(result)
        if result['score']!=expected: raise AssertionError(f"Paillier score parity failed at index {i}")
    def stat(k):
        a=[m[k] for m in metrics]; return {"mean":round(statistics.mean(a),3),"median":round(statistics.median(a),3),"p95":round(float(np.percentile(a,95)),3)}
    ram_cmd=[sys.executable,str(Path(__file__).resolve()),'--ram-worker']; p=subprocess.run(['/usr/bin/time','-l',*ram_cmd],capture_output=True,text=True,cwd=ROOT,timeout=60)
    # worker prints exact process peak RSS; /usr/bin/time wrapper is retained as independent OS measurement
    m=__import__('re').search(r'(\d+)\s+maximum resident set size',p.stderr)
    try: ram=int(m.group(1))/(1024*1024) if m else float(json.loads(p.stdout.strip().splitlines()[-1])['peak_ram_mb'])
    except Exception: ram=None
    pred=[int(s>=model['quantized_threshold']) for s in scores]
    return {"protocol":"Paillier HE (2048-bit)","keygen_time_ms":round(keygen,3),"iterations":len(metrics),"eval_full_testset":eval_full_testset,"test_rows":len(chosen),"accuracy":sum(a==b for a,b in zip(pred,labels))/len(labels),"score_parity":True,"encrypt_time_ms":stat('encrypt_time_ms'),"eval_time_ms":stat('eval_time_ms'),"decrypt_time_ms":stat('decrypt_time_ms'),"mean_latency_ms":round(statistics.mean(sum(m[k] for k in ('encrypt_time_ms','eval_time_ms','decrypt_time_ms')) for m in metrics),3),"request_ciphertext_bytes":int(statistics.mean(m['request_ciphertext_bytes'] for m in metrics)),"response_ciphertext_bytes":int(statistics.mean(m['response_ciphertext_bytes'] for m in metrics)),"total_comm_bytes":int(statistics.mean(m['request_ciphertext_bytes']+m['response_ciphertext_bytes'] for m in metrics)),"peak_ram_mb":round(ram,3) if ram is not None else None,"confidentiality":True,"verifiability":False,"post_quantum":False,"trusted_setup_per_circuit":False}
if __name__=='__main__' and '--ram-worker' in sys.argv: _worker_ram()
