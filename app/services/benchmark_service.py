"""Live quantization metrics for the MindBridge synthetic dataset."""
import pandas as pd
from lib.benchmark_quantization import run_quantization_benchmark
from app.models.ml_model import DEFAULT_CSV, load_model_weights

def get_quantization_benchmark_data(csv_path=None, force_refresh=False):
    rows, base=run_quantization_benchmark(csv_path or DEFAULT_CSV,return_baseline=True)
    model=load_model_weights(); active_s=int(model.get("scaling_factor",10000))
    baseline={"accuracy_pct":round(base["accuracy"]*100,2),"precision":round(base["precision"],4),"recall":round(base["recall"],4),"f1_score":round(base["f1"],4),"total_samples":base["total_samples"],"test_samples":base["test_samples"],"data_source_name":"MindBridge 2023 synthetic CSV","data_source_detail":str(csv_path or DEFAULT_CSV)}
    display=[]; active=None
    for r in rows:
        s=int(r["S"]); item={"method":f"Fixed point S={s:,}","scaling_factor":f"{s:,}","scaling_val":s,"accuracy_pct":round(float(r["Accuracy"])*100,2),"precision":round(float(r["Precision"]),4),"recall":round(float(r["Recall"]),4),"f1_score":round(float(r["F1"]),4),"delta_acc":round(float(r["Delta_Acc"])*100,2),"mismatches":int(r["Decision_Flips"]),"mae_drift":round(float(r["MAE_Score_Drift"]),4),"max_abs_accumulator":int(r["Max_abs_accumulator"]),"i32_safe":bool(r["i32_safe"]),"badge":"active-circuit" if s==active_s else ("optimal" if not r["Decision_Flips"] else "loss"),"badge_text":"Active circuit scale" if s==active_s else ("No decision flips" if not r["Decision_Flips"] else f"{int(r['Decision_Flips'])} flips")}
        display.append(item)
        if s==active_s: active={"scaling_factor":s,"scaling_label":f"{s:,}",**{k:item[k] for k in ("accuracy_pct","f1_score","precision","recall","delta_acc","mismatches","mae_drift","max_abs_accumulator","i32_safe")}}
    return {"baseline":baseline,"rows":display,"active_quant":active,"chart_data":{"labels":[str(r["S"]) for r in rows],"accuracy":[float(r["Accuracy"])*100 for r in rows],"mae":[float(r["MAE_Score_Drift"]) for r in rows]},"snapshot_info":{"is_cached":False,"dataset_source":"MindBridge 2023 synthetic CSV","note":"computed live"}}
