"""Training and fixed-point export for the MindBridge synthetic dataset."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = ROOT / "student_mental_health_hybrid_learning.csv"
DECIMALS = ["daily_sleep_hours", "daily_screen_time_hours", "weekly_study_hours", "class_attendance_percent"]
NUMERIC = ["age", "year_of_study", "phq9_score", "gad7_score", "perceived_stress_scale", *DECIMALS,
           "online_learning_satisfaction", "financial_stress"]
CATEGORICAL = ["gender", "major_category", "semester_type"]

def parse_cgpa(value):
    """Compatibility helper for legacy routes; new dataset stores numeric CGPA."""
    try: return int(round(float(value) * 100))
    except (TypeError, ValueError): return 0

def preprocess_dataset(csv_path=DEFAULT_CSV):
    df = pd.read_csv(csv_path).dropna(subset=["cgpa"]).copy()
    df["risk_target"] = (pd.to_numeric(df.cgpa) < 3.0).astype(int)
    df["y"] = df["risk_target"]
    df["gender"] = df.gender.astype(str).str.strip().str.lower().replace({"m":"male", "f":"female"})
    df["has_part_time_job"] = df.has_part_time_job.map({"Yes":1,"No":0}).fillna(0).astype(int)
    return df

def get_data_preparation_summary(csv_path=DEFAULT_CSV):
    raw=pd.read_csv(csv_path); clean=preprocess_dataset(csv_path)
    counts=clean.risk_target.value_counts().to_dict()
    gender=raw.gender.astype(str).str.strip().str.lower().replace({"m":"male","f":"female"})
    return {"source":Path(csv_path).name,"raw_rows":len(raw),"raw_columns":len(raw.columns),
      "missing_values":{k:int(raw[k].isna().sum()) for k in ["cgpa","phq9_score","gad7_score","online_learning_satisfaction"]},
      "dropped_missing_target":int(raw.cgpa.isna().sum()),"prepared_rows":len(clean),
      "academic_risk_count":int(counts.get(1,0)),"academic_risk_pct":round(counts.get(1,0)/len(clean)*100,1),
      "normal_count":int(counts.get(0,0)),"normal_pct":round(counts.get(0,0)/len(clean)*100,1),
      "cgpa_over_4_count":int((pd.to_numeric(clean.cgpa)>4).sum()),"gender_raw_variants":int(raw.gender.nunique()),"gender_classes":sorted(gender.unique().tolist()),
      "train_rows":int(round(len(clean)*.8)),"test_rows":len(clean)-int(round(len(clean)*.8)),"feature_count":len(feature_matrix(clean).columns),"scaling_factor":10000,
      "steps":["Drop rows with missing cgpa target","Derive risk_target = (cgpa < 3.0)","Normalize gender and encode job / one-hot categoricals","Stratified 80/20 split (random_state=42); fit median imputer and StandardScaler on training rows only","Fold scaler parameters into linear weights; fixed-point x10 for four decimal features and x1 otherwise; S=10000"]}

def get_prepared_student_records(csv_path=DEFAULT_CSV):
    raw=pd.read_csv(csv_path); clean=preprocess_dataset(csv_path)
    cols=["student_id","gender","age","year_of_study","major_category","semester_type","phq9_score","gad7_score","perceived_stress_scale","daily_sleep_hours","daily_screen_time_hours","weekly_study_hours","class_attendance_percent","online_learning_satisfaction","financial_stress","has_part_time_job","cgpa","risk_target"]
    out=[]
    for _,r in clean.iterrows():
        flags=[c for c in NUMERIC if pd.isna(r.get(c))]
        item={c:(None if pd.isna(r[c]) else r[c]) for c in cols}
        item["has_part_time_job"]=int(r.has_part_time_job); item["risk_target"]=int(r.risk_target); item["imputation_flags"]=flags
        out.append(item)
    return out

def feature_matrix(df):
    cats = pd.get_dummies(df[CATEGORICAL].fillna("unknown"), columns=CATEGORICAL, dtype=float)
    X = pd.concat([df[NUMERIC + ["has_part_time_job"]], cats], axis=1)
    return X

def train_and_quantize(csv_path=DEFAULT_CSV, scaling_factor=10000):
    df=preprocess_dataset(csv_path); X=feature_matrix(df); y=df.y
    # deterministic split, preprocessing fit only on training rows
    from sklearn.model_selection import train_test_split
    tr,te=train_test_split(np.arange(len(df)),test_size=.2,random_state=42,stratify=y)
    numeric=list(X.columns)
    prep=Pipeline([("imputer",SimpleImputer(strategy="median")),("scale",StandardScaler())])
    Xt=prep.fit_transform(X.iloc[tr]); model=LogisticRegression(max_iter=2000,random_state=42).fit(Xt,y.iloc[tr])
    scale=prep.named_steps["scale"].scale_; mean=prep.named_steps["scale"].mean_
    we=model.coef_[0]/scale; be=float(model.intercept_[0]-np.sum(model.coef_[0]*mean/scale))
    metadata={"model_type":"LogisticRegression fixed-point","dataset":str(Path(csv_path).name),"target":"cgpa < 3.0",
      "feature_names":numeric,"feature_scales":{c:(10 if c in DECIMALS else 1) for c in numeric},
      "imputer_medians":prep.named_steps["imputer"].statistics_.tolist(),"scaler_mean":mean.tolist(),"scaler_scale":scale.tolist(),
      "raw_weights":we.tolist(),"raw_bias":be,"scaling_factor":scaling_factor,
      "quantized_weights":[int(round(w/sc*(scaling_factor))) for w,sc in zip(we,[10 if c in DECIMALS else 1 for c in numeric])],
      "quantized_bias":int(round(be*scaling_factor)),"quantized_threshold":0,
      "train_rows":len(tr),"test_rows":len(te),"dataset_samples":len(df),"test_accuracy":float(model.score(prep.transform(X.iloc[te]),y.iloc[te]))}
    with open(ROOT/"model_weights.json","w") as f: json.dump(metadata,f,indent=2)
    print(json.dumps({k:metadata[k] for k in ("dataset","target","feature_names","train_rows","test_rows","test_accuracy","scaling_factor")},indent=2))
    return metadata

def load_model_weights(output_path=None):
    p=Path(output_path) if output_path else ROOT/"model_weights.json"
    return json.loads(p.read_text()) if p.exists() else train_and_quantize()

def encode_student_features(row_or_dict, metadata=None):
    """Encode a MindBridge row into the exact integer feature order stored in metadata."""
    metadata = metadata or load_model_weights()
    row = dict(row_or_dict)
    row = {str(k).strip(): v for k, v in row.items()}
    if "gender" in row:
        row["gender"] = str(row["gender"]).strip().lower().replace("m", "male", 1) if str(row["gender"]).strip().lower()=="m" else str(row["gender"]).strip().lower().replace("f", "female", 1) if str(row["gender"]).strip().lower()=="f" else str(row["gender"]).strip().lower()
    row["has_part_time_job"] = int(str(row.get("has_part_time_job", "No")).strip().lower() in ("yes", "1", "true"))
    names=metadata["feature_names"]; meds=metadata["imputer_medians"]
    vals=[]
    for i,name in enumerate(names):
        if name in NUMERIC:
            value=pd.to_numeric(pd.Series([row.get(name)]),errors="coerce").iloc[0]
            value=meds[i] if pd.isna(value) else float(value)
        elif name == "has_part_time_job":
            value=int(row.get(name,0))
        elif name in CATEGORICAL:
            value=0
        else:
            prefix=next((c for c in CATEGORICAL if name.startswith(c+"_")),None)
            if prefix is None: raise ValueError(f"Unknown one-hot feature: {name}")
            category=name[len(prefix)+1:]
            value=int(str(row.get(prefix,"unknown")).strip().lower() == category.lower())
        scale=metadata.get("feature_scales",{}).get(name,1)
        vals.append(int(round(float(value)*scale)))
    return vals
