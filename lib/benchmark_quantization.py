"""Compare held-out Float64 and fixed-point classifications for documented scales."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT))
from app.models.ml_model import preprocess_dataset, feature_matrix, DECIMALS

def run_quantization_benchmark(csv_path=None, return_baseline=False):
 df=preprocess_dataset(csv_path) if csv_path else preprocess_dataset(); X=feature_matrix(df); y=df.y.to_numpy()
 tr,te=train_test_split(np.arange(len(y)),test_size=.2,random_state=42,stratify=y)
 imp=SimpleImputer(strategy='median'); scaler=StandardScaler(); a=imp.fit_transform(X.iloc[tr]); b=imp.transform(X.iloc[te]); a=scaler.fit_transform(a); b=scaler.transform(b)
 model=LogisticRegression(max_iter=2000,random_state=42).fit(a,y[tr]); ws=model.coef_[0]/scaler.scale_; bias=float(model.intercept_[0]-np.sum(model.coef_[0]*scaler.mean_/scaler.scale_))
 # integer inputs represent original feature units; decimal measures use x10
 raw=imp.transform(X.iloc[te]); fs=np.array([10 if c in DECIMALS else 1 for c in X.columns]); xint=np.rint(raw*fs).astype(np.int64)
 float_scores=b@model.coef_[0]+model.intercept_[0]; pred=(float_scores>=0).astype(int); base_acc=accuracy_score(y[te],pred); base_f1=f1_score(y[te],pred,zero_division=0); base_precision=precision_score(y[te],pred,zero_division=0); base_recall=recall_score(y[te],pred,zero_division=0)
 print(f'Rows={len(df)} train={len(tr)} test={len(te)} positive={y.sum()} float64_accuracy={base_acc:.6f} float64_f1={base_f1:.6f}')
 rows=[]
 for S in [1,5,10,50,100,500,1000,5000,10000,100000]:
  wq=np.rint(ws/fs*S).astype(np.int64); bq=int(round(bias*S)); scores=xint@wq+bq; pq=(scores>=0).astype(int)
  drift=float(np.mean(np.abs(float_scores-scores/S))); maxterm=int(np.max(np.abs(xint)*np.abs(wq))) if len(xint) else 0; maxsum=int(np.max(np.sum(np.abs(xint)*np.abs(wq),axis=1)+abs(bq)))
  row={'S':S,'Accuracy':accuracy_score(y[te],pq),'Precision':precision_score(y[te],pq,zero_division=0),'Recall':recall_score(y[te],pq,zero_division=0),'F1':f1_score(y[te],pq,zero_division=0),'Delta_Acc':accuracy_score(y[te],pq)-base_acc,'Decision_Flips':int(np.sum(pq!=pred)),'MAE_Score_Drift':drift,'Max_abs_feature_term':maxterm,'Max_abs_accumulator':maxsum,'i32_safe':maxsum<=2**31-1,'i64_safe':maxsum<=2**63-1}; rows.append(row)
 print(pd.DataFrame(rows).to_string(index=False)); pd.DataFrame(rows).to_csv(ROOT/'quantization_benchmark_results.csv',index=False)
 if return_baseline:
  return rows, {'accuracy': float(base_acc), 'precision':float(base_precision), 'recall':float(base_recall), 'f1': float(base_f1), 'total_samples': int(len(df)), 'test_samples': int(len(te))}
 return rows
if __name__=='__main__': run_quantization_benchmark()
